from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import NotFoundError, ValidationError
from app.models.debt import Debt
from app.models.enums import AuditAction
from app.models.note import PersonalNote
from app.models.transaction import Transaction
from app.schemas.note import NoteCreate, NoteRead, NoteUpdate
from app.services.audit import diff_changes, record_audit


def _note_read(note: PersonalNote) -> NoteRead:
    return NoteRead(
        id=note.id,
        title=note.title,
        content=note.content,
        label=note.label,
        transaction_id=note.transaction_id,
        transaction_description=note.transaction.description if note.transaction else None,
        debt_id=note.debt_id,
        debt_title=note.debt.title if note.debt else None,
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


def _validate_links(
    db: Session, transaction_id: uuid.UUID | None, debt_id: uuid.UUID | None
) -> None:
    if transaction_id:
        transaction = db.get(Transaction, transaction_id)
        if transaction is None or transaction.deleted_at is not None:
            raise ValidationError("Linked transaction was not found.")
    if debt_id and db.get(Debt, debt_id) is None:
        raise ValidationError("Linked debt record was not found.")


def list_notes(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None = None,
    label: str | None = None,
) -> tuple[list[NoteRead], int]:
    stmt = select(PersonalNote).options(
        joinedload(PersonalNote.transaction), joinedload(PersonalNote.debt)
    )
    conditions = []
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(PersonalNote.title.ilike(pattern), PersonalNote.content.ilike(pattern))
        )
    if label and label.strip():
        conditions.append(PersonalNote.label.ilike(label.strip()))
    count = db.scalar(select(func.count()).select_from(PersonalNote).where(*conditions)) or 0
    rows = list(
        db.scalars(
            stmt.where(*conditions)
            .order_by(PersonalNote.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return [_note_read(note) for note in rows], count


def get_note(db: Session, note_id: uuid.UUID) -> NoteRead:
    note = db.scalar(
        select(PersonalNote)
        .options(joinedload(PersonalNote.transaction), joinedload(PersonalNote.debt))
        .where(PersonalNote.id == note_id)
    )
    if note is None:
        raise NotFoundError("Note not found.")
    return _note_read(note)


def create_note(db: Session, payload: NoteCreate) -> NoteRead:
    _validate_links(db, payload.transaction_id, payload.debt_id)
    note = PersonalNote(**payload.model_dump())
    db.add(note)
    db.flush()
    record_audit(
        db,
        entity_type="personal_note",
        entity_id=note.id,
        action=AuditAction.CREATE,
        summary=f"Created note {note.title}",
        changes={"title": note.title, "label": note.label},
    )
    db.commit()
    return get_note(db, note.id)


def update_note(db: Session, note_id: uuid.UUID, payload: NoteUpdate) -> NoteRead:
    note = db.get(PersonalNote, note_id)
    if note is None:
        raise NotFoundError("Note not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "title" in updates and updates["title"] is not None:
        updates["title"] = updates["title"].strip()
        if not updates["title"]:
            raise ValidationError("Title cannot be blank.")
    if "content" in updates and updates["content"] is not None:
        updates["content"] = updates["content"].strip()
        if not updates["content"]:
            raise ValidationError("Content cannot be blank.")
    if "label" in updates and updates["label"] is not None:
        updates["label"] = updates["label"].strip() or None
    _validate_links(
        db,
        updates.get("transaction_id", note.transaction_id),
        updates.get("debt_id", note.debt_id),
    )
    before = {key: getattr(note, key) for key in updates}
    for key, value in updates.items():
        setattr(note, key, value)
    changes = diff_changes(before, {key: getattr(note, key) for key in updates})
    if changes:
        record_audit(
            db,
            entity_type="personal_note",
            entity_id=note.id,
            action=AuditAction.UPDATE,
            summary=f"Updated note {note.title}",
            changes=changes,
        )
    db.commit()
    return get_note(db, note.id)


def delete_note(db: Session, note_id: uuid.UUID) -> None:
    note = db.get(PersonalNote, note_id)
    if note is None:
        raise NotFoundError("Note not found.")
    record_audit(
        db,
        entity_type="personal_note",
        entity_id=note.id,
        action=AuditAction.DELETE,
        summary=f"Deleted note {note.title}",
    )
    db.delete(note)
    db.commit()
