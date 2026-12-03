import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# core/ 패키지와 scripts/ 모듈을 테스트에서 import 할 수 있게 한다
for p in (ROOT, ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_llm_usage_log(tmp_path, monkeypatch):
    """테스트가 실제 data/logs/llm_usage.csv에 쓰지 않도록 기본 경로를 임시 폴더로 돌린다."""
    monkeypatch.setenv("LLM_USAGE_LOG", str(tmp_path / "llm_usage_default.csv"))


@pytest.fixture(autouse=True)
def _isolate_app_data(tmp_path, monkeypatch):
    """앱 DB·캐시·저장 공고를 임시 폴더로. 로컬에서 쌓인 data/app.db·data/notices가 테스트 결과를 바꾸지 않게."""
    from core import notices

    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "appdata"))
    monkeypatch.setenv("APP_DB_PATH", str(tmp_path / "appdata" / "app.db"))
    monkeypatch.setenv("APP_CACHE_DIR", str(tmp_path / "appdata" / "cache"))
    monkeypatch.setenv("APP_ID", "")  # 실제 .env의 관리자 계정이 테스트 DB에 만들어지지 않게(빈 값은 .env가 덮지 않는다)
    monkeypatch.setenv("APP_PASSWORD", "")
    monkeypatch.setenv("NAVER_MAP_KEY_ID", "")  # 실제 .env의 네이버 지도 키로 테스트가 외부를 부르지 않게
    monkeypatch.setenv("NAVER_MAP_KEY_SECRET", "")
    monkeypatch.setenv("LLM_USAGE_LOG", str(tmp_path / "llm_usage.csv"))  # 실제 data/logs에 쓰지 않게
    # .env에 실제 접속 주소가 있어도 테스트는 쓰지 않는다. TEST_DATABASE_URL(시험용 빈 PostgreSQL)을 주면 그 DB로 돌린다
    pg = os.environ.get("TEST_DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL", pg)
    if pg:
        import psycopg

        with psycopg.connect(pg, autocommit=True) as conn:  # 테스트마다 빈 DB에서
            conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    empty = tmp_path / "notices"
    empty.mkdir()
    monkeypatch.setattr(notices, "NOTICE_DIR", empty)  # 저장소가 추적하는 공고 JSON은 없다(README뿐)
    from core import boundaries

    monkeypatch.setattr(boundaries, "STATIC_DIR", tmp_path / "boundaries")  # 저장소의 경계 파일 대신 테스트가 준비한 응답을 쓴다
    from core.store import db

    db.migrate()  # 앱은 켤 때 만든다. 테스트는 임시 DB마다
