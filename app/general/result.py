"""일반인용 카드 「예비 확인 결과」(자가진단): 경로 1·2와 저장된 이전 작업 불러오기가 함께 쓴다.

저장(회원): saved_works mode='general', kind='general_check', payload {result, notice, sources}.
"""

from __future__ import annotations

import streamlit as st

from app import account, ui
from app.shared import conditions_panel
from core import general
from core.evaluator import REASON_TEXT
from core.conditions import NoticeConditions
from core.store import saved

SHOW = 30  # 한 필지에 건물이 많으면(궁궐·단지 등 100동 넘게) 앞의 몇 동만 펼쳐 보인다


def payload(res: general.GeneralResult, notice: NoticeConditions | None, sources: list[tuple[str, str]]) -> dict:
    return {"result": res.to_payload(), "notice": notice.model_dump(mode="json") if notice else None, "sources": [list(s) for s in sources]}


def from_payload(p: dict) -> tuple[general.GeneralResult, NoticeConditions | None, list[tuple[str, str]]]:
    n = p.get("notice")
    return general.GeneralResult.from_payload(p["result"]), NoticeConditions.model_validate(n) if n else None, [tuple(s) for s in p.get("sources", [])]


RESULT_TEXT = {"PASS": "충족", "FAIL": "미충족", "UNKNOWN": "확인 필요"}  # 판정 엔진 값 → 시민에게 보이는 말(표시만)


def _checks(rows: list[dict]) -> list[dict]:
    text = {"결과": RESULT_TEXT, "사유": REASON_TEXT}  # 엔진 코드 → 쉬운 말(표시만)
    return [{k: (text[k].get(v, v) if k in text and v is not None else "" if v is None else v) for k, v in r.items()} for r in rows]


def _building(b) -> None:
    st.write(f"주용도 {b.use or '-'} · 구조 {b.structure or '-'} · 사용승인 {b.approval or '-'}"
             f"{f' ({b.age}년 경과)' if b.age is not None else ''} · 지상 {b.floors or '-'} · 연면적 {b.area or '-'}")
    if b.reason:
        st.caption(b.reason)
    if b.checks:
        st.dataframe(_checks(b.checks), hide_index=True, use_container_width=True)


def render(res: general.GeneralResult, notice: NoticeConditions | None = None, sources: list[tuple[str, str]] = (), *, key: str,
           note: str | None = None):
    """결과 카드. 맨 아래 동작 줄(결과 저장)을 돌려준다: 부르는 쪽이 다음 동작 버튼을 같은 줄에 더한다. note: 주소 확인 때 붙은 주의."""
    with ui.card(f"{key}-res", "예비 확인 결과"):
        if note:
            st.warning(note)
        _body(res, notice, sources)
        row = st.container(horizontal=True, vertical_alignment="center")
        _save(row, res, notice, sources, key)
    return row


def _body(res: general.GeneralResult, notice: NoticeConditions | None, sources: list[tuple[str, str]]) -> None:
    if not res.buildings:
        st.warning("건축물대장에서 이 지번의 건물을 찾지 못했습니다. 지번을 확인하거나, 대장이 없는 건물인지 구청에 문의하세요.")
    else:
        st.markdown(ui.status_badge(res.status, res.label, big=True), unsafe_allow_html=True)
    st.markdown(f"**{res.address}** · 판정 기준 {res.basis_name} · 기준일 {res.eval_date}")
    if res.buildings:
        first, *rest = res.buildings[:SHOW]
        if rest:
            st.markdown(f"**{first.name}** · {first.label}")
        _building(first)  # 첫 건물(가장 앞선 상태)은 카드 안에 바로, 나머지 동은 접어 둔다
        for b in rest:
            with st.expander(f"{b.name} · {b.label}"):
                _building(b)
        if len(res.buildings) > SHOW:
            st.caption(f"이 필지의 건물 {len(res.buildings)}동 중 {SHOW}동만 보입니다. 해당 가능·확인 필요인 건물이 앞에 있습니다.")
    st.caption(general.NOTICE_ONLY)  # 심사 안내는 조용한 문단
    if notice is not None:
        conditions_panel.contact(notice, list(sources))


def _save(row, res: general.GeneralResult, notice: NoticeConditions | None, sources: list[tuple[str, str]], key: str) -> None:
    if not account.is_member():
        st.caption("로그인하면 이 결과를 저장해 두고 첫 화면 아래 '저장된 이전 작업'에서 다시 볼 수 있습니다.")
        return
    if row.button("결과 저장", key=f"{key}-save", icon=":material/bookmark:"):
        title = f"{res.address} · {res.label}" + (f" · {notice.program_name or notice.notice_id}" if notice else "")
        saved.save_general(account.current()["account_id"], res.sigungu_cd, title, payload(res, notice, list(sources)))
        st.success("저장했습니다. 첫 화면 아래 '저장된 이전 작업'에서 다시 볼 수 있습니다.")
