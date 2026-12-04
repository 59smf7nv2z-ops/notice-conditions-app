"""실무용 처음 화면(W0): 소규모 노후건축물 검색(W2) | 사업 공고문 업로드(W1).

W2: 도 → 시·군 → 구·군 → 읍·면·동을 고르면 그 지역 조례(점검 대상 규모)를 보여 주고, '후보 건물 찾기'로 공고 없이 조례 기준 W3로 간다.
W1: 공고 파일 → 조건 추출·원문 근거 대조·검수 → 대상 시·군·구 확인·읍·면·동 선택 → W3(그 공고 기준).
웹 공고 검색은 일반인용 '내 지역 지원 사업 보기'에만 둔다(2026-12-03 결정).
"""

from __future__ import annotations

from datetime import date

import streamlit as st

from app import motion, region_picker, sidebar, state, tab_upload
from core import ordinances
from core.conditions import bound_text
from core.ordinances import OrdinanceConditions

def _go(section: str) -> None:
    st.session_state[state.MODE] = "work"
    st.session_state["stage"] = "work"
    st.session_state["screen"] = section
    st.rerun()


def select_buildings(sgg: str, notice_id: str | None = None, dongs: list[str] | None = None, screen: str = "region") -> None:
    """저장된 공고(·건물 목록)로 검색·검수 없이 작업 화면(screen)에 갈 상태만 만든다(다시 실행은 부르는 쪽).

    읍·면·동은 건물 목록에 있던 것만(없으면 직접 고른다)."""
    region_picker.select(sgg, dongs=dongs)
    if notice_id:
        st.session_state["pending_notice"] = ([sgg], notice_id)
    st.session_state.update({state.MODE: "work", "stage": "work", "screen": screen})


_bound = bound_text


def ordinance_card(o: OrdinanceConditions | None) -> None:
    st.markdown("**지자체 조례 · 소규모 노후건축물 점검 대상**")
    if o is None:
        st.caption("이 지역 조례 자료가 없습니다. 공고가 없으면 법정 기준(사용승인 후 30년 이상)으로 판정합니다.")
        return
    sc = o.effective_scale()
    parts = [f"사용승인 후 {o.min_years}년 이상" if o.min_years else "연수는 조례가 따로 정함"]
    if sc["max_floors"] is not None:
        parts.append(_bound(sc["max_floors"], sc["floors_bound"], "층"))
    if sc["max_area"] is not None:
        parts.append("연면적 " + _bound(sc["max_area"], sc["area_bound"], "㎡"))
    if o.scale_rule_type in ("DISCRETION", "NONE"):
        parts.append("규모 수치 없음(단체장 재량)" if o.scale_rule_type == "DISCRETION" else "점검대상 조문 없음")
    elif o.scale_rule_type in ("STRUCTURE_RULE_REF", "CONSTRUCTION_ACT_REF") and sc["max_floors"] is None and sc["max_area"] is None:
        parts.append("규모는 다른 법령 기준 참조(수치 확인 필요)")
    if o.use_filter:
        parts.append("용도 " + ", ".join(o.use_filter))
    if o.structure_filter:
        parts.append("구조 " + ", ".join(o.structure_filter))
    st.markdown(" · ".join(parts))
    st.caption(f"{o.ordinance_name} ({o.effective_date or '시행일 미상'})" + (f" · {o.source_article}" if o.source_article else "")
               + (" · 분류 검토 필요" if o.review_needed else ""))


def draft_card(sgg: str | None) -> None:
    draft = st.session_state.get("draft")
    if not draft:
        return
    n = draft["notice"]
    if sgg and n.sigungu_codes and sgg not in n.sigungu_codes:
        return
    old = " :orange-badge[전년도 참고용]" if n.is_prev_year(date.today()) else ""
    st.markdown(f"**추출한 공고 조건** · {n.program_name or n.notice_id} :orange-badge[미검수]{old}")
    st.markdown(n.summary() or "판정 조건을 찾지 못했습니다(법정 기준 적용)")
    state, msg = n.period_status(date.today())
    (st.success if state == "OPEN" else st.warning)(("" if state == "OPEN" else "⚠️ ") + msg)
    if draft.get("region"):
        st.caption(draft["region"])
    if draft.get("issues"):
        st.caption(f"확인할 점 {len(draft['issues'])}건 · 아래 ② 조건 검수에서 원문 근거와 함께 봅니다.")


def _draft_for(sgg: str | None) -> dict | None:
    """이 지역에 걸린 미검수 초안(없으면 None). sgg=None이면 지역과 상관없이."""
    draft = st.session_state.get("draft")
    if not draft:
        return None
    n = draft["notice"]
    if sgg and n.sigungu_codes and sgg not in n.sigungu_codes:
        return None
    return draft


def _reviewed_for(sgg: str | None, origin: str | None = None):
    """이 지역에서 '검수 완료로 저장'한 공고(없으면 None)."""
    r = st.session_state.get("reviewed")
    if not r or (origin and r.get("origin") != origin):
        return None
    n = r["notice"]
    if sgg and sgg not in n.sigungu_codes:
        return None
    return n


