"""일반인용 경로 2 '내 지역 지원 사업 보기': 시·도/시·군·구 → 공고 검색 → 글 고르기·조건 추출 → 주소 → 예비 확인 결과.

검색·추출은 실무용과 같은 core.notice_hunter(동명 지자체 교차 검증·광역 확장·전년도 참고용·지자체 공용 캐시)를 부른다.
실무용 상태(draft·region 등)는 건드리지 않는다. 세션 키: general.hunts({시군구: HuntResult}), general.notice({sgg, notice, sources}),
general.support_check(결과), general.autosearch(경로 1에서 넘어온 지역: 열자마자 검색). 정적 지자체 연락처는 아직 비워 둔다(사용자 결정 2026-12-03).
"""

from __future__ import annotations

from datetime import date

import streamlit as st

from app import llm_notice
from app.general import my_building, result
from app.shared import conditions_panel
from app.tab_hunt import MAX_PICK, SHOW_FIRST, cand_row, diagnostics
from core import notice_hunter as nh
from core import ordinances, regions
from core.llm import factory
from core.llm.base import LLMError
from core.store import usage

HUNTS, NOTICE, CHECK, AUTO = "general.hunts", "general.notice", "general.support_check", "general.autosearch"


def _region(force: bool = False) -> str | None:
    """시·도 → 시·군·구 기본 선택 상자. 앞 경로에서 넘어온 지역(shared.region)을 미리 고른다. force: 사용자가 고른 값보다 앞선다."""
    ss = st.session_state
    pre = (ss.get("shared.region") or {}).get("sigungu_cd")
    if pre and ss.get("g-sgg") != pre and (force or ss.get("g-region-from") != pre):  # 넘어온 지역은 한 번만 채운다(그 뒤엔 사용자가 고른 값)
        loc = regions.locate(pre)
        if loc:
            ss["g-sido"], ss["g-sgg"], ss["g-region-from"] = loc[0], pre, pre
    sidos = regions.list_sido()
    a, b = st.columns(2)
    sido = a.selectbox("시·도", sidos, index=None, key="g-sido", placeholder="시·도")
    if not sido:
        return None
    names = dict(regions.list_sigungu(sido))
    if ss.get("g-sgg") not in names:
        ss["g-sgg"] = next(iter(names)) if len(names) == 1 else None
    return b.selectbox("시·군·구", list(names), index=None, key="g-sgg", format_func=names.get, placeholder="시·군·구")


def _set_notice(sgg: str, n, sources: list[tuple[str, str]], pick: str | None = None) -> None:
    """pick: 검수된 공고 목록에서 고른 공고 ID(고친 뒤에도 같은 공고로 남게)."""
    st.session_state[NOTICE] = {"sgg": sgg, "notice": n, "sources": sources, "pick": pick}
    st.session_state.pop(CHECK, None)


def _from_auto(sgg: str, a: nh.AutoExtract | None) -> None:
    if a and a.merged is not None:
        _set_notice(sgg, a.merged.notice, [(s.title, s.url) for s in a.merged.sources])


def _search(sgg: str, label: str, refresh: bool = False) -> None:
    today, ss = date.today(), st.session_state
    try:
        usage.guard("search_api")
    except usage.LimitExceeded as e:
        ss.setdefault(HUNTS, {})[sgg] = nh.HuntResult("none", message=str(e))
        return
    mock = factory.status("extract").is_mock
    provider = None if mock else factory.get_provider("extract")  # 찾으면 올해 글을 바로 추출(샘플 모드는 검색만)
    with st.spinner(f"{label} 지원 사업 공고 찾는 중"):
        try:
            res = nh.hunt(sgg, label, today, ordinances.get_ordinance(sgg) is not None, auto_provider=provider,
                          cache=nh.ExtractCache(sgg, today.year) if provider else {}, refresh=refresh)
        except nh.HunterError as e:
            res = nh.HuntResult("none", message=str(e))
    ss.setdefault(HUNTS, {})[sgg] = res
    if ss.get(NOTICE, {}).get("sgg") == sgg:
        ss.pop(NOTICE)
    _from_auto(sgg, res.auto)


def _no_result(sgg: str, label: str, message: str) -> None:
    """결과 없음: 다시 검색 / 다른 지역 / 조례 기준 확인하기."""
    st.warning(f"{label}의 지원 사업 공고를 찾지 못했습니다. {message}")
    a, b, c = st.columns(3)
    if a.button("다시 검색", key="g-none-retry", use_container_width=True):
        _search(sgg, label, refresh=True)
        st.rerun()
    if b.button("다른 지역 선택", key="g-none-region", use_container_width=True):
        for k in ("g-sido", "g-sgg"):
            st.session_state.pop(k, None)
        st.rerun()
    if c.button("조례 기준 확인하기", key="g-none-ordinance", use_container_width=True):
        st.session_state["general.step"] = "my_building"  # 경로 1(주소로 조례 기준 해당 여부)
        st.rerun()
    st.caption("지자체 대표 연락처 안내는 준비 중입니다. 시·군·구청 건축 부서에 직접 문의해 주세요.")


