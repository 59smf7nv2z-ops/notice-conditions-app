"""Phase 3 정리: 단건 조회 삭제, 지역을 적용·불러와도 읍·면·동을 자동으로 모두 고르지 않는다."""

import importlib.util

from core.conditions import BusinessType, NoticeConditions
from core.store import saved
from tests.test_app_smoke import fakes, member, open_home, open_work  # noqa: F401


def test_no_single_lookup_anywhere(fakes):
    at = open_work()
    text = " ".join(m.value for m in at.markdown) + " ".join(x.value for x in at.subheader)
    assert "건물 단건 조회" not in text and "저장된 건물" not in text
    assert not any(t.label == "지번주소" for t in at.text_input)
    assert importlib.util.find_spec("core.building_cache") is None and importlib.util.find_spec("app.cache_view") is None


def test_work_screen_without_dongs_asks_to_pick(fakes):
    """지역만 고르고 동은 비운 채 작업 화면에 오면, 동을 고르라는 안내만 있고 건축물대장 조회 버튼은 없다."""
    at = open_work(dongs=[])
    assert any("읍·면·동을 하나 이상 고르세요" in i.value for i in at.info)
    assert not any(b.label == "건축물대장 조회" for b in at.button)


def test_apply_region_leaves_dongs_empty():
    from app import region_picker, sidebar
    import streamlit as st

    st.session_state.clear()
    head = sidebar.apply_region(["11110"], "서울특별시 종로구")
    s = region_picker.state()
    assert (s["sgg"], s["all"], s["dongs"]) == ("11110", False, []) and "읍·면·동을 고르세요" in head


def test_saved_notice_load_needs_dong_pick(fakes, member):
    n = NoticeConditions(notice_id="jongno", program_name="종로", sigungu_codes=["11110"],
                         business_type=BusinessType.APPLY_INSPECTION, min_years=30, reviewed=True)
    sid = saved.save_notice(member["account_id"], n)
    at = open_home(None)
    at.session_state["account"] = member
    at.session_state["shared.mode"] = "saved"  # 저장된 작업에서 불러온다
    at.run()
    at.button(key=f"sv-load-{sid}").click().run()
    assert not at.exception and at.session_state["stage"] == "work"
    assert at.session_state["region"]["all"] is False and at.session_state["region"]["dongs"] == []
