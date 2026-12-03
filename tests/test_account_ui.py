"""로그인 전 화면(진입·허브 셸 C1). 로그인·가입·동의·게스트 이벤트 처리는 tests/test_entry_shell.py."""

import logging
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.store import accounts, db
from tests.test_entry_shell import send, ss

APP = str(Path(__file__).resolve().parents[1] / "app" / "main.py")


@pytest.fixture(autouse=True)
def _db(monkeypatch):
    monkeypatch.setattr(accounts, "load_dotenv", lambda *a, **k: None)
    db.migrate()


def test_logged_out_page_draws_only_the_shell(monkeypatch, caplog):
    """C1에서는 셸 말고 아무 기능도 그리지 않는다(관할 지자체 선택 없음). APP_SECRET 안내는 화면이 아니라 서버 로그."""
    monkeypatch.delenv("APP_SECRET", raising=False)
    with caplog.at_level(logging.WARNING):
        at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert not at.selectbox and not at.button and not at.text_input and not at.tabs
    assert not any("APP_SECRET" in c.value for c in at.caption)


def test_bootstrap_admin_must_consent_first(monkeypatch):
    """예전 APP_ID 관리자: 첫 로그인 때 셸 로그인 모달 안에서 약관 동의를 마쳐야 들어간다."""
    monkeypatch.setenv("APP_ID", "admin")
    monkeypatch.setenv("APP_PASSWORD", "pw123456")
    a = accounts.bootstrap_from_env()
    at = send({"type": "login", "id": "admin", "pw": "pw123456"})
    assert ss(at, "account") is None and ss(at, "_props")["consent"]["login_id"] == "admin"
    send({"type": "consent", "agreed": [t["key"] for t in ss(at, "_props")["consent"]["terms"]]}, at=at)
    assert ss(at, "account")["account_id"] == a.id and accounts.missing_consents(a.id) == []
