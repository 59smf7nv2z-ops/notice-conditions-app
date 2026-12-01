"""소규모 노후건축물 안전점검 지원 대상 선별 — Streamlit 앱.

처음 화면(app/home.py): 지역 선택(도·시·구·동, 이름 검색) | 공고문 올리기 → '공고·조례 검색' 버튼 → '후보 건물 찾기'.
작업 화면: 사이드바(지역·공고·옵션) + 지역 일괄 대조 | 지도 | 안내문(단계 번호는 단계 표시줄에만). 공고 분석·조건 검수는 처음 화면에서.

실행(저장소 루트):  streamlit run app/main.py

화면 전환은 st.tabs 대신 선택 버튼을 쓴다. st.tabs는 숨은 탭까지 매번 모두 그려서
지도(브이월드 경계·folium)와 안내문 처리가 다른 화면을 볼 때도 돌아갔다. 지금은 고른 화면만 그린다.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from app import account, guest, home, map_view, motion, sidebar, state, tab_letters, tab_region  # noqa: E402
from core import regions  # noqa: E402
from core.store import accounts, db, usage  # noqa: E402

SECTIONS = {"region": "지역 일괄 대조", "map": "지도"}  # ② 안의 두 화면. ③ 안내문은 위 단계 표시줄에서 간다
SCREENS = (*SECTIONS, "letters")

st.set_page_config(page_title="노후건축물 안전점검 대상 선별", layout="wide")
state.load_secrets_into_env()
state.init()
state.keep_widgets()

motion.inject()  # 단계 전환·사이드바·드롭다운 움직임, 실행 중 표시(app/motion.py)



@st.cache_resource(show_spinner=False)
def _boot(db_file: str) -> bool:
    """DB 파일마다 한 번: 표 만들기, 예전 APP_ID 로그인을 계정으로 옮기기."""
    db.migrate()
    accounts.bootstrap_from_env()
    regions.warm()  # 지역 목록·검색 색인을 미리 읽어 첫 선택이 느리지 않게
    return True


_boot(str(db.db_path()))

# 로그인(또는 게스트로 시작) 전에는 로그인 창만 보여 주고 아래의 어떤 기능도 실행하지 않는다
if account.current() is None:
    _, mid, _ = st.columns([1, 2, 1])  # 입력 칸이 화면 끝까지 늘어나지 않게(휴대폰에서는 한 줄로 쌓인다)
    with mid:
        st.title("노후건축물 안전점검 대상 선별")
        with st.container(border=True):
            account.render_gate()
    st.stop()

# 이번 실행에서 외부 호출(대장·검색·LLM)을 누구 몫으로 셀지
usage.set_subject(f"account:{account.current()['account_id']}" if account.is_member() else guest.subject())


def work() -> None:
    ctx = sidebar.render()
    if ctx is None:
        st.info("왼쪽에서 지역(구·군)을 고르세요. 처음 화면에서 고를 수도 있습니다.")
        if st.button("← 처음 화면으로"):
            st.session_state["stage"] = "home"
            st.rerun()
        return
    motion.region_heading(ctx.region_label, ctx.dong_label)
    ss = st.session_state
    ss["visited_work"] = True  # 처음 화면으로 돌아가도 ②·③ 단계로 바로 돌아올 수 있게
    if ss.get("screen") not in SCREENS:
        ss["screen"] = "region"
    motion.step_bar(ss["screen"], nav={
        1: lambda: ss.update(stage="home"),
        2: lambda: ss.update(screen=ss.get("sub", "region")),
        3: lambda: ss.update(screen="letters"),
    })
    section = ss["screen"]
    if section != "letters":
        st.segmented_control(  # 고르면 다시 그리기 전에 screen을 바꾼다(위 단계 표시줄도 같은 값으로 그려지게)
            "화면", list(SECTIONS), format_func=SECTIONS.get, key="section-pick", default=section,
            label_visibility="collapsed", on_change=lambda: ss.update(screen=ss.get("section-pick") or ss["screen"]),
        )
        ss["sub"] = section
    with motion.view(section, scope="section"):  # 화면 사이를 옮기면 진행 방향으로 들어온다
        if section == "region":
            tab_region.render(ctx)
        elif section == "letters":
            tab_letters.render(ctx, tab_region.current_view(ctx)[0])
        else:
            map_view.render(ctx, tab_region.current_view(ctx)[0])


# 처음 화면(지역 선택 | 공고문 올리기) → '후보 건물 찾기'로 작업 화면
stage = st.session_state.setdefault("stage", "home")
with motion.view(stage):  # 처음 화면 → 작업 화면은 오른쪽에서, 되돌아가면 왼쪽에서
    if stage == "home":
        home.render()
    else:
        work()

st.divider()
st.caption(
    "조회한 건축물대장과 공고 검색 결과는 앱이 실행되는 컴퓨터(서버)에 저장해, 같은 동·지역을 다시 조회할 때 API를 부르지 않고 씁니다"
    "('대장 다시 조회'·'다시 검색'으로 새로 받기). 화면의 판정 결과는 새로고침하면 사라지며 다시 로그인해야 합니다."
)
if not account.is_member() and not os.environ.get("APP_SECRET"):
    st.caption("APP_SECRET이 설정되지 않아 서버를 다시 켜면 게스트 사용량 식별이 처음부터 다시 시작됩니다.")
