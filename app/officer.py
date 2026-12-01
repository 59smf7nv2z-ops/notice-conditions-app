"""지자체 담당자 로그인. 로그인해야 앱을 쓸 수 있다. 세션 키는 st.session_state['officer_session'].

ID·비밀번호는 코드에 두지 않고 APP_ID, APP_PASSWORD(.env 또는 Streamlit Secrets)에서 읽는다.
"""

from __future__ import annotations

import hmac
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from app import region_picker
from core import regions

SESSION_KEY = "officer_session"
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def credentials() -> tuple[str, str] | None:
    """설정한 (ID, 비밀번호). 하나라도 비어 있으면 None → 아무도 로그인할 수 없다."""
    load_dotenv(ENV_FILE)
    oid = (os.environ.get("APP_ID") or "").strip()
    pw = (os.environ.get("APP_PASSWORD") or "").strip()
    return (oid, pw) if oid and pw else None


def check(officer_id: str, password: str) -> bool:
    saved = credentials()
    if saved is None:
        return False
    typed_id = (officer_id or "").strip().encode()
    typed_pw = (password or "").strip().encode()
    saved_id, saved_pw = saved[0].encode(), saved[1].encode()
    # 길이가 다르면 compare_digest가 바로 False. 새로고침 뒤 비밀번호 칸이 비면 여기로 온다.
    same_id = hmac.compare_digest(typed_id, saved_id)
    same_pw = hmac.compare_digest(typed_pw, saved_pw)
    return same_id and same_pw


def get() -> dict | None:
    row = st.session_state.get(SESSION_KEY)
    return row if isinstance(row, dict) and row.get("lawd_cd") else None


def parse(officer_id: str, jurisdiction_name: str, lawd_cd: str) -> dict | str:
    oid = (officer_id or "").strip()
    name = (jurisdiction_name or "").strip()
    code = "".join(c for c in (lawd_cd or "") if c.isdigit())
    if not oid:
        return "담당자 ID를 입력해 주세요."
    if len(code) != 5:
        return "법정동코드(LAWD_CD)는 숫자 5자리여야 합니다. 예: 11110"
    loc = regions.locate(code)
    if not name:
        if loc:
            name = " ".join(x for x in loc if x)
        else:
            return "관할 지자체명을 입력해 주세요."
    return {"officer_id": oid[:80], "jurisdiction_name": name[:80], "lawd_cd": code}


def _login(session: dict, apply_region: bool) -> None:
    st.session_state[SESSION_KEY] = session
    if apply_region:
        region_picker.select(session["lawd_cd"])


def _full_name(sido: str, display: str) -> str:
    if not display or display == sido:
        return sido
    return f"{sido} {display}"


def _default_index(options: list[str], wanted: str, fallback: str | None = None) -> int:
    if wanted in options:
        return options.index(wanted)
    if fallback and fallback in options:
        return options.index(fallback)
    return 0


def render(container, *, key_prefix: str, apply_region: bool = True) -> dict | None:
    """로그인. 시·도·구·군 선택으로 LAWD_CD를 자동 지정하고 officer_session에 저장한다."""
    box = container
    session = get()
    box.markdown("**지자체 담당자 로그인 / 관할 구청 선택**")
    if session:
        box.caption(f"{session['jurisdiction_name']} · LAWD_CD {session['lawd_cd']} · {session['officer_id']}")
        if box.button("로그아웃 (관할 변경)", key=f"{key_prefix}-logout", use_container_width=True):
            st.session_state.clear()  # 조회 결과·선택 내용까지 지운다
            st.rerun()
        return session

    if credentials() is None:
        box.error("로그인 설정이 없습니다. 관리자가 APP_ID와 APP_PASSWORD를 설정한 뒤 앱을 다시 켜야 합니다.")
        return None
    # 폼으로 묶지 않으면 시·군·구를 고를 때 화면이 다시 그려지면서 비밀번호가 비고,
    # 맞는 비밀번호를 쳤어도 빈 값과 비교해 '맞지 않습니다'가 난다.
    with box.form(f"{key_prefix}-form", border=False):
        officer_id = st.text_input("담당자 ID", key=f"{key_prefix}-id", placeholder="담당자 ID", autocomplete="username")
        password = st.text_input("비밀번호", type="password", key=f"{key_prefix}-pw", autocomplete="current-password")
        st.markdown("**관할 지자체명**")
        sidos = regions.list_sido()
        if not sidos:
            st.error("법정동코드 목록을 읽지 못했습니다.")
            return None
        sido = st.selectbox(
            "시·도",
            sidos,
            index=_default_index(sidos, "서울특별시"),
            key=f"{key_prefix}-sido",
        )
        items = regions.list_sigungu(sido)
        if not items:
            st.warning("이 시·도에 선택할 시·군·구가 없습니다.")
            return None
        displays = [d for _, d in items]
        display = st.selectbox(
            "시·군·구",
            displays,
            index=_default_index(displays, "종로구", displays[0]),
            key=f"{key_prefix}-sgg-{sido}",
        )
        lawd_cd = next(c for c, d in items if d == display)
        jurisdiction_name = _full_name(sido, display)
        st.info(f"💡 자동 적용된 관할 코드: {lawd_cd}")
        submitted = st.form_submit_button("로그인", type="primary", key=f"{key_prefix}-login")

    if submitted:
        typed_pw = password or st.session_state.get(f"{key_prefix}-pw") or ""
        if not check(officer_id, typed_pw):
            box.error("ID 또는 비밀번호가 맞지 않습니다. 비밀번호를 다시 입력한 뒤 로그인을 누르세요.")
            return None
        parsed = parse(officer_id, jurisdiction_name, lawd_cd)
        if isinstance(parsed, str):
            box.error(parsed)
        else:
            _login(parsed, apply_region)
            st.rerun()
    return None
