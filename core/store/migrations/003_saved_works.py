"""saved_notices·saved_building_lists·templates → saved_works 한 표(mode + kind + JSON). 옛 행을 옮기고 옛 표는 지운다.

JSON을 만드는 SQL 함수가 SQLite·PostgreSQL에서 달라 파이썬으로 옮긴다. 한 트랜잭션이라 중간에 실패하면 아무것도 바뀌지 않는다.
"""

import json

DDL = """
CREATE TABLE IF NOT EXISTS saved_works (
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  mode TEXT NOT NULL,                     -- 'general' | 'work': 불러올 때 어느 화면으로 갈지
  kind TEXT NOT NULL,                     -- 'notice' | 'list' | 'letter_template' | 'report_template' | 'general_check'
  sigungu_cd TEXT,                        -- 지역 묶음. 틀은 NULL
  title TEXT NOT NULL,
  payload_json TEXT NOT NULL,             -- kind별 JSON(core/store/saved.py)
  file_name TEXT,                         -- 올린 공고 원본 이름
  file_path TEXT,                         -- saved_files.path
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_works_account ON saved_works (account_id, mode, sigungu_cd);
CREATE UNIQUE INDEX IF NOT EXISTS uq_works_template ON saved_works (account_id, kind, title)
  WHERE kind IN ('letter_template', 'report_template');
"""

INSERT = ("INSERT INTO saved_works (account_id, mode, kind, sigungu_cd, title, payload_json, file_name, file_path, created_at, updated_at) "
          "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")


def run(conn) -> None:
    conn.executescript(DDL)
    rows = [(r["account_id"], "work", "notice", r["sigungu_cd"], r["title"], r["notice_json"], r["file_name"], r["file_path"],
             r["created_at"], r["updated_at"]) for r in conn.execute("SELECT * FROM saved_notices ORDER BY id")]
    for r in conn.execute("SELECT * FROM saved_building_lists ORDER BY id"):
        payload = {"basis": r["basis"], "notice_id": r["notice_id"], "bjdong_cds": json.loads(r["bjdong_cds_json"]),
                   "pks": json.loads(r["pks_json"])}
        rows.append((r["account_id"], "work", "list", r["sigungu_cd"], r["label"], json.dumps(payload, ensure_ascii=False),
                     None, None, r["created_at"], r["updated_at"]))
    for r in conn.execute("SELECT * FROM templates ORDER BY id"):
        payload = {"body": r["body"], "meta": json.loads(r["meta_json"])}
        rows.append((r["account_id"], "work", f"{r['kind']}_template", None, r["name"], json.dumps(payload, ensure_ascii=False),
                     None, None, r["created_at"], r["updated_at"]))
    if rows:
        conn.executemany(INSERT, rows)
    for t in ("saved_notices", "saved_building_lists", "templates"):
        conn.execute(f"DROP TABLE IF EXISTS {t}")
