"""로그인·회원가입·게스트로 이용. 관할 지자체는 고르지 않는다(지역은 처음 화면에서 고른다).

세션: st.session_state["account"] = {"account_id": int | None, "login_id": str | None, "guest": bool}.
약관이 바뀌었거나 동의 기록이 없는 계정(예전 APP_ID 관리자)은 동의를 마쳐야 들어간다(account_pending).
"""

from __future__ import annotations

import streamlit as st

from core.store import accounts
from core.store.terms import TERMS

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


def _terms_box(key: str, prefix: str) -> bool:
    t = TERMS[key]
    with st.expander(f"{t.title} · 버전 {t.version}"):
        st.markdown(t.body.replace("\n", "  \n"))
    return st.checkbox(f"{t.title}에 동의합니다", key=f"{prefix}-{key}")


def _consent_step(pending: dict) -> None:
    st.markdown(f"**{pending['login_id']}** 계정으로 들어가려면 아래 약관에 동의해 주세요.")
    agreed = [k for k in pending["missing"] if _terms_box(k, "consent")]
    c1, c2 = st.columns(2)
    if c1.button("동의하고 시작", key="consent-submit", type="primary", use_container_width=True):
        if len(agreed) < len(pending["missing"]):
            st.error("필수 약관에 모두 동의해야 합니다.")
        else:
            accounts.record_consents(pending["account_id"], agreed)
            _enter(pending["account_id"], pending["login_id"])
            st.rerun()
    if c2.button("취소", key="consent-cancel", use_container_width=True):
        st.session_state.pop(PENDING_KEY, None)
        st.rerun()


def _login_tab() -> None:
    with st.form("login-form", border=False):
        login_id = st.text_input("ID", key="login-id", autocomplete="username")
        password = st.text_input("비밀번호", type="password", key="login-pw", autocomplete="current-password")
        submitted = st.form_submit_button("로그인", type="primary", key="login-submit", use_container_width=True)
    if not submitted:
        return
    a = accounts.authenticate(login_id, password)
    if a is None:
        st.error("ID 또는 비밀번호가 맞지 않습니다.")
        return
    missing = accounts.missing_consents(a.id)
    if missing:
        st.session_state[PENDING_KEY] = {"account_id": a.id, "login_id": a.login_id, "missing": missing}
    else:
        _enter(a.id, a.login_id)
    st.rerun()


def _signup_tab() -> None:
    login_id = st.text_input("ID", key="signup-id", help="영문 소문자·숫자·_ . - 로 4~32자", autocomplete="username")
    pw = st.text_input("비밀번호(8자 이상)", type="password", key="signup-pw", autocomplete="new-password")
    pw2 = st.text_input("비밀번호 확인", type="password", key="signup-pw2", autocomplete="new-password")
    agreed = {k: TERMS[k].version for k in TERMS if _terms_box(k, "agree")}
    if not st.button("가입하기", key="signup-submit", type="primary", use_container_width=True):
        return
    if pw != pw2:
        st.error("비밀번호가 서로 다릅니다.")
        return
    try:
        a = accounts.create_account(login_id, pw, agreed)
    except accounts.AccountError as e:
        st.error(str(e))
        return
    _enter(a.id, a.login_id)
    st.rerun()


def _guest_tab() -> None:
    st.markdown("계정 없이 바로 쓸 수 있습니다. 공고·건물 목록·안내문 틀을 **저장하는 기능만** 쓸 수 없습니다.")
    st.caption("게스트 사용량은 이 브라우저(쿠키)와 접속 주소로 하루 단위로 셉니다.")
    if st.button("게스트로 시작", key="guest-enter", use_container_width=True):
        _enter(None, None, guest=True)
        st.rerun()


def render_gate() -> None:
    """로그인 전 화면. 들어가면 st.rerun()으로 처음 화면을 그린다."""
    pending = st.session_state.get(PENDING_KEY)
    if pending:
        _consent_step(pending)
        return
    login, signup, guest = st.tabs(["로그인", "회원가입", "게스트로 이용"])
    with login:
        _login_tab()
    with signup:
        _signup_tab()
    with guest:
        _guest_tab()


def own_notices() -> list:
    """이 사용자의 검수 공고: 세션 공고(게스트·방금 저장) + 계정 저장 공고. 공용 공고(data/notices)는 따로."""
    out = list(st.session_state.get("session_notices", []))
    if is_member():
        from core.store import saved

        out += [s.notice for s in saved.list_notices(current()["account_id"])]
    return out


def render_status(container) -> None:
    """작업 화면 위·처음 화면에 지금 사용자와 로그아웃."""
    row = current() or {}
    who = "게스트" if row.get("guest") else f"{row.get('login_id')} 님"
    container.caption(f"사용자: {who}")
    label = "로그인·회원가입" if row.get("guest") else "로그아웃"
    if container.button(label, key="account-logout", use_container_width=True):
        st.session_state.clear()  # 조회 결과·선택 내용까지 지운다
        st.rerun()
