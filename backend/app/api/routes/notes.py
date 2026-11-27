from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import DbSession, PageDep
from app.schemas.common import Message, Page, PageMeta
from app.schemas.note import NoteCreate, NoteRead, NoteUpdate
from app.services import notes as note_service

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("", response_model=Page[NoteRead])
def list_notes(
    db: DbSession,
    page: PageDep,
    search: str | None = Query(default=None, max_length=120),
    label: str | None = Query(default=None, max_length=80),
) -> Page[NoteRead]:
    items, total = note_service.list_notes(
        db, page=page.page, page_size=page.page_size, search=search, label=label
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


@router.post("", response_model=NoteRead, status_code=status.HTTP_201_CREATED)
def create_note(db: DbSession, payload: NoteCreate) -> NoteRead:
    return note_service.create_note(db, payload)


@router.get("/{note_id}", response_model=NoteRead)
def get_note(db: DbSession, note_id: uuid.UUID) -> NoteRead:
    return note_service.get_note(db, note_id)


@router.patch("/{note_id}", response_model=NoteRead)
def update_note(db: DbSession, note_id: uuid.UUID, payload: NoteUpdate) -> NoteRead:
    return note_service.update_note(db, note_id, payload)


@router.delete("/{note_id}", response_model=Message)
def delete_note(db: DbSession, note_id: uuid.UUID) -> Message:
    note_service.delete_note(db, note_id)
    return Message(message="Note deleted.")
