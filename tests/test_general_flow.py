"""일반인용 경로 2 '내 지역 지원 사업 보기'(app/general/support.py): 결과 있음·없음, 공고 기준 예비 확인, 저장 후 불러오기."""

import pytest
from streamlit.testing.v1 import AppTest

from core import building_api
from core import notice_hunter as nh
from core.conditions import BusinessType, NoticeConditions
from core.llm.base import Usage
from core.llm.extractor import ClassifyResult, ExtractResult
from core.store import saved
from tests.test_app_smoke import APP, fakes, member  # noqa: F401
from tests.test_general_core import _ledger, _row

GUEST = {"account_id": None, "login_id": None, "guest": True}
CAND = nh.Candidate("종로구 소규모 노후 건축물 안전점검 지원 신청 안내", "https://www.jongno.go.kr/notice/1", "www.jongno.go.kr",
                    "2026-03-01", "web", score=9, year=2026)


def support(acc: dict) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["account"] = acc
    at.session_state["shared.mode"] = "general"
    at.session_state["general.step"] = "support"
    at.session_state["shared.region"] = {"sigungu_cd": "11110"}  # 경로 1에서 넘어온 지역
    at.run()
    assert not at.exception
    return at


@pytest.fixture
def found(monkeypatch, fakes):  # noqa: F811
    """검색하면 종로구청 글 1건, 그 글을 읽으면 경과연수 30년 공고(외부 호출 없음)."""
    monkeypatch.setattr(nh, "search_candidates", lambda *a, **k: ([CAND], 1))
    read = []

    def fake_process(cand, provider, sigungu_cd=None, session=None):
        read.append(cand.url)
        n = NoticeConditions(notice_id="jongno-2026", program_name="2026 종로구 소규모 노후건축물 안전점검", local_gov="서울특별시 종로구",
                             sigungu_codes=["11110"], business_type=BusinessType.APPLY_INSPECTION, min_years=30,
                             contact={"문의처": "건축과 02-000-0000", "신청방법": "방문 접수"}, evidence={"min_years": "준공 후 30년 이상"})
        cls = ClassifyResult(BusinessType.APPLY_INSPECTION, "근거", "high", False, Usage("mock", "mock"))
        return nh.SourceResult(cand, nh.PageContent(cand.url, "본문", []), cls, ExtractResult(n, []), status="used")

    monkeypatch.setattr(nh, "process_source", fake_process)
    monkeypatch.setattr(building_api, "fetch_dong", lambda s, b, extra=None, **k: _ledger([_row("p1", "0012", "0003")]))
    return read


def _search_and_extract(at: AppTest) -> None:
    assert at.selectbox(key="g-sido").value == "서울특별시" and at.selectbox(key="g-sgg").value == "11110"  # 넘어온 지역
    at.button(key="g-search").click().run()
    box = next(c for c in at.checkbox if c.key.startswith("g-cand-11110"))
    if not box.value:
        box.check().run()
    at.button(key="g-extract").click().run()
    assert not at.exception


def test_found_notice_then_address_gives_notice_based_check(found):
    at = support(GUEST)
    _search_and_extract(at)
    assert found == [CAND.url]
    assert any("2026 종로구" in m.value for m in at.markdown) and any("건축과 02-000-0000" in m.value for m in at.markdown)
    assert any(e.label == "고급 옵션: 조건 수정" for e in at.expander)
    at.text_input(key="general.support_check-addr").input("종로구 청운동 12-3").run()
    at.button(key="general.support_check-go").click().run()
    res = at.session_state["general.support_check"]
    assert res.basis == "notice" and res.label == "해당 가능" and res.basis_name.startswith("공고 · 2026 종로구")
    assert any("로그인하면 이 결과를 저장" in c.value for c in at.caption)  # 게스트는 저장 없음

    at.number_input[0].set_value(50)  # 고급 옵션: 경과연수 50년으로 고치면 다시 확인해야 한다
    next(b for b in at.button if b.label == "이 조건으로 확인").click().run()
    assert at.session_state["general.notice"]["notice"].min_years == 50 and "general.support_check" not in at.session_state
    at.button(key="general.support_check-go").click().run()
    assert at.session_state["general.support_check"].label == "해당 없음"


def test_no_result_offers_retry_region_and_ordinance(fakes):  # noqa: F811
    at = support(GUEST)
    at.button(key="g-search").click().run()
    assert any("지원 사업 공고를 찾지 못했습니다" in w.value for w in at.warning)
    at.button(key="g-none-ordinance").click().run()
    assert at.session_state["general.step"] == "my_building"


def test_member_saves_and_loads_from_saved_works(found, member):  # noqa: F811
    at = support(member)
    _search_and_extract(at)
    at.text_input(key="general.support_check-addr").input("종로구 청운동 12-3").run()
    at.button(key="general.support_check-go").click().run()
    at.button(key="g-s-save").click().run()
    (w,) = saved.list_works(member["account_id"], mode="general")
    assert w.kind == "general_check" and w.sigungu_cd == "11110" and "해당 가능" in w.title

    at.radio(key="top-mode").set_value("saved").run()
    at.button(key=f"sv-gload-{w.id}").click().run()
    assert not at.exception and at.session_state["shared.mode"] == "general" and at.session_state["general.step"] == "result"
    assert any("저장한 확인 결과" in h.value for h in at.subheader)
    assert any("결과: 해당 가능" in m.value for m in at.markdown) and any("건축과 02-000-0000" in m.value for m in at.markdown)


def test_region_and_address_survive_mode_switch(fakes):  # noqa: F811
    """실무용에 다녀와도(일반인용 위젯을 그리지 않은 실행이 있어도) 고른 지역·입력한 주소가 남는다."""
    at = support(GUEST)
    assert at.selectbox(key="g-sgg").value == "11110"
    at.session_state["general.step"] = "my_building"
    at.run()
    at.text_input(key="general.check-addr").input("종로구 청운동 1").run()
    at.radio(key="top-mode").set_value("work").run()
    at.radio(key="top-mode").set_value("general").run()
    assert at.text_input(key="general.check-addr").value == "종로구 청운동 1"
    at.session_state["general.step"] = "support"
    at.run()
    assert at.selectbox(key="g-sgg").value == "11110"
