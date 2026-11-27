from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, lazyload

from app.core.exceptions import NotFoundError, ValidationError
from app.models.category import Category
from app.models.classification import TransactionClassification
from app.models.enums import AuditAction, ClassificationSource, ExpenseType, TransactionType
from app.models.transaction import Transaction
from app.schemas.classification import (
    ClassificationAnalytics,
    ClassificationApproval,
    ClassificationCategoryBreakdown,
    ClassificationMonthlyPoint,
    ClassificationSuggestion,
    ClassificationTotals,
)
from app.services.audit import record_audit

ZERO = Decimal("0.00")
HIGH = "high"
MEDIUM = "medium"
LOW = "low"

NEED_TERMS = (
    "rent",
    "grocer",
    "grocery",
    "food shop",
    "electric",
    "water bill",
    "gas bill",
    "medicine",
    "medical",
    "doctor",
    "clinic",
    "hospital",
    "healthcare",
    "tuition",
    "school fee",
    "education",
    "fuel",
    "petrol",
    "commute",
    "bus fare",
    "metro",
)
WANT_TERMS = (
    "restaurant",
    "dine in",
    "dining",
    "cafe",
    "coffee shop",
    "fast food",
    "takeaway",
    "movie",
    "cinema",
    "gaming",
    "game",
    "entertainment",
    "vacation",
    "holiday",
    "concert",
    "subscription premium",
    "parlour",
    "salon",
    "shopping spree",
)


def suggest_type(transaction: Transaction) -> tuple[ExpenseType, str]:
    """Conservative, explainable keyword/category rules for review suggestions."""
    category = (transaction.category.name if transaction.category else "").casefold()
    text = " ".join(
        part or ""
        for part in (
            transaction.description,
            transaction.merchant_or_payee,
            transaction.notes,
        )
    ).casefold()

    need_hits = [term for term in NEED_TERMS if term in text]
    want_hits = [term for term in WANT_TERMS if term in text]
    if need_hits and not want_hits:
        return ExpenseType.NEED, HIGH if len(need_hits) > 1 else MEDIUM
    if want_hits and not need_hits:
        return ExpenseType.WANT, HIGH if len(want_hits) > 1 else MEDIUM
    if need_hits or want_hits:
        return ExpenseType.UNCLASSIFIED, LOW

    category_rules = {
        "food & groceries": (ExpenseType.NEED, HIGH),
        "housing & rent": (ExpenseType.NEED, HIGH),
        "bills & utilities": (ExpenseType.NEED, MEDIUM),
        "health": (ExpenseType.NEED, HIGH),
        "education": (ExpenseType.NEED, MEDIUM),
        "entertainment": (ExpenseType.WANT, HIGH),
        "parlour": (ExpenseType.WANT, MEDIUM),
    }
    if category in category_rules:
        return category_rules[category]
    if category == "petrol":
        return ExpenseType.NEED, MEDIUM
    return ExpenseType.UNCLASSIFIED, LOW


def suggestion_for(transaction: Transaction) -> ClassificationSuggestion:
    suggested_type, confidence = suggest_type(transaction)
    return ClassificationSuggestion(
        transaction_id=transaction.id,
        transaction_date=transaction.transaction_date,
        amount=transaction.amount,
        description=transaction.description,
        merchant_or_payee=transaction.merchant_or_payee,
        account_name=transaction.account.name if transaction.account else "",
        category_id=transaction.category_id,
        category_name=transaction.category.name if transaction.category else None,
        suggested_type=suggested_type,
        confidence=confidence,
    )


def list_suggestions(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None = None,
    suggested_type: ExpenseType | None = None,
    confidence: str | None = None,
) -> tuple[list[ClassificationSuggestion], int]:
    stmt = (
        select(Transaction)
        .options(joinedload(Transaction.category), joinedload(Transaction.account))
        .outerjoin(TransactionClassification)
        .where(
            Transaction.transaction_type == TransactionType.EXPENSE,
            Transaction.deleted_at.is_(None),
            TransactionClassification.transaction_id.is_(None),
        )
    )
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.outerjoin(Category, Category.id == Transaction.category_id).where(
            or_(
                Transaction.description.ilike(pattern),
                Transaction.merchant_or_payee.ilike(pattern),
                Transaction.notes.ilike(pattern),
                Category.name.ilike(pattern),
            )
        )
    offset = (page - 1) * page_size
    items: list[ClassificationSuggestion] = []
    total = 0
    rows = db.scalars(
        stmt.order_by(Transaction.transaction_date.desc(), Transaction.id).execution_options(
            yield_per=500
        )
    )
    for transaction in rows:
        item = suggestion_for(transaction)
        if suggested_type is not None and item.suggested_type != suggested_type:
            continue
        if confidence is not None and item.confidence != confidence:
            continue
        if total >= offset and len(items) < page_size:
            items.append(item)
        total += 1
    return items, total


