from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppError, ConflictError, ValidationError
from app.models.audit import AuditLog
from app.schemas.system import BackupResult, BackupStatus

logger = logging.getLogger("personal_finance.backup")

BACKUP_LOCK = threading.Lock()
# In-app backups are named for their target. Local file backups created by
# backup-local.ps1 keep the separate "postgres-public-" prefix; the two must
# never share a prefix, otherwise a local dump can be mistaken for a completed
# Supabase restore and each retention job can delete the other job's files.
SUPABASE_DUMP_PREFIX = "supabase-public-"
SUPABASE_DUMP_GLOB = f"{SUPABASE_DUMP_PREFIX}*.dump"
STATE_FILE = "backup-state.json"
COUNTED_TABLES = (
    "accounts",
    "categories",
    "baseline_snapshots",
    "baseline_accounts",
    "baseline_usage_items",
    "transactions",
    "transaction_classifications",
    "transfers",
    "budgets",
    "financial_goals",
    "goal_contributions",
    "goal_withdrawals",
    "debts",
    "debt_events",
    "personal_notes",
    "recurring_templates",
    "recurring_occurrences",
    "committees",
    "import_batches",
    "audit_logs",
)


def _resolve_backup_dir() -> Path:
    return Path(settings.backup_dir).expanduser().resolve()


def _parse_url(value: str | None, label: str) -> URL | None:
    if not value:
        return None
    try:
        url = make_url(value)
    except Exception as exc:  # pragma: no cover - defensive for malformed env
        raise ValidationError(f"{label} is not a valid database URL.") from exc
    if not url.drivername.startswith("postgresql"):
        raise ValidationError(f"{label} must be a PostgreSQL URL.")
    return url


def _source_url() -> URL:
    url = _parse_url(settings.database_url, "DATABASE_URL")
    if url is None:  # pragma: no cover - settings always has a default
        raise ValidationError("DATABASE_URL is not configured.")
    return url


def _backup_url() -> URL | None:
    return _parse_url(settings.backup_database_url, "BACKUP_DATABASE_URL")


def _normalise_host(host: str | None) -> str:
    value = (host or "").lower()
    return "127.0.0.1" if value in {"localhost", "::1"} else value


def _same_database(source: URL, target: URL) -> bool:
    return (
        _normalise_host(source.host) == _normalise_host(target.host)
        and (source.port or 5432) == (target.port or 5432)
        and (source.database or "") == (target.database or "")
    )


def _validate_target(target: URL) -> None:
    database = target.database or ""
    if not database:
        raise ValidationError("BACKUP_DATABASE_URL must include a database name.")
    if database.endswith("_test"):
        raise ValidationError("Refusing to restore a backup into a test database.")
    if database in {"template0", "template1"}:
        raise ValidationError("Choose a normal database as the Supabase backup target.")
    if database == "postgres" and _normalise_host(target.host) == "127.0.0.1":
        raise ValidationError(
            "Choose a normal application database as the backup target, not the "
            "local PostgreSQL maintenance database."
        )


def _connection_args(url: URL) -> list[str]:
    if not url.host or not url.username or not url.database:
        raise ValidationError(
            "DATABASE_URL and BACKUP_DATABASE_URL must include a host, username and database."
        )
    return [
        "-h",
        url.host,
        "-p",
        str(url.port or 5432),
        "-U",
        url.username,
        "-d",
        url.database,
    ]


def _pg_env(url: URL) -> dict[str, str]:
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = str(url.password)
    sslmode = url.query.get("sslmode")
    if sslmode:
        env["PGSSLMODE"] = str(sslmode)
    env["PGCONNECT_TIMEOUT"] = "15"
    return env


def _find_pg_tool(name: str) -> str | None:
    executable = f"{name}.exe" if os.name == "nt" else name
    if settings.pg_bin:
        candidate = Path(settings.pg_bin).expanduser() / executable
        if candidate.is_file():
            return str(candidate)

    found = shutil.which(name) or (shutil.which(executable) if os.name == "nt" else None)
    if found:
        return found

    if os.name == "nt":
        for version in ("18", "17", "16", "15", "14"):
            candidate = Path(rf"C:\Program Files\PostgreSQL\{version}\bin") / executable
            if candidate.is_file():
                return str(candidate)
    return None


