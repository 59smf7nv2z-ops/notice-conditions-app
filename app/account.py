"""지금 사용자(회원·게스트). 로그인·회원가입·게스트 진입 화면은 진입·허브 셸(app/entry_shell.py)이 그린다.

세션: st.session_state["account"] = {"account_id": int | None, "login_id": str | None, "guest": bool}.
약관이 바뀌었거나 동의 기록이 없는 계정(예전 APP_ID 관리자)은 셸 로그인 모달에서 동의를 마쳐야 들어간다(account_pending).
"""

from __future__ import annotations

import streamlit as st


SESSION_KEY = "account"
PENDING_KEY = "account_pending"


def current() -> dict | None:
    row = st.session_state.get(SESSION_KEY)
    return row if isinstance(row, dict) else None


def is_member() -> bool:
    row = current()
    return bool(row and row.get("account_id") and not row.get("guest"))


def _enter(account_id: int | None, login_id: str | None, guest: bool = False) -> None:
    st.session_state.pop(PENDING_KEY, None)
    st.session_state[SESSION_KEY] = {"account_id": account_id, "login_id": login_id, "guest": guest}


def own_notices() -> list:
    """이 사용자의 검수 공고: 세션 공고(게스트·방금 저장) + 계정 저장 공고. 공용 공고(data/notices)는 따로."""
    out = list(st.session_state.get("session_notices", []))
    if is_member():
        from core.store import saved

        out += [s.notice for s in saved.list_notices(current()["account_id"])]
    return out
