from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import ClassificationSource, ExpenseType

if TYPE_CHECKING:
    from app.models.transaction import Transaction


class TransactionClassification(Base, TimestampMixin):
    """Needs/Wants metadata kept separate from the original ledger row."""

    __tablename__ = "transaction_classifications"
    __table_args__ = (
        CheckConstraint(
            "expense_type IN ('need', 'want', 'unclassified')",
            name="expense_type_valid",
        ),
        CheckConstraint(
            "source IN ('user_approved', 'manually_selected')",
            name="source_valid",
        ),
        Index("ix_transaction_classifications_type", "expense_type"),
    )

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    expense_type: Mapped[ExpenseType] = mapped_column(String(20), nullable=False)
    source: Mapped[ClassificationSource] = mapped_column(String(24), nullable=False)
    confidence: Mapped[str | None] = mapped_column(String(12), nullable=True)

    transaction: Mapped[Transaction] = relationship(
        back_populates="expense_classification"
    )