def review_editor(sgg: str | None) -> None:
    """② 추출한 조건 검수·수정(원문 근거, 검수 완료로 저장). 끝내야 '후보 건물 찾기'가 열린다."""
    draft = _draft_for(sgg)
    if draft is not None:
        st.markdown("##### ② 조건 검수")
        tab_upload.editor(draft)
        return
    n = _reviewed_for(sgg)
    if n is not None:
        st.success(f"② 검수 완료 · {n.program_name or n.notice_id} — 이 조건으로 후보 건물을 찾습니다.", icon=":material/task_alt:")


MODE_KEY = "home_mode"  # None | "region" | "upload"
TITLES = {"region": "소규모 노후 건축물 검색", "upload": "사업 공고 직접 업로드"}  # 셸 W0 모달 카드와 같은 이름


REVIEW_FIRST = "먼저 위 ② 조건 검수에서 원문과 대조하고 '검수 완료로 저장'을 누르세요."


def _start_row(ready: bool, ready_msg: str, wait_msg: str, pending: bool = False, ordinance_sgg: str | None = None) -> None:
    """③ 후보 건물 찾기. pending(미검수 초안)이면 잠근다(검수 → 대조 순서). ordinance_sgg: 그 지역을 공고 없이 조례 기준으로 연다."""
    st.divider()
    a, b = st.columns([1, 2])
    if a.button("③ 후보 건물 찾기 →", type="primary", disabled=pending or not ready, use_container_width=True, key="home-start"):
        if ordinance_sgg:
            st.session_state.pop("pending_notice", None)
            st.session_state[f"notice-{ordinance_sgg}-False"] = sidebar.NO_NOTICE  # 작업 화면 '공고' 휠 = 공고 없이 조례 기준
        _go("region")
    b.caption(REVIEW_FIRST if pending else ready_msg if ready else wait_msg)


def _region_panel() -> None:
    """W2 소규모 노후건축물 검색: 지역 → 조례 기준 → 후보 건물(공고 없이)."""
    with st.container(border=True, key="home-panel-region"):
        reg = region_picker.render(st, "home", row=True)
    if not reg.ready:
        return
    st.markdown(f"##### ① {reg.label} · 조례 기준")
    with st.container(border=True):
        ordinance_card(ordinances.get_ordinance(reg.sigungu_cd))
    _start_row(
        bool(reg.bjdong_cds),
        f"{reg.label} · 읍·면·동 {len(reg.bjdong_cds)}곳 선택. 다음 화면에서 '조회·판정'으로 조례 기준 대상 건물을 찾습니다.",
        "읍·면·동을 하나 이상 고르거나 '전체'를 켜세요.",
        ordinance_sgg=reg.sigungu_cd,
    )


def _upload_panel() -> None:
    """W1 사업 공고문 업로드: 파일 → 조건 추출·검수 → 대상 시·군·구 확인·읍·면·동 선택 → 후보 건물."""
    with st.container(border=True, key="home-panel-upload"):
        st.caption("HWP·HWPX·PDF·DOCX·XLSX·이미지. 여러 파일은 한 공고로 묶어 추출하고, 공고의 지자체를 지역으로 넣습니다.")
        tab_upload.upload_box("home")
    draft = st.session_state.get("draft")
    uploaded = draft is not None and draft.get("origin") == "upload"
    saved = _reviewed_for(None, origin="upload")
    if not uploaded and saved is None:
        return
    st.markdown("##### ① 공고에서 뽑은 조건")
    with st.container(border=True):
        if uploaded:
            draft_card(None)
        else:
            st.markdown(f"**공고 조건** · {saved.program_name or saved.notice_id} :green-badge[검수 완료]")
    review_editor(None)
    st.markdown("##### 대상 시·군·구 확인 · 읍·면·동 선택")
    st.caption("공고에서 읽은 지자체를 넣어 두었습니다(못 읽었으면 비어 있습니다). 맞는지 확인하고 대상 읍·면·동을 고르세요.")
    with st.container(border=True):
        reg = region_picker.render(st, "home", row=True)
    n = draft["notice"] if uploaded else saved
    if reg.ready and n.sigungu_codes and reg.sigungu_cd not in n.sigungu_codes:
        st.warning(f"고른 시·군·구가 공고 지역({n.local_gov or ', '.join(n.sigungu_codes)})과 다릅니다. 공고 조건은 공고 지역에만 씁니다.")
    if reg.ready:
        ordinance_card(ordinances.get_ordinance(reg.sigungu_cd))
    _start_row(reg.ready and bool(reg.bjdong_cds), f"{reg.label} · 읍·면·동 {len(reg.bjdong_cds)}곳.",
               "대상 시·군·구와 읍·면·동을 고르세요.", pending=_draft_for(None) is not None)


def render() -> None:
    ss = st.session_state
    mode = ss.get(MODE_KEY)
    if mode not in TITLES:  # W0에서 고르지 않고 왔다(저장 작업을 연 뒤 ①·'처음 화면으로'): 지역 검색 칸
        mode = ss[MODE_KEY] = "region"
    # 검수 전에는 ②·③을 잠그지만, 이미 다녀온 작업 화면으로는 바로 돌아간다(조회 결과·선택은 세션에 남아 있다)
    nav = {2: lambda: ss.update(stage="work", screen="region"),
           3: lambda: ss.update(stage="work", screen="letters")} if ss.get("visited_work") else None
    motion.step_bar("home", nav=nav)
    st.subheader(TITLES[mode])
    if mode == "region":
        _region_panel()
    elif mode == "upload":
        _upload_panel()
