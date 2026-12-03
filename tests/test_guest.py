"""게스트 식별: 서명 쿠키 + IP 해시(app/guest.py)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import guest
from core.store import db

APP = str(Path(__file__).resolve().parents[1] / "app" / "main.py")


@pytest.fixture(autouse=True)
def _db(monkeypatch):
    monkeypatch.setenv("APP_SECRET", "test-secret")
    db.migrate()


def test_cookie_sign_verify(monkeypatch):
    uid = "a" * 32
    value = guest.sign(uid)
    assert guest.verify(value) == uid
    assert guest.verify(value[:-1] + ("0" if value[-1] != "0" else "1")) is None
    assert guest.verify("") is None and guest.verify("not-a-cookie") is None
    monkeypatch.setenv("APP_SECRET", "other-secret")
    assert guest.verify(value) is None


def test_ip_hash_hides_raw_ip():
    h = guest.ip_hash("203.0.113.7")
    assert len(h) == 16 and "203" not in h and h == guest.ip_hash("203.0.113.7")


def test_guest_without_cookie_keeps_one_id_per_session():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["account"] = {"account_id": None, "login_id": None, "guest": True}
    at.session_state["shared.mode"] = "work"  # 허브를 건너뛰고 실무용
    at.run()
    first = at.session_state["guest_uid"]
    at.run()
    assert not at.exception and at.session_state["guest_uid"] == first
    with db.connect() as conn:
        rows = conn.execute("SELECT guest_id, ip_hash FROM guests").fetchall()
    assert [r["guest_id"] for r in rows] == [first]