def _run_pg_tool(
    tool: str,
    args: list[str],
    url: URL,
    *,
    timeout: int,
) -> None:
    command = [tool, "-w", *args]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            env=_pg_env(url),
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AppError(
            f"{Path(tool).name} timed out after {timeout} seconds.",
            status_code=504,
            code="backup_timeout",
        ) from exc
    except OSError as exc:
        raise AppError(
            f"Could not start {Path(tool).name}: {exc}",
            status_code=503,
            code="backup_unavailable",
        ) from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        if len(detail) > 800:
            detail = f"{detail[:800]}â€¦"
        raise AppError(
            f"{Path(tool).name} failed. {detail or 'No error output was returned.'}",
            status_code=500,
            code="backup_failed",
        )


def _read_state(backup_dir: Path) -> dict[str, Any] | None:
    path = backup_dir / STATE_FILE
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _write_state(backup_dir: Path, payload: dict[str, Any]) -> None:
    backup_dir.mkdir(parents=True, exist_ok=True)
    path = backup_dir / STATE_FILE
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    temporary.replace(path)


def _state_backup_path(backup_dir: Path, state: dict[str, Any] | None) -> Path | None:
    """Return the dump recorded by the last successful in-app backup.

    The state file, not the newest file in ``backups/``, is the source of truth:
    a dump only proves that pg_dump ran, not that it was restored into the
    current Supabase target. Restricting the name to a single path component
    also keeps a hand-edited state file from pointing outside ``backups/``.
    """
    if not state:
        return None
    name = state.get("backup_file")
    if (
        not isinstance(name, str)
        or not name
        or Path(name).name != name
        or not name.endswith(".dump")
    ):
        return None
    candidate = backup_dir / name
    return candidate if candidate.is_file() else None


def _state_matches_source_and_target(
    state: dict[str, Any], source: URL, target: URL
) -> bool:
    """Reject a backup state that belongs to another database or backup target.

    Older state files may not contain all fields; missing fields are treated as
    compatible so an upgrade does not unnecessarily invalidate a valid backup.
    """
    expected = (
        ("source_host", source.host or "", True),
        ("source_database", source.database or "", False),
        ("target_host", target.host or "", True),
        ("target_database", target.database or "", False),
    )
    for key, current, case_insensitive in expected:
        recorded = state.get(key)
        if recorded is None:
            continue
        recorded_text = str(recorded)
        if case_insensitive:
            if _normalise_host(recorded_text) != _normalise_host(current):
                return False
        elif recorded_text != current:
            return False
    return True


