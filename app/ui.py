"""작업 화면 부품: 단계 카드(지금 결정 하나만 열고, 지나온 결정은 요약 한 줄로 접는다)와 판정 상태 배지.

모양은 app/ui.css(.st-key-card-*, .st-badge), 색은 app/components/tokens.css.
"""

from __future__ import annotations

import html
from collections.abc import Callable

import streamlit as st

STATUS_CLASS = {"CANDIDATE": "ok", "NEEDS_CHECK": "check", "ORDINANCE_ONLY": "ord", "NOT_ELIGIBLE": "no"}


def card_key(key: str, state: str) -> str:
    """카드 컨테이너 key. 상태 조각 뒤에 '-'가 있어야 ui.css의 [class*="st-key-card-done-"] 같은 선택자가 맞는다."""
    return f"card-{state}-{key}"


def card(key: str, title: str, *, state: str = "on", summary: str | None = None,
         on_edit: Callable[[], None] | None = None, edit_label: str = "바꾸기"):
    """단계 카드 하나. state: 'on'(열림, 안에 그린다) | 'done'(제목·요약 한 줄 + [바꾸기], on_edit이 있을 때) | 'off'(아직 못 감, 제목만).

    접힌 카드에는 내용을 그리지 않는다(부르는 쪽이 state=='on'일 때만 안에 쓴다).
    key에 상태가 들어가 상태가 바뀔 때만 새로 그려지고, 열린 카드는 그때 한 번 올라온다(ui.css card-in).
    """
    box = st.container(border=True, key=card_key(key, state))
    if state == "done":
        row = box.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute")
        row.markdown(f'<p class="card-sum"><b>{html.escape(title)}</b><span>{html.escape(summary or "")}</span></p>',
                     unsafe_allow_html=True)
        if on_edit:
            row.button(edit_label, key=f"card-{key}-edit", type="tertiary", on_click=on_edit)
    else:
        box.subheader(title, anchor=False)
    return box


def status_badge(status: str, label: str, big: bool = False) -> str:
    """판정 상태 배지 HTML(색 점 + 이름). 색은 지도 핀과 같은 상태 색. st.markdown(..., unsafe_allow_html=True)로 쓴다."""
    cls = " ".join(filter(None, ("st-badge", STATUS_CLASS.get(status, "no"), "big" if big else "")))
    return f'<span class="{cls}">{html.escape(label)}</span>'
