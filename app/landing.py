"""로그인 전 첫 화면: 무엇을 하는 서비스인지 + 로그인 / 회원가입 / 게스트 시작. 기본 위젯만 쓴다."""

from __future__ import annotations

import streamlit as st

from app import account

INTRO = """
지자체의 **소규모 노후 건축물 안전점검 지원 사업** 공고와 조례를 찾아, 건축물대장으로 대상 여부를 미리 확인합니다.

- **일반인용** — 내 건물 주소로 조례 기준 해당 여부를 보고, 우리 지역 지원 사업 공고를 찾아 예비로 확인합니다.
- **실무용** — 공고문을 올리거나 조례 기준으로 관내 대상 건물 목록·지도를 만들고, 안내문과 보고서를 만듭니다.

결과는 예비 확인입니다. 최종 선정은 지자체 심사로 정해집니다.
"""


def render() -> None:
    _, mid, _ = st.columns([1, 2, 1])  # 입력 칸이 화면 끝까지 늘어나지 않게(휴대폰에서는 한 줄로 쌓인다)
    with mid:
        st.title("노후건축물 안전점검 지원 찾기")
        st.markdown(INTRO)
        with st.container(border=True):
            account.render_gate()
