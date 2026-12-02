"""담당자 계정 저장. 비밀번호는 원문을 저장하지 않고 salt를 붙인 PBKDF2 해시만 둔다.

저장 위치
- DATABASE_URL(.env 또는 Streamlit Secrets)이 있으면 외부 PostgreSQL(Neon 등). 웹 앱이 다시 시작돼도 남는다.
- 없으면 이 컴퓨터의 data/users.db(SQLite, APP_USERS_DB로 바꿀 수 있음). 저장소에 올리지 않는다(.gitignore).
접속 주소에는 비밀번호가 들어 있어 화면·로그·오류 문구에 싣지 않는다.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "users.db"
ITERATIONS = 600_000
ID_RULE = re.compile(r"^[a-z0-9_.-]{4,20}$")
MIN_PASSWORD = 8
MAX_ACCOUNTS = 200  # 가입이 끝없이 쌓이지 않게
TIMEOUT_SECONDS = 10

SCHEMA = """
create table if not exists officer (
  officer_id text primary key,
  salt {blob} not null,
  password_hash {blob} not null,
  lawd_cd text not null,
  created_at text not null,
  approved integer not null default 0
)
"""
_ready: set[str] = set()  # 표를 확인한 외부 데이터베이스


class AccountError(ValueError):
    pass


class StoreError(AccountError):
    """계정 저장소를 쓸 수 없음(설정·접속 문제)."""


def normalize_id(officer_id: str) -> str:
    return (officer_id or "").strip().lower()


def database_url() -> str:
    return (os.environ.get("DATABASE_URL") or "").strip()


def is_remote() -> bool:
    return bool(database_url())


def _db_path() -> Path:
    env = (os.environ.get("APP_USERS_DB") or "").strip()
    return Path(env) if env else DEFAULT_DB


class _Db:
    """SQL은 '?' 자리표시로 쓴다. PostgreSQL에서는 '%s'로 바꿔 보낸다."""

    def __init__(self, conn, mark: str):
        self.conn, self.mark = conn, mark

    def execute(self, sql: str, params: tuple = ()):
        return self.conn.execute(sql.replace("?", self.mark), params)


@contextmanager
def _connect() -> Iterator[_Db]:
    url = database_url()
    if url:
        with _postgres(url) as db:
            yield db
        return
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute(SCHEMA.format(blob="blob"))
        if "approved" not in [r[1] for r in conn.execute("pragma table_info(officer)")]:
            # 승인 절차가 없던 때(가입 코드로 가입) 만든 계정은 승인된 것으로 본다
            conn.execute("alter table officer add column approved integer not null default 1")
        yield _Db(conn, "?")
        conn.commit()
    except sqlite3.IntegrityError:
        raise AccountError("이미 있는 ID입니다.") from None
    finally:
        conn.close()


@contextmanager
def _postgres(url: str) -> Iterator[_Db]:
    if not url.startswith(("postgresql://", "postgres://")):
        raise StoreError("DATABASE_URL은 postgresql:// 로 시작해야 합니다.")
    try:
        import psycopg
    except ImportError:
        raise StoreError("외부 데이터베이스용 프로그램(psycopg)이 없습니다. requirements.txt를 다시 설치하세요.") from None
    try:
        # prepare_threshold=None: Neon의 연결 묶음(-pooler) 주소에서도 동작하게
        # client_encoding: 인코딩을 지정하지 않은(SQL_ASCII) 서버는 글자를 바이트로 돌려준다
        with psycopg.connect(url, connect_timeout=TIMEOUT_SECONDS, prepare_threshold=None, client_encoding="utf8") as conn:
            if url not in _ready:
                conn.execute(SCHEMA.format(blob="bytea"))
                conn.commit()
                _ready.add(url)
            yield _Db(conn, "%s")  # 블록이 끝나면 저장(commit), 오류면 되돌린다
    except psycopg.IntegrityError:
        raise AccountError("이미 있는 ID입니다.") from None
    except psycopg.Error:
        raise StoreError("계정 데이터베이스에 연결하지 못했습니다. DATABASE_URL과 인터넷 연결을 확인하세요.") from None


def _empty() -> bool:
    """아직 파일 저장소를 만든 적이 없는지(읽기만 할 때 파일을 만들지 않게)."""
    return not is_remote() and not _db_path().exists()


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)


def create(officer_id: str, password: str, lawd_cd: str) -> str:
    """계정을 만들고(바로 로그인할 수 있다) 저장한 ID를 돌려준다. 규칙에 어긋나거나 이미 있으면 AccountError."""
    oid = normalize_id(officer_id)
    if not ID_RULE.match(oid):
        raise AccountError("ID는 영문·숫자 4~20자로 정해 주세요(_ . - 사용 가능).")
    if len(password or "") < MIN_PASSWORD:
        raise AccountError(f"비밀번호는 {MIN_PASSWORD}자 이상이어야 합니다.")
    salt = os.urandom(16)
    with _connect() as db:
        if db.execute("select count(*) from officer").fetchone()[0] >= MAX_ACCOUNTS:
            raise AccountError("가입자가 너무 많아 지금은 받을 수 없습니다. 관리자에게 알려 주세요.")
        db.execute(
            "insert into officer (officer_id, salt, password_hash, lawd_cd, created_at, approved) values (?, ?, ?, ?, ?, 1)",
            (oid, salt, _hash(password, salt), lawd_cd, datetime.now().isoformat(timespec="seconds")),
        )
    return oid


def authenticate(officer_id: str, password: str) -> dict | None:
    """ID·비밀번호가 맞으면 {officer_id, lawd_cd, approved}, 아니면 None."""
    oid = normalize_id(officer_id)
    if _empty():
        return None
    with _connect() as db:
        row = db.execute(
            "select salt, password_hash, lawd_cd, approved from officer where officer_id = ?", (oid,)
        ).fetchone()
    if row is None or not hmac.compare_digest(_hash(password or "", bytes(row[0])), bytes(row[1])):
        return None
    return {"officer_id": oid, "lawd_cd": row[2], "approved": bool(row[3])}


def listing() -> list[dict]:
    """모든 계정을 신청 순서대로."""
    if _empty():
        return []
    with _connect() as db:
        rows = db.execute(
            "select officer_id, lawd_cd, created_at, approved from officer order by created_at, officer_id"
        ).fetchall()
    return [{"officer_id": r[0], "lawd_cd": r[1], "created_at": r[2], "approved": bool(r[3])} for r in rows]


def is_approved(officer_id: str) -> bool:
    if _empty():
        return False
    with _connect() as db:
        row = db.execute("select approved from officer where officer_id = ?", (officer_id,)).fetchone()
    return bool(row and row[0])


def approve(officer_id: str) -> None:
    with _connect() as db:
        db.execute("update officer set approved = 1 where officer_id = ?", (officer_id,))


def delete(officer_id: str) -> None:
    """신청 거절·계정 삭제."""
    with _connect() as db:
        db.execute("delete from officer where officer_id = ?", (officer_id,))