def _supabase_dump_files(backup_dir: Path) -> list[Path]:
    """List dumps created by the in-app Supabase backup.

    Local file backups use ``postgres-public-*`` and are deliberately excluded
    so the two retention policies cannot delete each other's history.
    """
    if not backup_dir.is_dir():
        return []
    return sorted(
        backup_dir.glob(SUPABASE_DUMP_GLOB),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return _as_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def _latest_change(db: Session) -> datetime | None:
    value = db.scalar(select(func.max(AuditLog.created_at)))
    return _as_utc(value)


def _count_rows(target: URL) -> dict[str, int]:
    engine = create_engine(
        target.set(drivername="postgresql+psycopg"),
        pool_pre_ping=True,
        future=True,
    )
    try:
        with engine.connect() as connection:
            return {
                table: int(
                    connection.execute(text(f'SELECT count(*) FROM "{table}"')).scalar_one()
                )
                for table in COUNTED_TABLES
            }
    finally:
        engine.dispose()


def get_backup_status(db: Session) -> BackupStatus:
    source = _source_url()
    target = _backup_url()
    backup_dir = _resolve_backup_dir()
    state = _read_state(backup_dir)
    pg_dump = _find_pg_tool("pg_dump")
    pg_restore = _find_pg_tool("pg_restore")
    pg_tools_available = bool(pg_dump and pg_restore)

    configured = bool(target and not _same_database(source, target))
    last_backup_at: datetime | None = None
    last_backup_file: str | None = None
    last_backup_size_bytes: int | None = None
    covered_through: datetime | None = None

    state_dump = _state_backup_path(backup_dir, state)
    if (
        state is not None
        and state_dump is not None
        and target is not None
        and _state_matches_source_and_target(state, source, target)
    ):
        info = state_dump.stat()
        last_backup_file = state_dump.name
        last_backup_size_bytes = info.st_size
        last_backup_at = _parse_datetime(state.get("backup_at")) or datetime.fromtimestamp(
            info.st_mtime, tz=UTC
        )
        covered_through = _parse_datetime(state.get("covered_through")) or last_backup_at

    last_change_at = _latest_change(db)
    if last_backup_file is None:
        backup_needed = True
    elif last_change_at is not None and (
        covered_through is None or last_change_at > covered_through
    ):
        backup_needed = True
    else:
        backup_needed = False

    running = BACKUP_LOCK.locked()
    can_backup = configured and pg_tools_available
    if target is None:
        message = (
            "Supabase backup is not configured. Set BACKUP_DATABASE_URL in backend/.env "
            "to the Supabase Session Pooler URL."
        )
    elif _same_database(source, target):
        message = (
            "The backup target points at the main database. Set BACKUP_DATABASE_URL "
            "to your Supabase database."
        )
    elif not pg_tools_available:
        message = (
            "PostgreSQL client tools were not found. Install PostgreSQL or set PG_BIN "
            "to the folder containing pg_dump and pg_restore."
        )
    elif running:
        message = "A Supabase backup is currently running."
    elif last_backup_file is None:
        message = "No Supabase backup has been created for this target yet."
    elif backup_needed:
        message = "Changes have been made since the last Supabase backup."
    else:
        message = "The Supabase backup is up to date."

    return BackupStatus(
        configured=configured,
        pg_tools_available=pg_tools_available,
        can_backup=can_backup,
        backup_needed=backup_needed,
        backup_running=running,
        source_host=source.host,
        source_database=source.database,
        target_host=target.host if target else None,
        target_database=target.database if target else None,
        last_backup_at=last_backup_at,
        last_backup_file=last_backup_file,
        last_backup_size_bytes=last_backup_size_bytes,
        last_change_at=last_change_at,
        covered_through=covered_through,
        message=message,
    )


def create_backup(db: Session) -> BackupResult:
    source = _source_url()
    target = _backup_url()
    if target is None:
        raise ValidationError(
            "Supabase backup is not configured. Set BACKUP_DATABASE_URL in backend/.env."
        )
    if _same_database(source, target):
        raise ValidationError(
            "BACKUP_DATABASE_URL points at the same database as DATABASE_URL. "
            "Set it to your Supabase database."
        )
    _validate_target(target)

    pg_dump = _find_pg_tool("pg_dump")
    pg_restore = _find_pg_tool("pg_restore")
    if not pg_dump or not pg_restore:
        raise AppError(
            "pg_dump and pg_restore are required for Supabase backups. Install PostgreSQL "
            "or set PG_BIN in backend/.env.",
            status_code=503,
            code="backup_unavailable",
        )

    if not BACKUP_LOCK.acquire(blocking=False):
        raise ConflictError("A Supabase backup is already running.")

    backup_dir = _resolve_backup_dir()
    temporary: Path | None = None
    started = time.perf_counter()
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        covered_through = _latest_change(db)
        timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        final = backup_dir / f"{SUPABASE_DUMP_PREFIX}{timestamp}.dump"
        counter = 1
        while final.exists():
            final = backup_dir / f"{SUPABASE_DUMP_PREFIX}{timestamp}-{counter}.dump"
            counter += 1
        temporary = final.with_name(f"{final.name}.part")

        _run_pg_tool(
            pg_dump,
            [
                *_connection_args(source),
                "--schema=public",
                "--format=custom",
                "--file",
                str(temporary),
            ],
            source,
            timeout=300,
        )
        _run_pg_tool(
            pg_restore,
            [
                *_connection_args(target),
                "--no-owner",
                "--no-privileges",
                "--clean",
                "--if-exists",
                "--single-transaction",
                str(temporary),
            ],
            target,
            timeout=600,
        )

        # Verify before publishing the dump/state. If verification fails, the
        # request is reported as failed and no state file claims a backup that
        # could not be read back from the target.
        counts = _count_rows(target)
        temporary.replace(final)

        completed_at = datetime.now(UTC)
        _write_state(
            backup_dir,
            {
                "backup_at": completed_at.isoformat(),
                "backup_file": final.name,
                "covered_through": covered_through.isoformat() if covered_through else None,
                "source_host": source.host,
                "source_database": source.database,
                "target_host": target.host,
                "target_database": target.database,
                "counts": counts,
            },
        )

        old_dumps = _supabase_dump_files(backup_dir)[settings.backup_keep :]
        for old_dump in old_dumps:
            old_dump.unlink(missing_ok=True)

        size_bytes = final.stat().st_size
        duration = time.perf_counter() - started
        logger.info(
            "Supabase backup completed: %s (%s bytes, %.1fs, %s)",
            final.name,
            size_bytes,
            duration,
            target.database,
        )
        return BackupResult(
            backup_at=completed_at,
            backup_file=final.name,
            size_bytes=size_bytes,
            duration_seconds=round(duration, 2),
            covered_through=covered_through,
            target_database=target.database or "",
            counts=counts,
        )
    except Exception:
        if temporary is not None and temporary.exists():
            temporary.unlink(missing_ok=True)
        raise
    finally:
        BACKUP_LOCK.release()
