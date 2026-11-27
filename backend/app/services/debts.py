from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.debt import Debt, DebtEvent
from app.models.enums import AuditAction, DebtDirection, DebtEventType, TransactionType
from app.schemas.debt import (
    DebtCreate,
    DebtDashboard,
    DebtEventCreate,
    DebtEventRead,
    DebtRead,
    DebtUpdate,
)
from app.schemas.transaction import TransactionCreate
from app.services.audit import diff_changes, record_audit
from app.services.transactions import create_transaction

ZERO = Decimal("0.00")


def _locked_debt(db: Session, debt_id: uuid.UUID) -> Debt:
    debt = db.scalar(
        select(Debt)
        .options(selectinload(Debt.events).joinedload(DebtEvent.account))
        .where(Debt.id == debt_id)
        .with_for_update(of=Debt)
        .execution_options(populate_existing=True)
    )
    if debt is None:
        raise NotFoundError("Debt record not found.")
    return debt


def _paid_amount(debt: Debt) -> Decimal:
    value = sum(
        (
            event.amount
            for event in debt.events
            if event.event_type in (DebtEventType.REPAYMENT, DebtEventType.COLLECTION)
        ),
        ZERO,
    )
    return value.quantize(Decimal("0.01"))


def _remaining(debt: Debt) -> Decimal:
    return max(debt.original_amount - _paid_amount(debt), ZERO).quantize(Decimal("0.01"))


def serialize_debt(debt: Debt) -> DebtRead:
    outstanding = _remaining(debt)
    if outstanding == ZERO:
        status = "paid"
    elif debt.due_date and debt.due_date < date.today():
        status = "overdue"
    elif outstanding < debt.original_amount:
        status = "partially_paid"
    else:
        status = "active"
    repaid = sum(
        (event.amount for event in debt.events if event.event_type == DebtEventType.REPAYMENT), ZERO
    )
    collected = sum(
        (event.amount for event in debt.events if event.event_type == DebtEventType.COLLECTION),
        ZERO,
    )
    events = [
        DebtEventRead(
            id=event.id,
            event_type=event.event_type,
            amount=event.amount,
            event_date=event.event_date,
            account_id=event.account_id,
            account_name=event.account.name if event.account else None,
            transaction_id=event.transaction_id,
            description=event.description,
            reference=event.reference,
            created_at=event.created_at,
        )
        for event in sorted(
            debt.events, key=lambda event: (event.event_date, event.created_at), reverse=True
        )
    ]
    return DebtRead(
        id=debt.id,
        title=debt.title,
        direction=debt.direction,
        person_name=debt.person_name,
        original_amount=debt.original_amount,
        outstanding_amount=outstanding,
        start_date=debt.start_date,
        due_date=debt.due_date,
        description=debt.description,
        status=status,
        repaid_amount=repaid.quantize(Decimal("0.01")),
        collected_amount=collected.quantize(Decimal("0.01")),
        events=events,
        created_at=debt.created_at,
        updated_at=debt.updated_at,
    )


def _ledger_movement(
    db: Session,
    *,
    debt: Debt,
    amount: Decimal,
    event_date: date,
    account_id: uuid.UUID,
    event_type: DebtEventType,
    description: str,
    reference: str | None,
) -> DebtEvent:
    increases_balance = event_type in (DebtEventType.BORROWED, DebtEventType.COLLECTION)
    txn_type = (
        TransactionType.ADJUSTMENT_INCREASE
        if increases_balance
        else TransactionType.ADJUSTMENT_DECREASE
    )
    transaction = create_transaction(
        db,
        TransactionCreate(
            transaction_date=event_date,
            transaction_type=txn_type,
            amount=amount,
            account_id=account_id,
            category_id=None,
            description=f"Debt: {description}",
            merchant_or_payee=debt.person_name,
            notes=reference,
        ),
        source="debt",
        commit=False,
    )
    event = DebtEvent(
        debt_id=debt.id,
        event_type=event_type,
        amount=amount,
        event_date=event_date,
        account_id=account_id,
        transaction_id=transaction.id,
        description=description,
        reference=reference,
    )
    db.add(event)
    db.flush()
    return event


