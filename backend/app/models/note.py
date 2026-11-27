from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.debt import Debt
    from app.models.transaction import Transaction


class PersonalNote(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "personal_notes"
    __table_args__ = (
        Index("ix_personal_notes_updated", "updated_at"),
        Index("ix_personal_notes_label", "label"),
    )

    title: Mapped[str] = mapped_column(String(180), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str | None] = mapped_column(String(80))
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    debt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("debts.id", ondelete="SET NULL"), nullable=True
    )

    transaction: Mapped[Transaction | None] = relationship("Transaction", lazy="joined")
    debt: Mapped[Debt | None] = relationship("Debt", lazy="joined")
