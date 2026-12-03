"""로그인 뒤: 위쪽 용도 전환(늘 보임)과 허브(일반인용 / 실무용 / 저장된 작업 불러오기). 기본 위젯만 쓴다."""

from __future__ import annotations

import streamlit as st

from app import account, state


def go(mode: str | None) -> None:
    st.session_state[state.MODE] = mode


def top_bar() -> None:
    """용도 전환 + 사용자·로그아웃. 전환은 shared.mode만 바꾼다(다른 화면의 값은 그대로)."""
    ss = st.session_state
    modes = [m for m in state.MODES if m != "saved" or account.is_member()]  # 게스트는 저장된 작업이 없다
    if ss.get(state.MODE) not in modes:
        ss[state.MODE] = None
    ss["top-mode"] = ss[state.MODE]  # 불러오기 등 다른 곳에서 바꾼 값을 따라간다
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.radio("용도", [None, *modes], key="top-mode", horizontal=True, label_visibility="collapsed",
               format_func=lambda m: "처음" if m is None else state.MODES[m], on_change=lambda: go(ss["top-mode"]))
    account.render_status(right)


def render() -> None:
    st.subheader("무엇을 하시겠어요?")
    a, b, c = st.columns(3)
    a.button("일반인용", key="hub-general", type="primary", on_click=go, args=("general",), use_container_width=True)
    a.caption("건물주·시민: 내 건물이 조례 기준에 해당하는지, 우리 지역 지원 사업이 있는지 확인합니다.")
    b.button("실무용", key="hub-work", type="primary", on_click=go, args=("work",), use_container_width=True)
    b.caption("지자체 담당자: 공고문 업로드 또는 조례 기준 검색 → 대상 건물 목록·지도 → 안내문·보고서.")
    member = account.is_member()
    c.button("저장된 작업 불러오기", key="hub-saved", on_click=go, args=("saved",), disabled=not member, use_container_width=True)
    c.caption("저장한 공고·건물 목록·틀·확인 결과를 엽니다." if member else "로그인하면 저장한 작업을 불러올 수 있습니다(게스트는 저장하지 않습니다).")
