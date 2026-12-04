"""공고 검색 결과 한 줄(cand_row)과 검색 출처 연결 상태(diagnostics). 일반인용 '내 지역 지원 사업 찾기'의 「공고 고르기」 카드가 쓴다.

실무용 처음 화면의 웹 공고 검색은 뺐다(2026-12-03, 실무용은 조례 기준 검색 / 공고문 업로드만).
"""

from __future__ import annotations

import re
from datetime import date

import streamlit as st

from core import notice_hunter as nh
from core import source_check

KIND = {"news": ":gray-badge[뉴스]", "web": ":blue-badge[웹문서]", "bojo": ":violet-badge[보조사업]"}
SHOW_FIRST = 8  # 목록 앞에서 바로 보이는 글 수(나머지는 접어 둔다)
MAX_PICK = 6  # 한 번에 추출할 수 있는 글 수(글마다 LLM 1회)


def _md(text: str) -> str:
    """검색 결과 글자를 마크다운에 그대로 보이게(링크·강조·수식 기호가 해석되지 않도록)."""
    return re.sub(r"([\\`*_\[\]<>#|~$])", r"\\\1", text)


RECOMMENDED = ":green-badge[추천 · 공식 사이트 신청 안내]"
PREV_YEAR = ":orange-badge[전년도 참고용]"
SIDO_SCOPE = ":gray-badge[시·도 단위]"


def cand_row(c: nh.Candidate, value: bool, key: str, today: date, recommended: bool = False) -> bool:
    """검색 결과 한 건: 체크 · 제목(원문 링크) · 구분·출처·날짜 · 요약. 체크했으면 True. recommended면 '추천' 표시."""
    with st.container(key=f"cand-{key}"):  # 카드 안 목록: 테두리 상자 대신 구분선(ui.css)
        left, right = st.columns([1, 24])
        on = left.checkbox(f"고르기: {c.title}", value=value, key=key, label_visibility="collapsed")
        when = c.date or (f"{c.year}년" if c.year else "날짜 모름")
        url = c.url.replace("(", "%28").replace(")", "%29")  # 괄호가 마크다운 링크를 끊지 않게
        badges = (f" {RECOMMENDED}" if recommended else "") + (f" {PREV_YEAR}" if nh.prev_year(c, today) else "") \
            + (f" {SIDO_SCOPE}" if c.scope == "sido" else "")
        right.markdown(f"**[{_md(c.title)}]({url})**  \n{KIND[c.kind]}{badges} {_md(c.source)} · {when}")
        if c.snippet:
            right.caption(_md(c.snippet))
    return on


BLOCK_HINT = ("네이버는 정상인데 보조금통합포털만 연결되지 않습니다. 국내 사이트가 해외 접속을 막는 것으로 보입니다"
              "(서버가 해외에 있을 때 흔함). 국내 서버에서 실행하면 해결됩니다.")


def diagnostics(res: nh.HuntResult) -> None:
    """검색 출처별 연결 결과(이번 검색에서 마지막 요청). 문제가 있으면 펼쳐 둔다."""
    if not res.diagnostics:
        return
    bad = [d for d in res.diagnostics if not d.ok]
    with st.expander("검색 출처 연결 상태" + (" · 문제 있음" if bad else ""), expanded=bool(bad)):
        for d in res.diagnostics:
            st.markdown(f"{'✓' if d.ok else '✗'} {source_check.SOURCE_NAME.get(d.source, d.source)}: {d.detail}")
        if source_check.overseas_block_likely(res.diagnostics):
            st.warning(BLOCK_HINT)
