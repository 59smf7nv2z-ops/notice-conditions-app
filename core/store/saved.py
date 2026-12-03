"""계정별 저장: 공고(조건·원본 파일), 건물 목록, 안내문·상급자 보고서 틀. 화면은 Phase 2·4에서 붙인다.

- 모든 함수의 첫 인자는 account_id이고, 조건에 항상 account_id를 넣는다 → 다른 계정의 행은 읽지도 지우지도 못한다.
- 올린 파일은 $APP_DATA_DIR/files/{account_id}/{sha256}{확장자}에 둔다(같은 내용은 한 번만). DB에는 data 폴더 기준 상대 경로.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from core.conditions import NoticeConditions
from core.store import db

KINDS = ("letter", "report")
BASES = ("notice", "ordinance")


@dataclass(frozen=True)
class SavedNotice:
    id: int
    sigungu_cd: str
    title: str
    notice: NoticeConditions
    file_name: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class SavedList:
    id: int
    sigungu_cd: str
    label: str
    basis: str
    notice_id: str | None
    bjdong_cds: list[str]
    pks: list[str]
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class SavedTemplate:
    id: int
    kind: str
    name: str
    body: str
    meta: dict
    created_at: str
    updated_at: str


def _summary(n: NoticeConditions) -> tuple[str, str]:
    return (n.sigungu_codes[0] if n.sigungu_codes else ""), (n.program_name or n.notice_id)


def _store_file(account_id: int, name: str, data: bytes) -> tuple[str, str]:
    """(파일 키, sha256). 내용은 saved_files 표에 둔다(DATABASE_URL이면 PostgreSQL에 함께 남는다)."""
    sha = hashlib.sha256(data).hexdigest()
    rel = (Path("files") / str(account_id) / f"{sha}{Path(name).suffix.lower()[:10]}").as_posix()
    with db.connect() as conn:
        conn.execute("INSERT INTO saved_files (path, data) VALUES (?, ?) ON CONFLICT (path) DO NOTHING", (rel, data))
    return rel, sha


# ---------------------------------------------------------------- 공고


def save_notice(account_id: int, notice: NoticeConditions, file: tuple[str, bytes] | None = None) -> int:
    sgg, title = _summary(notice)
    name, rel, sha = (file[0], *_store_file(account_id, *file)) if file else (None, None, None)
    now = db.now()
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO saved_notices (account_id, sigungu_cd, title, notice_json, file_name, file_path, file_sha256, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (account_id, sgg, title, notice.model_dump_json(), name, rel, sha, now, now),
        )
        return cur.fetchone()[0]


def list_notices(account_id: int) -> list[SavedNotice]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM saved_notices WHERE account_id = ? ORDER BY updated_at DESC, id DESC", (account_id,)).fetchall()
    return [SavedNotice(r["id"], r["sigungu_cd"], r["title"], NoticeConditions.model_validate_json(r["notice_json"]),
                        r["file_name"], r["created_at"], r["updated_at"]) for r in rows]


def update_notice(account_id: int, notice_row_id: int, notice: NoticeConditions) -> None:
    sgg, title = _summary(notice)
    with db.connect() as conn:
        cur = conn.execute(
            "UPDATE saved_notices SET sigungu_cd = ?, title = ?, notice_json = ?, updated_at = ? WHERE id = ? AND account_id = ?",
            (sgg, title, notice.model_dump_json(), db.now(), notice_row_id, account_id),
        )
    if cur.rowcount == 0:
        raise LookupError("저장된 공고를 찾지 못했습니다.")


def notice_file(account_id: int, notice_row_id: int) -> tuple[str, bytes] | None:
    with db.connect() as conn:
        r = conn.execute("SELECT file_name, file_path FROM saved_notices WHERE id = ? AND account_id = ?",
                         (notice_row_id, account_id)).fetchone()
        f = conn.execute("SELECT data FROM saved_files WHERE path = ?", (r["file_path"],)).fetchone() if r and r["file_path"] else None
    if not r or not r["file_path"]:
        return None
    if f:
        return r["file_name"], bytes(f["data"])
    path = db.data_dir() / r["file_path"]  # 표가 생기기 전에 디스크에 저장한 파일
    return (r["file_name"], path.read_bytes()) if path.exists() else None


def delete_notice(account_id: int, notice_row_id: int) -> None:
    """행을 지우고, 그 파일을 쓰는 행이 더 없으면 파일도 지운다."""
    with db.connect() as conn:
        r = conn.execute("SELECT file_path FROM saved_notices WHERE id = ? AND account_id = ?", (notice_row_id, account_id)).fetchone()
        if not r:
            return
        conn.execute("DELETE FROM saved_notices WHERE id = ? AND account_id = ?", (notice_row_id, account_id))
        still = r["file_path"] and conn.execute("SELECT 1 FROM saved_notices WHERE file_path = ?", (r["file_path"],)).fetchone()
        if r["file_path"] and not still:
            conn.execute("DELETE FROM saved_files WHERE path = ?", (r["file_path"],))
    if r["file_path"] and not still:
        (db.data_dir() / r["file_path"]).unlink(missing_ok=True)


# ---------------------------------------------------------------- 건물 목록


def save_building_list(account_id: int, sigungu_cd: str, label: str, basis: str, notice_id: str | None,
                       bjdong_cds: list[str], pks: list[str]) -> int:
    if basis not in BASES:
        raise ValueError(f"basis는 {BASES} 중 하나: {basis}")
    now = db.now()
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO saved_building_lists (account_id, sigungu_cd, label, basis, notice_id, bjdong_cds_json, pks_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (account_id, sigungu_cd, label, basis, notice_id, json.dumps(list(bjdong_cds)), json.dumps(list(pks)), now, now),
        )
        return cur.fetchone()[0]


def list_building_lists(account_id: int) -> list[SavedList]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM saved_building_lists WHERE account_id = ? ORDER BY updated_at DESC, id DESC",
                            (account_id,)).fetchall()
    return [SavedList(r["id"], r["sigungu_cd"], r["label"], r["basis"], r["notice_id"], json.loads(r["bjdong_cds_json"]),
                      json.loads(r["pks_json"]), r["created_at"], r["updated_at"]) for r in rows]


def delete_building_list(account_id: int, list_id: int) -> None:
    with db.connect() as conn:
        conn.execute("DELETE FROM saved_building_lists WHERE id = ? AND account_id = ?", (list_id, account_id))


# ---------------------------------------------------------------- 틀(안내문·상급자 보고서)


def save_template(account_id: int, kind: str, name: str, body: str, meta: dict | None = None) -> int:
    """같은 종류·이름이면 덮어쓴다(id는 그대로)."""
    if kind not in KINDS:
        raise ValueError(f"kind는 {KINDS} 중 하나: {kind}")
    now = db.now()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO templates (account_id, kind, name, body, meta_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (account_id, kind, name) DO UPDATE SET body = excluded.body, meta_json = excluded.meta_json, "
            "updated_at = excluded.updated_at",
            (account_id, kind, name, body, json.dumps(meta or {}, ensure_ascii=False), now, now),
        )
        return conn.execute("SELECT id FROM templates WHERE account_id = ? AND kind = ? AND name = ?",
                            (account_id, kind, name)).fetchone()[0]


def list_templates(account_id: int, kind: str) -> list[SavedTemplate]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM templates WHERE account_id = ? AND kind = ? ORDER BY updated_at DESC, id DESC",
                            (account_id, kind)).fetchall()
    return [SavedTemplate(r["id"], r["kind"], r["name"], r["body"], json.loads(r["meta_json"]), r["created_at"], r["updated_at"])
            for r in rows]


def delete_template(account_id: int, template_id: int) -> None:
    with db.connect() as conn:
        conn.execute("DELETE FROM templates WHERE id = ? AND account_id = ?", (template_id, account_id))