def create_debt(db: Session, payload: DebtCreate) -> DebtRead:
    debt = Debt(
        title=payload.title,
        direction=payload.direction,
        person_name=payload.person_name,
        original_amount=payload.original_amount,
        start_date=payload.start_date,
        due_date=payload.due_date,
        description=payload.description,
    )
    db.add(debt)
    db.flush()
    initial_event = (
        DebtEventType.BORROWED if debt.direction == DebtDirection.BORROWED else DebtEventType.LENT
    )
    _ledger_movement(
        db,
        debt=debt,
        amount=debt.original_amount,
        event_date=debt.start_date,
        account_id=payload.account_id,
        event_type=initial_event,
        description=f"{debt.title} principal recorded",
        reference=debt.description,
    )
    record_audit(
        db,
        entity_type="debt",
        entity_id=debt.id,
        action=AuditAction.CREATE,
        summary=f"Created {debt.direction.value} debt record",
        changes={
            "title": debt.title,
            "amount": debt.original_amount,
            "direction": debt.direction.value,
        },
    )
    db.commit()
    return serialize_debt(_locked_debt(db, debt.id))


def list_debts(db: Session) -> list[DebtRead]:
    debts = list(
        db.scalars(
            select(Debt)
            .options(selectinload(Debt.events).joinedload(DebtEvent.account))
            .order_by(Debt.due_date.asc().nullslast(), Debt.created_at.desc())
        )
    )
    return [serialize_debt(debt) for debt in debts]


def update_debt(db: Session, debt_id: uuid.UUID, payload: DebtUpdate) -> DebtRead:
    debt = _locked_debt(db, debt_id)
    updates = payload.model_dump(exclude_unset=True)
    for key in ("title", "person_name"):
        if key in updates and updates[key] is not None:
            updates[key] = updates[key].strip()
            if not updates[key]:
                raise ValidationError(f"{key} cannot be blank.")
    if updates.get("due_date") and updates["due_date"] < debt.start_date:
        raise ValidationError("Due date cannot be before the start date.")
    before = {key: getattr(debt, key) for key in updates}
    for key, value in updates.items():
        setattr(debt, key, value)
    changes = diff_changes(before, {key: getattr(debt, key) for key in updates})
    if changes:
        record_audit(
            db,
            entity_type="debt",
            entity_id=debt.id,
            action=AuditAction.UPDATE,
            summary=f"Updated debt {debt.title}",
            changes=changes,
        )
    db.commit()
    return serialize_debt(_locked_debt(db, debt.id))


def add_debt_event(db: Session, debt_id: uuid.UUID, payload: DebtEventCreate) -> DebtRead:
    debt = _locked_debt(db, debt_id)
    outstanding = _remaining(debt)
    if outstanding <= ZERO:
        raise ConflictError("This debt is already paid.")
    if payload.amount > outstanding:
        raise ValidationError(f"Amount exceeds the outstanding balance ({outstanding}).")
    event_type = (
        DebtEventType.REPAYMENT
        if debt.direction == DebtDirection.BORROWED
        else DebtEventType.COLLECTION
    )
    event = _ledger_movement(
        db,
        debt=debt,
        amount=payload.amount,
        event_date=payload.event_date,
        account_id=payload.account_id,
        event_type=event_type,
        description=payload.description,
        reference=payload.reference,
    )
    record_audit(
        db,
        entity_type="debt",
        entity_id=debt.id,
        action=AuditAction.UPDATE,
        summary=f"Recorded {event_type.value} of {event.amount}",
        changes={"event_id": event.id, "amount": event.amount, "event_type": event_type.value},
    )
    db.commit()
    return serialize_debt(_locked_debt(db, debt.id))


def get_debt(db: Session, debt_id: uuid.UUID) -> DebtRead:
    return serialize_debt(_locked_debt(db, debt_id))


def dashboard(db: Session) -> DebtDashboard:
    debts = list_debts(db)
    borrowed = [debt for debt in debts if debt.direction == DebtDirection.BORROWED]
    lent = [debt for debt in debts if debt.direction == DebtDirection.LENT]
    today = date.today()
    upcoming = [
        debt
        for debt in debts
        if debt.outstanding_amount > ZERO
        and debt.due_date
        and today <= debt.due_date <= today + timedelta(days=30)
    ]
    return DebtDashboard(
        total_borrowed=sum((debt.original_amount for debt in borrowed), ZERO),
        outstanding_debt=sum((debt.outstanding_amount for debt in borrowed), ZERO),
        total_lent=sum((debt.original_amount for debt in lent), ZERO),
        outstanding_receivables=sum((debt.outstanding_amount for debt in lent), ZERO),
        total_repaid=sum((debt.repaid_amount for debt in borrowed), ZERO),
        total_collected=sum((debt.collected_amount for debt in lent), ZERO),
        upcoming_due=upcoming,
        overdue=[debt for debt in debts if debt.status == "overdue"],
        debts=debts,
    )
