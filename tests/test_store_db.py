"""앱 영구 저장소(core/store/db.py): 경로·마이그레이션·동시 쓰기."""

import threading

from core.store import db

TABLES = {"accounts", "consents", "guests", "usage_daily", "api_cache", "saved_notices", "saved_building_lists", "templates"}


def test_migrate_creates_tables_and_is_idempotent():
    assert db.migrate() == 1
    assert db.migrate() == 1
    with db.connect() as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert TABLES <= names


def test_paths_follow_env(tmp_path, monkeypatch):
    monkeypatch.delenv("APP_DB_PATH", raising=False)
    monkeypatch.delenv("APP_CACHE_DIR", raising=False)
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "d"))
    assert db.db_path() == tmp_path / "d" / "app.db" and db.cache_dir() == tmp_path / "d" / "cache"
    other = tmp_path / "x" / "my.db"
    monkeypatch.setenv("APP_DB_PATH", str(other))
    db.migrate()
    assert other.exists()


def test_concurrent_writes_do_not_lock():
    db.migrate()
    errors = []

    def bump():
        try:
            for _ in range(200):
                with db.connect() as conn:
                    conn.execute(
                        "INSERT INTO usage_daily (subject, day, kind, amount) VALUES ('s', '2026-12-01', 'k', 1) "
                        "ON CONFLICT (subject, day, kind) DO UPDATE SET amount = amount + 1"
                    )
        except Exception as e:  # noqa: BLE001 - 잠김 오류를 모아 본다
            errors.append(e)

    threads = [threading.Thread(target=bump) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    with db.connect() as conn:
        total = conn.execute("SELECT amount FROM usage_daily WHERE subject = 's'").fetchone()[0]
    assert not errors and total == 400


def test_failed_write_rolls_back():
    db.migrate()
    try:
        with db.connect() as conn:
            conn.execute("INSERT INTO usage_daily (subject, day, kind, amount) VALUES ('r', '2026-12-01', 'k', 5)")
            raise RuntimeError("중간 실패")
    except RuntimeError:
        pass
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM usage_daily WHERE subject = 'r'").fetchone()[0] == 0
