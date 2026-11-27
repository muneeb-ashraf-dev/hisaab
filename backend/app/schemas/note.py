from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    content: str = Field(min_length=1)
    label: str | None = Field(default=None, max_length=80)
    transaction_id: uuid.UUID | None = None
    debt_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def clean_fields(self) -> NoteCreate:
        self.title = self.title.strip()
        self.content = self.content.strip()
        self.label = self.label.strip() if self.label else None
        if not self.title or not self.content:
            raise ValueError("Title and content are required")
        return self


class NoteUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    content: str | None = Field(default=None, min_length=1)
    label: str | None = Field(default=None, max_length=80)
    transaction_id: uuid.UUID | None = None
    debt_id: uuid.UUID | None = None


class NoteRead(BaseModel):
    id: uuid.UUID
    title: str
    content: str
    label: str | None
    transaction_id: uuid.UUID | None
    transaction_description: str | None
    debt_id: uuid.UUID | None
    debt_title: str | None
    created_at: datetime
    updated_at: datetime
