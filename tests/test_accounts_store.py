"""계정 저장소: 파일(SQLite)과 외부 PostgreSQL이 같은 동작을 하는지, 접속 실패 때 어떻게 되는지.

PostgreSQL 점검은 TEST_DATABASE_URL(버려도 되는 시험용 데이터베이스)을 줄 때만 돈다.
"""

import os

import pytest

from core import accounts
from test_officer import _login, _signup, _app

PG = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(params=["sqlite", "postgres"])
def store(request, monkeypatch):
    if request.param == "postgres":
        if not PG:
            pytest.skip("TEST_DATABASE_URL 없음")
        import psycopg

        with psycopg.connect(PG) as conn:
            conn.execute("drop table if exists officer")
        accounts._ready.clear()
        monkeypatch.setenv("DATABASE_URL", PG)
    return request.param


def test_account_lifecycle(store):
    assert accounts.listing() == [] and accounts.authenticate("officer1", "x") is None
    accounts.create("Officer1", "password-123", "11110")
    with pytest.raises(accounts.AccountError, match="이미 있는"):
        accounts.create("officer1", "password-456", "11110")
    assert accounts.authenticate("officer1", "password-123")["approved"] is True
    assert accounts.authenticate("officer1", "password-456") is None
    assert accounts.is_approved("officer1")
    accounts.delete("officer1")
    assert accounts.listing() == [] and not accounts.is_approved("officer1")


def test_accounts_are_capped(store, monkeypatch):
    monkeypatch.setattr(accounts, "MAX_ACCOUNTS", 1)
    accounts.create("first", "password-123", "11110")
    with pytest.raises(accounts.AccountError, match="많아"):
        accounts.create("second", "password-123", "11110")


def test_screens_work_on_both_stores(store):
    _signup(_app())
    assert _login().session_state["officer_session"]["officer_id"] == "newbie"


@pytest.mark.parametrize("url", ["postgresql://u:very-secret@127.0.0.1:1/db", "psql 'postgresql://u:very-secret@h/db'"])
def test_unreachable_database_shows_error_and_hides_url(monkeypatch, url):
    monkeypatch.setenv("DATABASE_URL", url)
    member = _login()
    assert member.error and "officer_session" not in member.session_state and not member.exception
    signup = _app()
    _signup(signup)
    assert signup.error and not signup.success
    shown = " ".join(e.value for at in (member, signup) for e in at.error)
    assert "very-secret" not in shown
