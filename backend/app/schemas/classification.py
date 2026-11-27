from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import ExpenseType
from app.schemas.common import Money

Confidence = Literal["high", "medium", "low"]


class ClassificationSuggestion(BaseModel):
    transaction_id: uuid.UUID
    transaction_date: date
    amount: Money
    description: str
    merchant_or_payee: str | None
    account_name: str
    category_id: uuid.UUID | None
    category_name: str | None
    suggested_type: ExpenseType
    confidence: Confidence


class ClassificationApproval(BaseModel):
    transaction_id: uuid.UUID
    expense_type: ExpenseType


class ClassificationApprovalBatch(BaseModel):
    items: list[ClassificationApproval] = Field(min_length=1, max_length=500)


class ClassificationUpdate(BaseModel):
    expense_type: ExpenseType


class ClassificationApplyResult(BaseModel):
    applied_count: int
    skipped_count: int = 0


class ClassificationTotals(BaseModel):
    need: Money
    want: Money
    unclassified: Money
    total: Money
    need_pct: float
    want_pct: float
    unclassified_pct: float


class ClassificationMonthlyPoint(BaseModel):
    month: str
    label: str
    need: Money
    want: Money
    unclassified: Money


class ClassificationCategoryBreakdown(BaseModel):
    category_id: uuid.UUID | None
    name: str
    need: Money
    want: Money
    unclassified: Money
    total: Money


class ClassificationAnalytics(BaseModel):
    start_date: date | None
    end_date: date | None
    totals: ClassificationTotals
    monthly: list[ClassificationMonthlyPoint]
    categories: list[ClassificationCategoryBreakdown]


class ClassificationAnalyticsFilters(BaseModel):
    account_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def no_filter_conflict(self) -> ClassificationAnalyticsFilters:
        return self


__all__ = [
    "ClassificationAnalytics",
    "ClassificationApprovalBatch",
    "ClassificationApplyResult",
    "ClassificationSuggestion",
    "ClassificationUpdate",
]
