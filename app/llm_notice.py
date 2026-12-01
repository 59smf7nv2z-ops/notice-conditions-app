"""외부 LLM 전송 고지. LLM을 부르는 실행 버튼 바로 옆에 둔다(샘플 모드에서는 전송하지 않는다고 알린다)."""

from __future__ import annotations

import streamlit as st

TEXT = "외부 LLM으로 데이터가 전송됩니다. 개인정보·민감정보 포함 여부를 확인하세요."
MOCK_TEXT = "샘플 모드: 외부 LLM으로 전송하지 않습니다."


def note(container=st, mock: bool = False) -> None:
    container.caption(f":material/lock: {MOCK_TEXT}" if mock else f":material/warning: {TEXT}")


def button(label: str, *, key: str, mock: bool = False, ratio: tuple[int, int] = (1, 2), container=st, **kwargs) -> bool:
    """버튼 + 오른쪽에 고지. 눌렸으면 True."""
    left, right = container.columns(list(ratio), vertical_alignment="center")
    clicked = left.button(label, key=key, use_container_width=True, **kwargs)
    note(right, mock)
    return clicked
