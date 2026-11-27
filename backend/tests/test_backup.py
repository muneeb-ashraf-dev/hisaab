from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ValidationError
from app.models.audit import AuditLog
from app.models.enums import AuditAction
from app.services.backup import COUNTED_TABLES, _supabase_dump_files, _validate_target
from tests.helpers import API

BACKUP_TEST_URL = (
    "postgresql+psycopg://postgres:postgres123@127.0.0.1:5432/personal_finance_backup"
)


def test_backup_verification_includes_finance_enhancement_tables() -> None:
    assert {
        "transaction_classifications",
        "goal_withdrawals",
        "debts",
        "debt_events",
        "personal_notes",
    }.issubset(COUNTED_TABLES)


def _write_backup_state(
    backup_dir,
    dump,
    *,
    covered_through: str = "2026-01-01T00:00:00+00:00",
    **_overrides,
) -> None:
    """Write a state file that matches the test source and target by default."""
    source = make_url(settings.database_url)
    target = make_url(BACKUP_TEST_URL)
    state = {
        "backup_file": dump.name,
        "backup_at": "2026-01-01T00:00:00+00:00",
        "covered_through": covered_through,
        "source_host": source.host,
        "source_database": source.database,
        "target_host": target.host,
        "target_database": target.database,
    }
    state.update(_overrides)
    (backup_dir / "backup-state.json").write_text(
        json.dumps(state),
        encoding="utf-8",
    )


def test_backup_status_is_disabled_without_supabase_target(
    client: TestClient, monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(settings, "backup_database_url", None)
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path))

    response = client.get(f"{API}/system/backup/status")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["configured"] is False
    assert body["can_backup"] is False
    assert "BACKUP_DATABASE_URL" in body["message"]


def test_backup_status_detects_changes_after_last_backup(
    client: TestClient, db: Session, monkeypatch, tmp_path
) -> None:
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    dump = backup_dir / "supabase-public-20260101-000000.dump"
    dump.write_bytes(b"test dump")
    _write_backup_state(backup_dir, dump)
    db.add(
        AuditLog(
            entity_type="transaction",
            entity_id=None,
            action=AuditAction.CREATE,
            summary="Test change after backup",
            created_at=datetime(2026, 1, 2, tzinfo=UTC),
            updated_at=datetime(2026, 1, 2, tzinfo=UTC),
        )
    )
    db.commit()

    monkeypatch.setattr(settings, "backup_database_url", BACKUP_TEST_URL)
    monkeypatch.setattr(settings, "backup_dir", str(backup_dir))

    response = client.get(f"{API}/system/backup/status")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["configured"] is True
    assert body["backup_needed"] is True
    assert body["last_backup_file"] == dump.name
    assert body["last_change_at"].startswith("2026-01-02")
    assert "Changes have been made" in body["message"]


def test_backup_status_ignores_newer_local_file_backup(
    client: TestClient, monkeypatch, tmp_path
) -> None:
    """A local pg_dump file must not hide a stale Supabase backup."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    supabase_dump = backup_dir / "supabase-public-20260101-000000.dump"
    supabase_dump.write_bytes(b"supabase dump")
    local_dump = backup_dir / "postgres-public-20260102-000000.dump"
    local_dump.write_bytes(b"local dump")
    _write_backup_state(backup_dir, supabase_dump, covered_through="2030-01-01T00:00:00+00:00")

    monkeypatch.setattr(settings, "backup_database_url", BACKUP_TEST_URL)
    monkeypatch.setattr(settings, "backup_dir", str(backup_dir))

    response = client.get(f"{API}/system/backup/status")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["backup_needed"] is False
    assert body["last_backup_file"] == supabase_dump.name
    assert body["last_backup_size_bytes"] == len(b"supabase dump")
    assert "up to date" in body["message"]


def test_backup_status_ignores_state_for_another_target(
    client: TestClient, monkeypatch, tmp_path
) -> None:
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    dump = backup_dir / "supabase-public-20260101-000000.dump"
    dump.write_bytes(b"test dump")
    _write_backup_state(backup_dir, dump, target_host="other.pooler.supabase.com")

    monkeypatch.setattr(settings, "backup_database_url", BACKUP_TEST_URL)
    monkeypatch.setattr(settings, "backup_dir", str(backup_dir))

    response = client.get(f"{API}/system/backup/status")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["backup_needed"] is True
    assert body["last_backup_file"] is None
    assert "No Supabase backup" in body["message"]


def test_backup_status_does_not_trust_a_dump_without_state(
    client: TestClient, monkeypatch, tmp_path
) -> None:
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    (backup_dir / "supabase-public-20260101-000000.dump").write_bytes(b"test dump")

    monkeypatch.setattr(settings, "backup_database_url", BACKUP_TEST_URL)
    monkeypatch.setattr(settings, "backup_dir", str(backup_dir))

    response = client.get(f"{API}/system/backup/status")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["backup_needed"] is True
    assert body["last_backup_file"] is None


def test_supabase_dump_scan_excludes_local_file_backups(tmp_path) -> None:
    (tmp_path / "supabase-public-20260101-000000.dump").write_bytes(b"supabase")
    (tmp_path / "postgres-public-20260102-000000.dump").write_bytes(b"local")

    files = _supabase_dump_files(tmp_path)

    assert [path.name for path in files] == ["supabase-public-20260101-000000.dump"]


def test_backup_post_requires_supabase_target(
    client: TestClient, monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(settings, "backup_database_url", None)
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path))

    response = client.post(f"{API}/system/backup")

    assert response.status_code == 422, response.text
    assert "BACKUP_DATABASE_URL" in response.json()["error"]["message"]


def test_backup_post_rejects_source_database(
    client: TestClient, monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(settings, "backup_database_url", settings.database_url)
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path))

    response = client.post(f"{API}/system/backup")

    assert response.status_code == 422, response.text
    assert "same database" in response.json()["error"]["message"].lower()


def test_backup_target_allows_remote_postgres_database() -> None:
    _validate_target(
        make_url(
            "postgresql://postgres.project:secret@aws-0-region.pooler.supabase.com:5432/"
            "postgres?sslmode=require"
        )
    )


def test_backup_target_rejects_local_postgres_database() -> None:
    with pytest.raises(ValidationError, match="maintenance database"):
        _validate_target(
            make_url("postgresql://postgres:postgres123@127.0.0.1:5432/postgres")
        )
