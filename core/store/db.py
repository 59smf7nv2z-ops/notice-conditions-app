"""SQLite 연결·경로·마이그레이션.

- 경로(환경변수): APP_DATA_DIR(기본 data/), APP_DB_PATH(기본 $APP_DATA_DIR/app.db), APP_CACHE_DIR(기본 $APP_DATA_DIR/cache).
- 연결은 쓸 때마다 짧게 열고 닫는다(Streamlit은 세션마다 다른 스레드). WAL + busy_timeout으로 동시 쓰기를 기다린다.
- 마이그레이션: migrations/NNN_*.sql을 번호 순서로 한 번씩. SQL은 IF NOT EXISTS로 써서 두 프로세스가 동시에 켜져도 안전하다.
  PostgreSQL로 옮길 때: INTEGER PRIMARY KEY → GENERATED ALWAYS AS IDENTITY, ? → %s, INSERT OR IGNORE → ON CONFLICT DO NOTHING.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = Path(__file__).with_name("migrations")
KST = ZoneInfo("Asia/Seoul")


def data_dir() -> Path:
    return Path(os.environ.get("APP_DATA_DIR") or ROOT / "data")


def db_path() -> Path:
    return Path(os.environ.get("APP_DB_PATH") or data_dir() / "app.db")


def cache_dir() -> Path:
    return Path(os.environ.get("APP_CACHE_DIR") or data_dir() / "cache")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today() -> str:
    """사용량 카운터의 날짜(한국 시간)."""
    return datetime.now(KST).date().isoformat()


@contextmanager
def connect(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """with connect() as conn: … 끝나면 커밋, 예외면 되돌리고 닫는다."""
    path = Path(path or db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def migrate(path: Path | None = None) -> int:
    """아직 적용하지 않은 마이그레이션을 적용하고 현재 버전을 돌려준다."""
    with connect(path) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
        done = {r[0] for r in conn.execute("SELECT version FROM schema_version")}
    for f in sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql")):
        v = int(f.name[:3])
        if v in done:
            continue
        with connect(path) as conn:
            conn.executescript(f.read_text(encoding="utf-8"))
            conn.execute("INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?)", (v, now()))
    with connect(path) as conn:
        return conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]
