from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, model_validator

from app.models.enums import DebtDirection, DebtEventType
from app.schemas.common import Money, ORMModel, PositiveMoney


class DebtCreate(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    direction: DebtDirection
    person_name: str = Field(min_length=1, max_length=160)
    original_amount: PositiveMoney
    start_date: date
    due_date: date | None = None
    description: str | None = None
    account_id: uuid.UUID

    @model_validator(mode="after")
    def clean_fields(self) -> DebtCreate:
        self.title = self.title.strip()
        self.person_name = self.person_name.strip()
        if not self.title or not self.person_name:
            raise ValueError("Title and person name are required")
        if self.due_date and self.due_date < self.start_date:
            raise ValueError("Due date cannot be before the start date")
        return self


class DebtUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=140)
    person_name: str | None = Field(default=None, min_length=1, max_length=160)
    due_date: date | None = None
    description: str | None = None


class DebtEventCreate(BaseModel):
    amount: PositiveMoney
    event_date: date
    account_id: uuid.UUID
    description: str = Field(min_length=1, max_length=255)
    reference: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def strip_fields(self) -> DebtEventCreate:
        self.description = self.description.strip()
        if self.reference is not None:
            self.reference = self.reference.strip() or None
        return self


class DebtEventRead(ORMModel):
    id: uuid.UUID
    event_type: DebtEventType
    amount: Money
    event_date: date
    account_id: uuid.UUID
    account_name: str | None = None
    transaction_id: uuid.UUID
    description: str
    reference: str | None
    created_at: datetime


class DebtRead(BaseModel):
    id: uuid.UUID
    title: str
    direction: DebtDirection
    person_name: str
    original_amount: Money
    outstanding_amount: Money
    start_date: date
    due_date: date | None
    description: str | None
    status: str
    repaid_amount: Money
    collected_amount: Money
    events: list[DebtEventRead]
    created_at: datetime
    updated_at: datetime


class DebtDashboard(BaseModel):
    total_borrowed: Money
    outstanding_debt: Money
    total_lent: Money
    outstanding_receivables: Money
    total_repaid: Money
    total_collected: Money
    upcoming_due: list[DebtRead]
    overdue: list[DebtRead]
    debts: list[DebtRead]
