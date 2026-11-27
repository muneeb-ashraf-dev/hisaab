from __future__ import annotations

import math
import uuid
from datetime import date

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import DbSession, PageDep, optional_range
from app.models.classification import TransactionClassification
from app.models.enums import ExpenseType
from app.models.transaction import Transaction
from app.schemas.classification import (
    ClassificationAnalytics,
    ClassificationApplyResult,
    ClassificationApprovalBatch,
    ClassificationSuggestion,
    ClassificationUpdate,
)
from app.schemas.common import Message, Page, PageMeta
from app.services import classifications as classification_service

router = APIRouter(prefix="/classifications", tags=["classifications"])


@router.get("/suggestions", response_model=Page[ClassificationSuggestion])
def get_suggestions(
    db: DbSession,
    page: PageDep,
    search: str | None = Query(default=None, max_length=120),
    suggested_type: ExpenseType | None = None,
    confidence: str | None = Query(default=None, pattern="^(high|medium|low)$"),
) -> Page[ClassificationSuggestion]:
    items, total = classification_service.list_suggestions(
        db,
        page=page.page,
        page_size=page.page_size,
        search=search,
        suggested_type=suggested_type,
        confidence=confidence,
    )
    return Page(
        items=items,
        meta=PageMeta(
            page=page.page,
            page_size=page.page_size,
            total=total,
            total_pages=max(math.ceil(total / page.page_size), 1),
        ),
    )


@router.get("/analytics", response_model=ClassificationAnalytics)
def get_analytics(
    db: DbSession,
    start_date: date | None = None,
    end_date: date | None = None,
    account_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
) -> ClassificationAnalytics:
    start, end = optional_range(start_date, end_date)
    return classification_service.analytics(
        db,
        start_date=start,
        end_date=end,
        account_id=account_id,
        category_id=category_id,
    )


@router.get("/review-status")
def get_review_status(db: DbSession) -> dict[str, int]:
    total = db.scalar(
        select(func.count(Transaction.id)).where(
            Transaction.transaction_type == "expense", Transaction.deleted_at.is_(None)
        )
    ) or 0
    classified = db.scalar(
        select(func.count(TransactionClassification.transaction_id))
        .join(Transaction)
        .where(Transaction.transaction_type == "expense", Transaction.deleted_at.is_(None))
    ) or 0
    return {
        "total_expenses": total,
        "classified_expenses": classified,
        "pending": total - classified,
    }


@router.post("/approve", response_model=ClassificationApplyResult)
def approve_selected(
    db: DbSession, payload: ClassificationApprovalBatch
) -> ClassificationApplyResult:
    applied, skipped = classification_service.approve_selected(db, payload.items)
    return ClassificationApplyResult(applied_count=applied, skipped_count=skipped)


@router.post("/approve-all", response_model=ClassificationApplyResult)
def approve_all(db: DbSession) -> ClassificationApplyResult:
    applied = classification_service.approve_all_suggestions(db)
    return ClassificationApplyResult(applied_count=applied)


@router.patch("/{transaction_id}", response_model=Message)
def update_classification(
    db: DbSession, transaction_id: uuid.UUID, payload: ClassificationUpdate
) -> Message:
    classification_service.set_manual_classification(
        db, transaction_id, payload.expense_type
    )
    return Message(message="Expense classification updated.")
