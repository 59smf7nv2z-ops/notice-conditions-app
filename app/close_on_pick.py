"""값이 많은 st.multiselect: 펼친 목록에서 항목을 누르면 목록을 닫는다(Streamlit은 여러 개를 고르게 열어 둔다).

보이지 않는 components v2 하나. 표시용 요소가 페이지에 있을 때만 동작한다(다른 화면의 선택 창은 그대로).
"""

from __future__ import annotations

import streamlit as st

JS = r"""
export default function (component) {
  if (window.__ncaClosePick) return;
  window.__ncaClosePick = true;
  document.addEventListener('click', (e) => {
    if (!document.querySelector('[data-nca-close-on-pick]')) return;
    const opt = e.target.closest && e.target.closest('[role="option"]');
    if (!opt || !opt.closest('[data-testid="stMultiSelectDropdown"], [data-baseweb="popover"]')) return;
    setTimeout(() => { const a = document.activeElement; if (a && a.blur) a.blur(); }, 0);  // 입력칸에서 포커스를 빼면 목록이 닫힌다
  }, true);
}
"""

_component = st.components.v2.component(
    "close_on_pick", html='<div data-nca-close-on-pick hidden></div>', js=JS, isolate_styles=False
)


def render() -> None:
    _component(key="close-on-pick", data={})
