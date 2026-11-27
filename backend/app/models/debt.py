from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import DebtDirection, DebtEventType

if TYPE_CHECKING:
    from app.models.account import Account
    from app.models.transaction import Transaction


class Debt(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "debts"
    __table_args__ = (
        CheckConstraint("original_amount > 0", name="original_amount_positive"),
        CheckConstraint("length(trim(title)) > 0", name="title_not_blank"),
        CheckConstraint("length(trim(person_name)) > 0", name="person_name_not_blank"),
        CheckConstraint("direction IN ('borrowed', 'lent')", name="direction_valid"),
        Index("ix_debts_due_date", "due_date"),
    )

    title: Mapped[str] = mapped_column(String(140), nullable=False)
    direction: Mapped[DebtDirection] = mapped_column(String(12), nullable=False)
    person_name: Mapped[str] = mapped_column(String(160), nullable=False)
    original_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    description: Mapped[str | None] = mapped_column(Text)

    events: Mapped[list[DebtEvent]] = relationship(
        back_populates="debt", cascade="all, delete-orphan", lazy="selectin"
    )


class DebtEvent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "debt_events"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "event_type IN ('borrowed', 'lent', 'repayment', 'collection')",
            name="event_type_valid",
        ),
        Index("ix_debt_events_date", "event_date"),
    )

    debt_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("debts.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[DebtEventType] = mapped_column(String(12), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False
    )
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="RESTRICT"),
        nullable=False, unique=True,
    )
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(120))

    debt: Mapped[Debt] = relationship(back_populates="events")
    account: Mapped[Account] = relationship("Account", lazy="joined")
    transaction: Mapped[Transaction] = relationship("Transaction", lazy="joined")
