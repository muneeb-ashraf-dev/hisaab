from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.api.deps import DbSession
from app.schemas.debt import DebtCreate, DebtDashboard, DebtEventCreate, DebtRead, DebtUpdate
from app.services import debts as debt_service

router = APIRouter(prefix="/debts", tags=["debts"])


@router.get("/summary", response_model=DebtDashboard)
def get_summary(db: DbSession) -> DebtDashboard:
    return debt_service.dashboard(db)


@router.get("", response_model=list[DebtRead])
def list_debts(db: DbSession) -> list[DebtRead]:
    return debt_service.list_debts(db)


@router.post("", response_model=DebtRead, status_code=status.HTTP_201_CREATED)
def create_debt(db: DbSession, payload: DebtCreate) -> DebtRead:
    return debt_service.create_debt(db, payload)


@router.get("/{debt_id}", response_model=DebtRead)
def get_debt(db: DbSession, debt_id: uuid.UUID) -> DebtRead:
    return debt_service.get_debt(db, debt_id)


@router.patch("/{debt_id}", response_model=DebtRead)
def update_debt(db: DbSession, debt_id: uuid.UUID, payload: DebtUpdate) -> DebtRead:
    return debt_service.update_debt(db, debt_id, payload)


@router.post("/{debt_id}/events", response_model=DebtRead)
def add_event(db: DbSession, debt_id: uuid.UUID, payload: DebtEventCreate) -> DebtRead:
    return debt_service.add_debt_event(db, debt_id, payload)
