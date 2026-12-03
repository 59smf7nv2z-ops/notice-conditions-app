"""랜딩 → 허브(일반인용 / 실무용 / 저장된 작업) → 위쪽 상시 전환(app/landing.py, app/hub.py, app/main.py)."""

from streamlit.testing.v1 import AppTest

from core.store import saved
from tests.test_app_smoke import APP, fakes, member  # noqa: F401

GUEST = {"account_id": None, "login_id": None, "guest": True}


def started(acc: dict) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["account"] = acc
    at.run()
    assert not at.exception
    return at


def test_landing_explains_then_offers_login_signup_guest(fakes):  # noqa: F811
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("일반인용" in m.value and "실무용" in m.value for m in at.markdown)
    assert [t.label for t in at.tabs] == ["로그인", "회원가입", "게스트로 이용"]
    assert not any(b.key == "hub-work" for b in at.button)


def test_guest_hub_has_no_saved_works_and_switches_keep_state(fakes):  # noqa: F811
    at = started(GUEST)
    assert at.button(key="hub-saved").disabled and any("로그인하면" in c.value for c in at.caption)
    assert at.radio(key="top-mode").options == ["처음", "일반인용", "실무용"]  # 게스트에게는 '저장된 작업'이 없다
    at.button(key="hub-work").click().run()
    assert at.session_state["shared.mode"] == "work" and any(b.key == "home-pick-region" for b in at.button)
    at.session_state["region"] = {"sgg": "11110", "all": True, "dongs": [], "v": 3}
    at.session_state["draft_marker"] = "keep"
    at.radio(key="top-mode").set_value("general").run()
    assert not at.exception and any(b.key == "g-path-building" for b in at.button)
    at.radio(key="top-mode").set_value("work").run()  # 돌아오면 고른 지역·세션 값이 그대로
    assert at.session_state["region"]["sgg"] == "11110" and at.session_state["draft_marker"] == "keep"
    at.session_state["shared.mode"] = "saved"  # 게스트가 직접 넣어도 허브로
    at.run()
    assert at.session_state["shared.mode"] is None and any(b.key == "hub-work" for b in at.button)


def test_general_paths(fakes):  # noqa: F811
    at = started(GUEST)
    at.button(key="hub-general").click().run()
    at.button(key="g-path-support").click().run()
    assert at.session_state["general.step"] == "support"
    at.button(key="g-back").click().run()
    assert at.session_state["general.step"] is None


def test_member_saved_works_lists_templates_and_routes(fakes, member):  # noqa: F811
    tid = saved.save_template(member["account_id"], "letter", "어르신용", "{{지번주소}} 안내")
    saved.save_template(member["account_id"], "report", "월간", "구조")
    at = started(member)
    assert at.radio(key="top-mode").options == ["처음", "일반인용", "실무용", "저장된 작업"]
    at.button(key="hub-saved").click().run()
    assert any("2개 틀" in m.value for m in at.markdown)
    at.button(key=f"sv-tload-{tid}").click().run()
    ss = at.session_state
    assert not at.exception and (ss["shared.mode"], ss["stage"], ss["screen"]) == ("work", "work", "letters")
    assert any("지역(구·군)을 고르세요" in i.value for i in at.info)  # 지역을 아직 안 골랐으면 처음 화면으로 안내


def test_my_building_checks_one_lot_then_goes_to_support(fakes, monkeypatch):  # noqa: F811
    """경로 1: 지번 입력 → 필지 대장(테스트 대장) → 법정·조례 기준 결과 → '이 지역 지원 사업 바로 보기'(지역·주소 넘김)."""
    from core import building_api
    from tests.test_general_core import _ledger, _row

    calls = []
    monkeypatch.setattr(building_api, "fetch_dong", lambda s, b, extra=None, **k: calls.append(extra) or _ledger([_row("p1", "0012", "0003")]))
    at = started(GUEST)
    at.button(key="hub-general").click().run()
    at.button(key="g-path-building").click().run()
    at.text_input(key="general.check-addr").input("서울 종로구 청운동 12-3").run()
    at.button(key="general.check-go").click().run()
    assert not at.exception and calls == [{"platGbCd": "0", "bun": "0012", "ji": "0003"}]
    assert any("결과: 해당 가능" in m.value for m in at.markdown) and any("지자체 심사" in i.value for i in at.info)
    assert at.session_state["shared.region"] == {"sigungu_cd": "11110"}
    at.button(key="g-to-support").click().run()
    assert at.session_state["general.step"] == "support" and at.session_state["shared.address"]["bun"] == 12


def test_my_building_explains_bad_address(fakes):  # noqa: F811
    at = started(GUEST)
    at.session_state["shared.mode"] = "general"
    at.session_state["general.step"] = "my_building"
    at.run()
    at.text_input(key="general.check-addr").input("대흥동 10").run()
    at.button(key="general.check-go").click().run()
    assert not at.exception and any("여러 곳" in e.value for e in at.error)
    at.text_input(key="general.check-addr").input("서울 종로구 자하문로 1").run()  # 도로명, 네이버 지도 키 없음(테스트)
    at.button(key="general.check-go").click().run()
    assert any("네이버 지도 키" in e.value for e in at.error) and "general.check" not in at.session_state
