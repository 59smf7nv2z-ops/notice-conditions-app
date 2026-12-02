"""지자체 담당자 로그인·회원가입. 로그인해야 앱을 쓸 수 있다. 세션 키는 st.session_state['officer_session'].

누구나 회원가입하면 바로 로그인할 수 있다. 관할은 가입할 때 정한다(core/accounts.py).
코드에는 어떤 ID·비밀번호도 두지 않는다.
"""

from __future__ import annotations

import time
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from app import region_picker
from core import accounts, regions

SESSION_KEY = "officer_session"
CHECKED_KEY = "officer_checked"  # 외부 데이터베이스에서 계정이 있는지 마지막으로 확인한 시각
RECHECK_SECONDS = 30  # 화면을 그릴 때마다 외부에 묻지 않는다
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _revoked(officer_id: str) -> bool:
    remote = accounts.is_remote()
    if remote and time.monotonic() - st.session_state.get(CHECKED_KEY, float("-inf")) < RECHECK_SECONDS:
        return False
    try:
        approved = accounts.is_approved(officer_id)
    except accounts.StoreError:
        approved = True  # 데이터베이스가 잠시 끊겼다고 작업 중인 담당자를 내보내지 않는다
    st.session_state[CHECKED_KEY] = time.monotonic()
    return not approved


def get() -> dict | None:
    load_dotenv(ENV_FILE)  # 내 PC에서 .env의 DATABASE_URL을 쓰려고
    row = st.session_state.get(SESSION_KEY)
    if row and _revoked(row["officer_id"]):
        st.session_state.clear()  # 삭제된 계정은 내보낸다
        return None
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


def _pick_jurisdiction(box, key_prefix: str) -> str | None:
    """시·도 → 시·군·구 선택. 반환: LAWD_CD."""
    sidos = regions.list_sido()
    if not sidos:
        box.error("법정동코드 목록을 읽지 못했습니다.")
        return None
    a, b = box.columns(2)
    sido = a.selectbox("시·도", sidos, index=_default_index(sidos, "서울특별시"), key=f"{key_prefix}-sido")
    items = regions.list_sigungu(sido)
    if not items:
        box.warning("이 시·도에 선택할 시·군·구가 없습니다.")
        return None
    displays = [d for _, d in items]
    display = b.selectbox(
        "시·군·구", displays, index=_default_index(displays, "종로구", displays[0]), key=f"{key_prefix}-sgg-{sido}"
    )
    return next(c for c, d in items if d == display)


def _enter(box, officer_id: str, lawd_cd: str, apply_region: bool) -> None:
    parsed = parse(officer_id, "", lawd_cd)
    if isinstance(parsed, str):
        box.error(parsed)
        return
    for k in ("login-pw", "signup-pw", "signup-pw2"):  # 입력한 비밀 값은 세션에 남기지 않는다
        st.session_state.pop(k, None)
    _login(parsed, apply_region)
    st.rerun()


def _login_form(box, apply_region: bool) -> None:
    with box.form("login-form", border=False):
        officer_id = st.text_input("담당자 ID", key="login-id")
        password = st.text_input("비밀번호", type="password", key="login-pw")
        sent = st.form_submit_button("로그인", key="login-login", type="primary")
    if not sent:
        return
    try:
        account = accounts.authenticate(officer_id, password)
    except accounts.StoreError as e:
        box.error(str(e))
        return
    if account and account["approved"]:
        _enter(box, account["officer_id"], account["lawd_cd"], apply_region)
    else:
        box.error("ID 또는 비밀번호가 맞지 않습니다.")


def _signup_form(box) -> None:
    lawd_cd = _pick_jurisdiction(box, "signup")  # 시·도를 바꾸면 시·군·구가 바로 바뀌어야 해서 폼 밖에 둔다
    # 입력칸은 폼으로 묶어 한 번에 보낸다(따로 보내면 마지막 칸 값이 버튼보다 늦게 도착할 수 있다)
    with box.form("signup-form", border=False):
        officer_id = st.text_input("담당자 ID", key="signup-id", placeholder="영문·숫자 4~20자")
        password = st.text_input("비밀번호", type="password", key="signup-pw", placeholder=f"{accounts.MIN_PASSWORD}자 이상")
        again = st.text_input("비밀번호 확인", type="password", key="signup-pw2")
        sent = st.form_submit_button("가입", key="signup-submit", type="primary")
    if not sent or lawd_cd is None:
        return
    if password != again:
        box.error("비밀번호가 서로 다릅니다.")
    else:
        try:
            oid = accounts.create(officer_id, password, lawd_cd)
        except accounts.AccountError as e:
            box.error(str(e))
        else:
            box.success(f"{oid} 가입했습니다. 로그인 탭에서 로그인하세요.")


def render(container, *, key_prefix: str, apply_region: bool = True) -> dict | None:
    """로그인했으면 관할 한 줄과 로그아웃, 아니면 로그인·회원가입 화면."""
    box = container
    session = get()
    if session:
        box.markdown(f"환영합니다, **{session['officer_id']}**님 (관할: {session['jurisdiction_name']})")
        if box.button("로그아웃", key=f"{key_prefix}-logout"):
            st.session_state.clear()  # 조회 결과·선택 내용까지 지운다
            st.rerun()
        return session

    login, signup = box.tabs(["로그인", "회원가입"])
    _login_form(login, apply_region)
    _signup_form(signup)
    return None