def _approve_one(
    db: Session,
    transaction: Transaction,
    expense_type: ExpenseType,
    *,
    source: ClassificationSource,
    confidence: str | None,
) -> None:
    db.add(
        TransactionClassification(
            transaction_id=transaction.id,
            expense_type=expense_type,
            source=source,
            confidence=confidence,
        )
    )
    record_audit(
        db,
        entity_type="transaction_classification",
        entity_id=transaction.id,
        action=AuditAction.UPDATE,
        summary=f"Classified expense as {expense_type.value}",
        changes={"expense_type": expense_type.value, "source": source.value},
    )


def approve_selected(db: Session, items: list[ClassificationApproval]) -> tuple[int, int]:
    applied = 0
    skipped = 0
    ids = list(dict.fromkeys(item.transaction_id for item in items))
    by_id = {item.transaction_id: item.expense_type for item in items}
    transactions = list(
        db.scalars(
            select(Transaction)
            .options(joinedload(Transaction.category), joinedload(Transaction.account))
            .where(Transaction.id.in_(ids), Transaction.deleted_at.is_(None))
            .with_for_update(of=Transaction)
        )
    )
    found = {transaction.id: transaction for transaction in transactions}
    for transaction_id in ids:
        transaction = found.get(transaction_id)
        if transaction is None or transaction.transaction_type != TransactionType.EXPENSE:
            skipped += 1
            continue
        exists = db.get(TransactionClassification, transaction_id)
        if exists is not None:
            skipped += 1
            continue
        suggestion, confidence = suggest_type(transaction)
        selected = by_id[transaction_id]
        source = (
            ClassificationSource.USER_APPROVED
            if selected == suggestion
            else ClassificationSource.MANUALLY_SELECTED
        )
        _approve_one(db, transaction, selected, source=source, confidence=confidence)
        applied += 1
    db.commit()
    return applied, skipped


def approve_all_suggestions(db: Session) -> int:
    applied = 0
    while True:
        transactions = list(
            db.scalars(
                select(Transaction)
                .options(joinedload(Transaction.category), joinedload(Transaction.account))
                .outerjoin(TransactionClassification)
                .where(
                    Transaction.transaction_type == TransactionType.EXPENSE,
                    Transaction.deleted_at.is_(None),
                    TransactionClassification.transaction_id.is_(None),
                )
                .order_by(Transaction.transaction_date, Transaction.id)
                .limit(500)
                .with_for_update(of=Transaction, skip_locked=True)
            )
        )
        if not transactions:
            break
        for transaction in transactions:
            suggested, confidence = suggest_type(transaction)
            _approve_one(
                db,
                transaction,
                suggested,
                source=ClassificationSource.USER_APPROVED,
                confidence=confidence,
            )
        db.commit()
        applied += len(transactions)
    return applied


def set_manual_classification(
    db: Session, transaction_id: uuid.UUID, expense_type: ExpenseType
) -> TransactionClassification:
    transaction = db.execute(
        select(Transaction.id, Transaction.transaction_type, Transaction.deleted_at)
        .where(Transaction.id == transaction_id)
        .with_for_update()
    ).first()
    if transaction is None or transaction.deleted_at is not None:
        raise NotFoundError("Transaction not found.")
    if transaction.transaction_type != TransactionType.EXPENSE:
        raise ValidationError("Only expense transactions can be classified.")
    classification = db.get(TransactionClassification, transaction_id)
    if classification is None:
        classification = TransactionClassification(
            transaction_id=transaction_id,
            expense_type=expense_type,
            source=ClassificationSource.MANUALLY_SELECTED,
        )
        db.add(classification)
        action = AuditAction.CREATE
        before = None
    else:
        before = str(classification.expense_type)
        classification.expense_type = expense_type
        classification.source = ClassificationSource.MANUALLY_SELECTED
        classification.confidence = None
        classification.updated_at = datetime.now(UTC)
        action = AuditAction.UPDATE
    record_audit(
        db,
        entity_type="transaction_classification",
        entity_id=transaction_id,
        action=action,
        summary=f"Manually set expense type to {expense_type.value}",
        changes={"before": before, "expense_type": expense_type.value},
    )
    db.commit()
    db.refresh(classification)
    return classification


