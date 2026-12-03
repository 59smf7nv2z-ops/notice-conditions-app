"""계정별 저장: 공고(조건·원본 파일), 건물 목록, 안내문·상급자 보고서 틀을 saved_works 한 표에 둔다.

- 행마다 mode('general'|'work': 불러올 때 갈 화면)와 kind, kind별 JSON(payload_json).
  notice: NoticeConditions JSON · list: {basis, notice_id, bjdong_cds, pks} · *_template: {body, meta}
  general_check(mode='general'): {result: GeneralResult, notice: NoticeConditions | None, sources: [[제목, 주소]]}
- 모든 함수의 첫 인자는 account_id이고, 조건에 항상 account_id를 넣는다 → 다른 계정의 행은 읽지도 지우지도 못한다.
- 올린 파일 내용은 saved_files 표(키 files/{account_id}/{sha256}{확장자}, 같은 내용은 한 번만).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from core.conditions import NoticeConditions
from core.store import db

KINDS = ("letter", "report")  # 틀 종류(화면에서 쓰는 이름). 표에는 '{kind}_template'
BASES = ("notice", "ordinance")
NOTICE, LIST = "notice", "list"


@dataclass(frozen=True)
class SavedWork:
    """저장된 작업 목록 한 줄(종류와 상관없이)."""

    id: int
    mode: str
    kind: str
    sigungu_cd: str | None
    title: str
    payload: dict
    file_name: str | None
    created_at: str
    updated_at: str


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


def _insert(account_id: int, kind: str, sigungu_cd: str | None, title: str, payload: str, mode: str = "work",
            file_name: str | None = None, file_path: str | None = None) -> int:
    now = db.now()
    with db.connect() as conn:
        return conn.execute(
            "INSERT INTO saved_works (account_id, mode, kind, sigungu_cd, title, payload_json, file_name, file_path, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (account_id, mode, kind, sigungu_cd, title, payload, file_name, file_path, now, now),
        ).fetchone()[0]


def _rows(account_id: int, kind: str | None = None) -> list:
    sql, args = "SELECT * FROM saved_works WHERE account_id = ?", [account_id]
    if kind:
        sql, args = sql + " AND kind = ?", [*args, kind]
    with db.connect() as conn:
        return conn.execute(sql + " ORDER BY updated_at DESC, id DESC", tuple(args)).fetchall()


def _delete(account_id: int, work_id: int, kinds: tuple[str, ...] = ()) -> None:
    """행을 지우고, 그 파일을 쓰는 행이 더 없으면 파일도 지운다. kinds를 주면 그 종류일 때만."""
    sql, args = "SELECT file_path FROM saved_works WHERE id = ? AND account_id = ?", (work_id, account_id)
    if kinds:
        sql, args = sql + f" AND kind IN ({', '.join('?' * len(kinds))})", (*args, *kinds)
    with db.connect() as conn:
        r = conn.execute(sql, args).fetchone()
        if not r:
            return
        conn.execute("DELETE FROM saved_works WHERE id = ? AND account_id = ?", (work_id, account_id))
        rel = r["file_path"]
        orphan = bool(rel) and not conn.execute("SELECT 1 FROM saved_works WHERE file_path = ?", (rel,)).fetchone()
        if orphan:
            conn.execute("DELETE FROM saved_files WHERE path = ?", (rel,))
    if orphan:
        (db.data_dir() / rel).unlink(missing_ok=True)  # saved_files 표가 생기기 전에 디스크에 둔 파일


# ---------------------------------------------------------------- 모아 보기


def list_works(account_id: int, mode: str | None = None) -> list[SavedWork]:
    """이 계정의 저장 내역 전부(최근 순). mode를 주면 그 화면 것만."""
    return [SavedWork(r["id"], r["mode"], r["kind"], r["sigungu_cd"], r["title"], json.loads(r["payload_json"]), r["file_name"],
                      r["created_at"], r["updated_at"])
            for r in _rows(account_id) if mode is None or r["mode"] == mode]


def delete_work(account_id: int, work_id: int) -> None:
    _delete(account_id, work_id)


def save_general(account_id: int, sigungu_cd: str, title: str, payload: dict) -> int:
    """일반인용 예비 확인 결과(app/general/result.payload). 불러오면 일반인용 결과 화면."""
    return _insert(account_id, "general_check", sigungu_cd, title, json.dumps(payload, ensure_ascii=False), mode="general")


# ---------------------------------------------------------------- 공고


def _summary(n: NoticeConditions) -> tuple[str, str]:
    return (n.sigungu_codes[0] if n.sigungu_codes else ""), (n.program_name or n.notice_id)


def _store_file(account_id: int, name: str, data: bytes) -> str:
    """파일 키. 내용은 saved_files 표에 둔다(DATABASE_URL이면 PostgreSQL에 함께 남는다)."""
    sha = hashlib.sha256(data).hexdigest()
    rel = (Path("files") / str(account_id) / f"{sha}{Path(name).suffix.lower()[:10]}").as_posix()
    with db.connect() as conn:
        conn.execute("INSERT INTO saved_files (path, data) VALUES (?, ?) ON CONFLICT (path) DO NOTHING", (rel, data))
    return rel


def save_notice(account_id: int, notice: NoticeConditions, file: tuple[str, bytes] | None = None) -> int:
    sgg, title = _summary(notice)
    name, rel = (file[0], _store_file(account_id, *file)) if file else (None, None)
    return _insert(account_id, NOTICE, sgg, title, notice.model_dump_json(), file_name=name, file_path=rel)


def list_notices(account_id: int) -> list[SavedNotice]:
    return [SavedNotice(r["id"], r["sigungu_cd"], r["title"], NoticeConditions.model_validate_json(r["payload_json"]),
                        r["file_name"], r["created_at"], r["updated_at"]) for r in _rows(account_id, NOTICE)]


def update_notice(account_id: int, notice_row_id: int, notice: NoticeConditions) -> None:
    sgg, title = _summary(notice)
    with db.connect() as conn:
        cur = conn.execute(
            "UPDATE saved_works SET sigungu_cd = ?, title = ?, payload_json = ?, updated_at = ? WHERE id = ? AND account_id = ? AND kind = ?",
            (sgg, title, notice.model_dump_json(), db.now(), notice_row_id, account_id, NOTICE),
        )
    if cur.rowcount == 0:
        raise LookupError("저장된 공고를 찾지 못했습니다.")


def notice_file(account_id: int, notice_row_id: int) -> tuple[str, bytes] | None:
    with db.connect() as conn:
        r = conn.execute("SELECT file_name, file_path FROM saved_works WHERE id = ? AND account_id = ? AND kind = ?",
                         (notice_row_id, account_id, NOTICE)).fetchone()
        f = conn.execute("SELECT data FROM saved_files WHERE path = ?", (r["file_path"],)).fetchone() if r and r["file_path"] else None
    if not r or not r["file_path"]:
        return None
    if f:
        return r["file_name"], bytes(f["data"])
    path = db.data_dir() / r["file_path"]  # 표가 생기기 전에 디스크에 저장한 파일
    return (r["file_name"], path.read_bytes()) if path.exists() else None


def delete_notice(account_id: int, notice_row_id: int) -> None:
    _delete(account_id, notice_row_id, (NOTICE,))


# ---------------------------------------------------------------- 건물 목록


def save_building_list(account_id: int, sigungu_cd: str, label: str, basis: str, notice_id: str | None,
                       bjdong_cds: list[str], pks: list[str]) -> int:
    if basis not in BASES:
        raise ValueError(f"basis는 {BASES} 중 하나: {basis}")
    payload = {"basis": basis, "notice_id": notice_id, "bjdong_cds": list(bjdong_cds), "pks": list(pks)}
    return _insert(account_id, LIST, sigungu_cd, label, json.dumps(payload, ensure_ascii=False))


def list_building_lists(account_id: int) -> list[SavedList]:
    out = []
    for r in _rows(account_id, LIST):
        p = json.loads(r["payload_json"])
        out.append(SavedList(r["id"], r["sigungu_cd"], r["title"], p["basis"], p["notice_id"], p["bjdong_cds"], p["pks"],
                             r["created_at"], r["updated_at"]))
    return out


def delete_building_list(account_id: int, list_id: int) -> None:
    _delete(account_id, list_id, (LIST,))


# ---------------------------------------------------------------- 틀(안내문·상급자 보고서)


def save_template(account_id: int, kind: str, name: str, body: str, meta: dict | None = None) -> int:
    """같은 종류·이름이면 덮어쓴다(id는 그대로)."""
    if kind not in KINDS:
        raise ValueError(f"kind는 {KINDS} 중 하나: {kind}")
    now, k = db.now(), f"{kind}_template"
    payload = json.dumps({"body": body, "meta": meta or {}}, ensure_ascii=False)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO saved_works (account_id, mode, kind, sigungu_cd, title, payload_json, created_at, updated_at) "
            "VALUES (?, 'work', ?, NULL, ?, ?, ?, ?) "
            "ON CONFLICT (account_id, kind, title) WHERE kind IN ('letter_template', 'report_template') "
            "DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at",
            (account_id, k, name, payload, now, now),
        )
        return conn.execute("SELECT id FROM saved_works WHERE account_id = ? AND kind = ? AND title = ?",
                            (account_id, k, name)).fetchone()[0]


def list_templates(account_id: int, kind: str) -> list[SavedTemplate]:
    out = []
    for r in _rows(account_id, f"{kind}_template"):
        p = json.loads(r["payload_json"])
        out.append(SavedTemplate(r["id"], kind, r["title"], p["body"], p["meta"], r["created_at"], r["updated_at"]))
    return out


def delete_template(account_id: int, template_id: int) -> None:
    _delete(account_id, template_id, tuple(f"{k}_template" for k in KINDS))
