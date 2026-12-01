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


def test_login_needs_configured_credentials(monkeypatch):
    from app import officer

    monkeypatch.setattr(officer, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("APP_ID", raising=False)
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    assert officer.credentials() is None and not officer.check("", "")
    monkeypatch.setenv("APP_ID", "tester")
    assert officer.credentials() is None
    monkeypatch.setenv("APP_PASSWORD", "test-only-pw")
    assert officer.check("tester", "test-only-pw")
    assert not officer.check("tester", "wrong") and not officer.check("other", "test-only-pw")
    assert not officer.check("tester", "")  # 새로고침 뒤 비밀번호 칸이 비면 실패


def test_nothing_runs_before_login(monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("APP_ID", "tester")
    monkeypatch.setenv("APP_PASSWORD", "test-only-pw")
    app = str(Path(__file__).resolve().parents[1] / "app" / "main.py")
    for stage in ("home", "work"):
        at = AppTest.from_file(app, default_timeout=60)
        at.session_state["stage"] = stage
        at.run()
        assert [b.key for b in at.button] == ["login-login"]
        at.text_input(key="login-id").input("tester")
        at.text_input(key="login-pw").input("wrong")
        at.button(key="login-login").click().run()
        assert "officer_session" not in at.session_state and at.error
        at.text_input(key="login-pw").input("test-only-pw")
        at.button(key="login-login").click().run()
        assert not at.exception and "officer_session" in at.session_state
        key = "home-officer-logout" if stage == "home" else "sb-officer-logout"
        at.button(key=key).click().run()
        assert not at.exception and [b.key for b in at.button] == ["login-login"]
