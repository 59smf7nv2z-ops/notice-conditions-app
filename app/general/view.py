"""일반인용: 경로 1 '내 건물 확인하기' / 경로 2 '내 지역 지원 사업 보기'. 기본 위젯만 쓴다.

상태는 general.* 키(app/state.py 계약). 경로 1은 my_building.py, 경로 2는 Phase 4에서 붙인다.
"""

from __future__ import annotations

import streamlit as st

from app.general import my_building

STEP = "general.step"  # None(경로 고르기) | 'my_building' | 'support'


def _go(step: str | None) -> None:
    st.session_state[STEP] = step


def render() -> None:
    step = st.session_state.get(STEP)
    if step is None:
        st.subheader("일반인용")
        a, b = st.columns(2)
        a.button("내 건물 확인하기", key="g-path-building", type="primary", on_click=_go, args=("my_building",), use_container_width=True)
        a.caption("주소로 건축물대장을 찾아 조례 기준에 해당하는지 봅니다.")
        b.button("내 지역 지원 사업 보기", key="g-path-support", type="primary", on_click=_go, args=("support",), use_container_width=True)
        b.caption("시·도와 시·군·구를 고르면 올해 지원 사업 공고를 찾습니다.")
        return
    st.button("← 일반인용 처음", key="g-back", on_click=_go, args=(None,))
    if step == "my_building":
        my_building.render()
    else:
        st.info("준비 중인 화면입니다.")
