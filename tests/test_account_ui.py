"""로그인·회원가입·게스트 화면(app/account.py). 관할 지자체 선택이 없어야 한다."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.store import accounts, db, terms

APP = str(Path(__file__).resolve().parents[1] / "app" / "main.py")
ALL = {k: t.version for k, t in terms.TERMS.items()}


@pytest.fixture(autouse=True)
def _db(monkeypatch):
    monkeypatch.setattr(accounts, "load_dotenv", lambda *a, **k: None)
    db.migrate()


def gate(stage: str = "home") -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["stage"] = stage
    at.run()
    assert not at.exception
    return at


def entered(at: AppTest) -> bool:
    return any(b.key and b.key.startswith("step-") for b in at.button)  # 처음 화면의 단계 표시줄


def count_accounts() -> int:
    with db.connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]


def test_login_screen_has_no_jurisdiction_picker():
    at = gate()
    labels = [s.label for s in at.selectbox]
    assert "시·도" not in labels and "시·군·구" not in labels
    text = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "관할" not in text and not entered(at)


def test_signup_needs_both_checkboxes_then_logs_in():
    at = gate()
    at.text_input(key="signup-id").input("newuser")
    at.text_input(key="signup-pw").input("pw123456")
    at.text_input(key="signup-pw2").input("pw123456")
    at.checkbox(key="agree-privacy").check()
    at.button(key="signup-submit").click().run()
    assert at.error and count_accounts() == 0 and not entered(at)
    at.checkbox(key="agree-service").check()
    at.button(key="signup-submit").click().run()
    assert not at.exception and count_accounts() == 1 and entered(at)
    assert at.session_state["account"]["login_id"] == "newuser" and at.session_state["account"]["guest"] is False


def test_signup_password_mismatch():
    at = gate()
    at.text_input(key="signup-id").input("newuser")
    at.text_input(key="signup-pw").input("pw123456")
    at.text_input(key="signup-pw2").input("pw123457")
    at.checkbox(key="agree-privacy").check()
    at.checkbox(key="agree-service").check()
    at.button(key="signup-submit").click().run()
    assert any("서로 다릅니다" in e.value for e in at.error) and count_accounts() == 0


def test_login_wrong_password_shows_error_then_logout():
    accounts.create_account("tester", "pw123456", ALL)
    for stage in ("home", "work"):
        at = gate(stage)
        at.text_input(key="login-id").input("tester")
        at.text_input(key="login-pw").input("wrong-pw")
        at.button(key="login-submit").click().run()
        assert at.error and "account" not in at.session_state
        at.text_input(key="login-pw").input("pw123456")
        at.button(key="login-submit").click().run()
        assert not at.exception and at.session_state["account"]["login_id"] == "tester"
        at.button(key="account-logout").click().run()
        assert not at.exception and "account" not in at.session_state and not entered(at)


def test_guest_enters_without_account():
    at = gate()
    at.button(key="guest-enter").click().run()
    assert not at.exception and entered(at)
    assert at.session_state["account"] == {"account_id": None, "login_id": None, "guest": True}


def test_bootstrap_admin_must_consent_first(monkeypatch):
    monkeypatch.setenv("APP_ID", "admin")
    monkeypatch.setenv("APP_PASSWORD", "pw123456")
    at = gate()
    at.text_input(key="login-id").input("admin")
    at.text_input(key="login-pw").input("pw123456")
    at.button(key="login-submit").click().run()
    assert not entered(at) and "account" not in at.session_state
    at.checkbox(key="consent-privacy").check()
    at.checkbox(key="consent-service").check()
    at.button(key="consent-submit").click().run()
    assert not at.exception and entered(at)
    a = accounts.authenticate("admin", "pw123456")
    assert accounts.missing_consents(a.id) == []