def _pick_and_extract(sgg: str, res: nh.HuntResult) -> None:
    """검색 결과 글 고르기(원문 링크·출처·전년도 표시) → 조건 뽑기(LLM, 지자체 공용 캐시)."""
    today = date.today()
    used = {r.candidate.url for r in res.auto.used} if res.auto else set()
    rec = nh.recommended_notice(res.candidates)
    checked = used or ({rec.url} if rec else set())
    sig = hash(frozenset(checked)) & 0xFFFFFFFF
    picked = [c for i, c in enumerate(res.candidates[:SHOW_FIRST]) if cand_row(c, c.url in checked, f"g-cand-{sgg}-{sig:x}-{i}", today, c is rec)]
    if len(res.candidates) > SHOW_FIRST:
        with st.expander(f"나머지 {len(res.candidates) - SHOW_FIRST}건"):
            picked += [c for i, c in enumerate(res.candidates[SHOW_FIRST:], SHOW_FIRST)
                       if cand_row(c, c.url in checked, f"g-cand-{sgg}-{sig:x}-{i}", today, c is rec)]
    if not picked:
        return
    picked = picked[:MAX_PICK]
    stt = factory.status("extract")
    if llm_notice.button(f"고른 글 {len(picked)}건에서 조건 확인하기", key="g-extract", mock=stt.is_mock, ratio=(2, 3), type="primary"):
        try:
            usage.guard("llm_call")
            with st.spinner("공고 본문을 읽는 중"):
                a = nh.extract_sources(picked, factory.get_provider("extract"), sgg, max_sources=len(picked), max_tries=len(picked),
                                       cache={} if stt.is_mock else nh.ExtractCache(sgg, today.year))
        except (usage.LimitExceeded, LLMError) as e:
            st.error(str(e))
            return
        res.auto = a
        if a.merged is None:
            st.warning("고른 글에서 신청 조건을 찾지 못했습니다. 다른 글을 고르거나 원문을 직접 확인하세요.")
            return
        _from_auto(sgg, a)
        st.rerun()


def render() -> None:
    ss = st.session_state
    st.subheader("내 지역 지원 사업 보기")
    auto = ss.pop(AUTO, None)  # 경로 1 '이 지역 지원 사업 바로 보기': 그 지역 검색 결과(G2-2)로 바로 간다
    sgg = _region(force=auto is not None)
    if not sgg:
        return
    label = regions.name_of(sgg) or sgg
    res = ss.get(HUNTS, {}).get(sgg)
    if res is None and auto == sgg:
        _search(sgg, label)
        res = ss[HUNTS][sgg]
    a, b = st.columns([1, 2], vertical_alignment="center")
    if a.button("다시 검색" if res else "지원 사업 찾기", key="g-search", type="secondary" if res else "primary",
                icon=":material/search:", use_container_width=True):
        _search(sgg, label, refresh=res is not None)
        st.rerun()
    llm_notice.note(b, factory.status("extract").is_mock)  # 찾으면 올해 글을 바로 AI로 읽는다
    st.caption("검색 출처: " + " · ".join(nh.SOURCES))
    if res is None:
        return
    diagnostics(res)
    if res.stage == "reviewed" and res.notices:  # 검수된 공고가 이미 있다
        n = st.radio("공고", res.notices, key=f"g-reviewed-{sgg}", format_func=lambda x: x.program_name or x.notice_id)
        if (ss.get(NOTICE) or {}).get("pick") != f"{sgg}:{n.notice_id}":
            _set_notice(sgg, n, [], pick=f"{sgg}:{n.notice_id}")
    elif res.stage != "search" or not res.candidates:
        _no_result(sgg, label, res.message)
        return
    else:
        st.caption(res.message)
        if res.followup_message:
            st.info(res.followup_message)
        with st.expander(f"검색 결과 {len(res.candidates)}건 · 글을 골라 조건 확인", expanded=(ss.get(NOTICE) or {}).get("sgg") != sgg):
            _pick_and_extract(sgg, res)
    chosen = ss.get(NOTICE)
    if not chosen or chosen["sgg"] != sgg:
        st.info("검색 결과에서 공고 글을 골라 '조건 확인하기'를 누르세요.")
        return
    st.markdown("#### 공고 조건")
    edited = conditions_panel.render(chosen["notice"], chosen["sources"], allow_direct_edit=True, key="g-cond")
    if edited is not chosen["notice"]:
        _set_notice(sgg, edited, chosen["sources"], chosen.get("pick"))
        st.rerun()
    st.markdown("#### 내 건물 주소")
    check = my_building.address_box(CHECK, chosen["notice"])
    if check is not None:
        result.render(check, chosen["notice"], chosen["sources"], key="g-s")
