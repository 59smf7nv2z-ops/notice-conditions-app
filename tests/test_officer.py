from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.officer import _full_name, parse
from core import regions


def test_parse_fills_name_from_lawd_cd():
    row = parse("jongno-1", "", "11110")
    assert row["officer_id"] == "jongno-1"
    assert row["lawd_cd"] == "11110"
    assert "종로구" in row["jurisdiction_name"]


def test_parse_strips_non_digits():
    row = parse("a", "서울특별시 종로구", "11110 ")
    assert row["lawd_cd"] == "11110"


def test_parse_errors():
    assert "담당자" in parse("", "서울특별시 종로구", "11110")
    assert "5자리" in parse("a", "서울특별시 종로구", "111")
    assert "지자체" in parse("a", "", "00000")


def test_selectbox_mapping_uses_official_sigungu_codes():
    seoul = dict(regions.list_sigungu("서울특별시"))
    assert seoul["11110"] == "종로구"
    assert seoul["11680"] == "강남구"
    gyeonggi = dict(regions.list_sigungu("경기도"))
    assert "41131" in gyeonggi  # 성남시 수정구 (대장 조회는 구 단위)
    assert _full_name("서울특별시", "종로구") == "서울특별시 종로구"


APP = str(Path(__file__).resolve().parents[1] / "app" / "main.py")


@pytest.mark.parametrize("stage", ["home", "work"])
def test_nothing_runs_before_login(stage):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["stage"] = stage
    at.run()
    assert [b.key for b in at.button] == ["login-login", "signup-submit"]  # 로그인 전에는 로그인·가입뿐
    at.text_input(key="login-id").input("nobody")
    at.text_input(key="login-pw").input("wrong-password")
    at.button(key="login-login").click().run()
    assert "officer_session" not in at.session_state and at.error

    _signup(at, officer_id="member1")
    at = _login("member1")
    assert not at.exception and at.session_state["officer_session"]["lawd_cd"] == "11110"
    assert "login-pw" not in at.session_state
    assert any("환영합니다" in m.value and "member1" in m.value and "관할" in m.value for m in at.markdown)
    # 로그아웃은 해당 화면의 버튼으로
    key = [b.key for b in at.button if str(b.key).endswith("-logout")][0]
    at.button(key=key).click().run()
    assert not at.exception and [b.key for b in at.button] == ["login-login", "signup-submit"]


def _app():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def _signup(at, officer_id="newbie", pw="password-123", again=None):
    at.text_input(key="signup-id").input(officer_id)
    at.text_input(key="signup-pw").input(pw)
    at.text_input(key="signup-pw2").input(pw if again is None else again)
    at.button(key="signup-submit").click().run()
    assert not at.exception


def _login(officer_id="newbie", pw="password-123"):
    at = _app()
    at.text_input(key="login-id").input(officer_id)
    at.text_input(key="login-pw").input(pw)
    at.button(key="login-login").click().run()
    assert not at.exception
    return at


def test_signup_then_login_without_approval():
    at = _app()
    for bad in ({"again": "different-123"}, {"pw": "short"}, {"officer_id": "a b"}):
        _signup(at, **bad)
        assert at.error and not at.success, bad
    at.selectbox(key="signup-sgg-서울특별시").select("강남구")
    _signup(at, officer_id="NewBie")
    assert at.success and "officer_session" not in at.session_state
    _signup(at, officer_id="newbie")  # 같은 ID(대소문자 무시)는 다시 못 만든다
    assert any("이미 있는" in e.value for e in at.error)

    member = _login()
    assert member.session_state["officer_session"] == {"officer_id": "newbie", "jurisdiction_name": "서울특별시 강남구", "lawd_cd": "11680"}

    from core import accounts

    accounts.delete("newbie")
    member.run()  # 삭제된 계정은 다음 동작에서 바로 로그인 화면으로
    assert not member.exception and "officer_session" not in member.session_state
    assert "officer_session" not in _login().session_state


def test_old_accounts_without_approval_column_stay_usable(tmp_path, monkeypatch):
    import sqlite3

    from core import accounts

    db = tmp_path / "old.db"
    monkeypatch.setenv("APP_USERS_DB", str(db))
    with sqlite3.connect(db) as conn:
        conn.execute("create table officer (officer_id text primary key, salt blob not null, password_hash blob not null,"
                     " lawd_cd text not null, created_at text not null)")
        conn.execute("insert into officer values ('olduser', ?, ?, '11110', '2026-12-01')",
                     (b"s" * 16, accounts._hash("password-123", b"s" * 16)))
    conn.close()
    assert accounts.authenticate("olduser", "password-123")["approved"] is True
    accounts.create("newuser", "password-123", "11110")
    assert accounts.authenticate("newuser", "password-123")["approved"] is True


def test_password_is_not_stored_in_plain_text(tmp_path, monkeypatch):
    from core import accounts

    db = tmp_path / "u.db"
    monkeypatch.setenv("APP_USERS_DB", str(db))
    assert accounts.authenticate("nobody", "x") is None and not db.exists()
    accounts.create("officer1", "plain-secret-99", "11110")
    assert b"plain-secret-99" not in db.read_bytes()
    assert accounts.authenticate(" Officer1 ", "plain-secret-99")["lawd_cd"] == "11110"
    assert accounts.authenticate("officer1", "plain-secret-98") is None
    with pytest.raises(accounts.AccountError):
        accounts.create("OFFICER1", "another-pw-00", "11110")