def _percentage(value: Decimal, total: Decimal) -> float:
    if not total:
        return 0.0
    return float((value / total * 100).quantize(Decimal("0.1")))


def analytics(
    db: Session,
    *,
    start_date: date | None,
    end_date: date | None,
    account_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
) -> ClassificationAnalytics:
    refund_totals = (
        select(
            Transaction.related_transaction_id.label("expense_id"),
            func.sum(Transaction.amount).label("refunded"),
        )
        .where(
            Transaction.transaction_type == TransactionType.REFUND,
            Transaction.deleted_at.is_(None),
        )
        .group_by(Transaction.related_transaction_id)
        .subquery("classification_refunds")
    )
    net_amount = Transaction.amount - func.coalesce(refund_totals.c.refunded, ZERO)
    kind = func.coalesce(TransactionClassification.expense_type, ExpenseType.UNCLASSIFIED.value)
    base = (
        select(Transaction, net_amount.label("net_amount"), kind.label("kind"))
        .options(lazyload(Transaction.expense_classification))
        .outerjoin(
            TransactionClassification,
            TransactionClassification.transaction_id == Transaction.id,
        )
        .outerjoin(refund_totals, refund_totals.c.expense_id == Transaction.id)
        .where(
            Transaction.transaction_type == TransactionType.EXPENSE,
            Transaction.deleted_at.is_(None),
            net_amount > ZERO,
        )
    )
    if start_date:
        base = base.where(Transaction.transaction_date >= start_date)
    if end_date:
        base = base.where(Transaction.transaction_date <= end_date)
    if account_id:
        base = base.where(Transaction.account_id == account_id)
    if category_id:
        base = base.where(Transaction.category_id == category_id)
    rows = list(db.execute(base).all())

    totals = {item.value: ZERO for item in ExpenseType}
    monthly: dict[date, dict[str, Decimal]] = {}
    categories: dict[tuple[uuid.UUID | None, str], dict[str, Decimal]] = {}
    for transaction, amount, expense_type in rows:
        expense_type = str(expense_type)
        totals[expense_type] += amount
        month = transaction.transaction_date.replace(day=1)
        monthly.setdefault(month, {item.value: ZERO for item in ExpenseType})[expense_type] += (
            amount
        )
        key = (
            transaction.category_id,
            transaction.category.name if transaction.category else "Uncategorized",
        )
        categories.setdefault(key, {item.value: ZERO for item in ExpenseType})[expense_type] += (
            amount
        )

    total = sum(totals.values(), ZERO)
    month_keys = set(monthly)
    if start_date and end_date:
        cursor = date(start_date.year, start_date.month, 1)
        last_month = date(end_date.year, end_date.month, 1)
        while cursor <= last_month:
            month_keys.add(cursor)
            cursor = date(
                cursor.year + (cursor.month == 12), 1 if cursor.month == 12 else cursor.month + 1, 1
            )
    month_rows = [
        ClassificationMonthlyPoint(
            month=month.isoformat(),
            label=month.strftime("%b %Y"),
            need=monthly.get(month, {item.value: ZERO for item in ExpenseType})[
                ExpenseType.NEED.value
            ],
            want=monthly.get(month, {item.value: ZERO for item in ExpenseType})[
                ExpenseType.WANT.value
            ],
            unclassified=monthly.get(month, {item.value: ZERO for item in ExpenseType})[
                ExpenseType.UNCLASSIFIED.value
            ],
        )
        for month in sorted(month_keys)
    ]
    category_rows = []
    for (cat_id, name), values in categories.items():
        category_rows.append(
            ClassificationCategoryBreakdown(
                category_id=cat_id,
                name=name,
                need=values[ExpenseType.NEED.value],
                want=values[ExpenseType.WANT.value],
                unclassified=values[ExpenseType.UNCLASSIFIED.value],
                total=sum(values.values(), ZERO),
            )
        )
    category_rows.sort(key=lambda row: row.total, reverse=True)
    return ClassificationAnalytics(
        start_date=start_date,
        end_date=end_date,
        totals=ClassificationTotals(
            need=totals[ExpenseType.NEED.value],
            want=totals[ExpenseType.WANT.value],
            unclassified=totals[ExpenseType.UNCLASSIFIED.value],
            total=total,
            need_pct=_percentage(totals[ExpenseType.NEED.value], total),
            want_pct=_percentage(totals[ExpenseType.WANT.value], total),
            unclassified_pct=_percentage(totals[ExpenseType.UNCLASSIFIED.value], total),
        ),
        monthly=month_rows,
        categories=category_rows,
    )
