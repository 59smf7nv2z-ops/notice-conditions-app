"""일반인용 경로 2 '내 지역 지원 사업 찾기': 카드 「지역」 → 「공고 고르기」(검색·글 고르기·조건 추출) → 「공고 조건」 → 「내 건물」 → 「예비 확인 결과」.
끝난 카드(지역·공고 고르기)는 요약 한 줄로 접고 [바꾸기]로 다시 연다.

검색·추출은 실무용과 같은 core.notice_hunter(동명 지자체 교차 검증·광역 확장·전년도 참고용·지자체 공용 캐시)를 부른다.
실무용 상태(draft·region 등)는 건드리지 않는다. 세션 키: general.hunts({시군구: HuntResult}), general.notice({sgg, notice, sources}),
general.support_check(결과), general.autosearch(경로 1에서 넘어온 지역: 열자마자 검색). 정적 지자체 연락처는 아직 비워 둔다(사용자 결정 2026-12-03).
"""

from __future__ import annotations

from datetime import date

import streamlit as st

from app import llm_notice, motion, ui
from app.general import my_building, result
from app.shared import conditions_panel
from app.tab_hunt import MAX_PICK, SHOW_FIRST, cand_row, diagnostics
from core import notice_hunter as nh
from core import ordinances, regions
from core.llm import factory
from core.llm.base import LLMError
from core.store import usage

HUNTS, NOTICE, CHECK, AUTO = "general.hunts", "general.notice", "general.support_check", "general.autosearch"
REGION_EDIT, PICK_EDIT = "g2-region-edit", "g2-pick-edit"  # 접힌 「지역」·「공고 고르기」 카드를 다시 연 상태
STEPS = ("지역", "공고 고르기", "조건 확인", "내 건물")


def _prefill(force: bool = False) -> None:
    """앞 경로에서 넘어온 지역(shared.region)을 시·도/시·군·구 칸에 미리 넣는다. force: 사용자가 고른 값보다 앞선다."""
    ss = st.session_state
    pre = (ss.get("shared.region") or {}).get("sigungu_cd")
    if pre and ss.get("g-sgg") != pre and (force or ss.get("g-region-from") != pre):  # 넘어온 지역은 한 번만 채운다(그 뒤엔 사용자가 고른 값)
        loc = regions.locate(pre)
        if loc:
            ss["g-sido"], ss["g-sgg"], ss["g-region-from"] = loc[0], pre, pre


def _region() -> str | None:
    """시·도 → 시·군·구 기본 선택 상자(E2E가 이름을 쳐서 고른다)."""
    ss = st.session_state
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
    """결과 없음(「공고 고르기」 카드 안): 다시 찾기 / 다른 지역 / 조례 기준으로 확인."""
    st.warning(f"{label}의 지원 사업 공고를 찾지 못했습니다. {message}")
    row = st.container(horizontal=True)
    if row.button("다시 찾기", key="g-none-retry"):
        _search(sgg, label, refresh=True)
        st.rerun()
    if row.button("다른 지역", key="g-none-region"):
        for k in ("g-sido", "g-sgg"):
            st.session_state.pop(k, None)
        st.rerun()
    if row.button("조례 기준으로 확인", key="g-none-ordinance", type="primary"):
        st.session_state["general.step"] = "my_building"  # 경로 1(주소로 조례 기준 해당 여부)
        st.rerun()
    st.caption("지자체 대표 연락처 안내는 준비 중이니 시·군·구청 건축 부서에 직접 문의해 주세요.")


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
    if llm_notice.button(f"고른 글 {len(picked)}건으로 조건 확인", key="g-extract", mock=stt.is_mock, ratio=(2, 3), type="primary"):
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
        st.session_state.pop(PICK_EDIT, None)
        st.rerun()


def _later(after: int) -> None:
    """아직 닿지 않은 카드는 제목만(남은 단계를 보인다)."""
    for i, title in enumerate(("지역", "공고 고르기", "공고 조건", "내 건물"), 1):
        if i > after:
            ui.card(f"g2s{i}", title, state="off")


def render() -> None:
    ss = st.session_state
    st.subheader("내 지역 지원 사업 찾기")
    bar = st.container()  # 단계 막대는 지금 카드가 정해진 뒤에 채운다
    cur = _cards(ss)
    with bar:
        motion.step_bar(cur, nav={1: lambda: ss.update({REGION_EDIT: True})} if cur > 1 else None,
                        steps=STEPS, of={i: i for i in range(1, 5)}, scope="g2")


def _cards(ss) -> int:
    """카드를 그리고 지금 단계(1~4)를 돌려준다."""
    auto = ss.pop(AUTO, None)  # 경로 1 '이 지역 지원 사업 찾기': 그 지역 검색 결과로 바로 간다
    _prefill(force=auto is not None)
    sgg = ss.get("g-sgg")
    if auto and sgg == auto and sgg not in ss.get(HUNTS, {}):
        _search(sgg, regions.name_of(sgg) or sgg)
    hunts = ss.get(HUNTS, {})

    if sgg and sgg in hunts and not ss.get(REGION_EDIT):
        ui.card("g2region", "지역", state="done", summary=regions.name_of(sgg) or sgg,
                on_edit=lambda: ss.update({REGION_EDIT: True}))
    else:
        with ui.card("g2region", "지역"):
            sgg = _region()
            if sgg:
                row = st.container(horizontal=True, vertical_alignment="center")
                go = row.button("지원 사업 찾기", key="g-search", type="primary", icon=":material/search:")
                llm_notice.note(row, factory.status("extract").is_mock)  # 찾으면 올해 글을 바로 AI로 읽는다
                if go:
                    if sgg not in hunts:
                        _search(sgg, regions.name_of(sgg) or sgg)
                    ss.pop(REGION_EDIT, None)
                    ss.pop(PICK_EDIT, None)
                    st.rerun()
        _later(1)
        return 1

    label = regions.name_of(sgg) or sgg
    res = hunts[sgg]
    chosen = ss.get(NOTICE) if (ss.get(NOTICE) or {}).get("sgg") == sgg else None
    reviewed = res.stage == "reviewed" and bool(res.notices)
    if chosen is not None and not reviewed and not ss.get(PICK_EDIT):
        ui.card("g2pick", "공고 고르기", state="done", summary=f"고른 글 {max(len(chosen['sources']), 1)}건에서 조건을 뽑았습니다",
                on_edit=lambda: ss.update({PICK_EDIT: True}))
    else:
        with ui.card("g2pick", "공고 고르기"):
            diagnostics(res)
            if reviewed:  # 검수된 공고가 이미 있다: 고르기만 하면 된다
                ids = [n.notice_id for n in res.notices]
                was = (chosen or {}).get("pick", "").removeprefix(f"{sgg}:")
                n = st.radio("공고", res.notices, key=f"g-reviewed-{sgg}", index=ids.index(was) if was in ids else 0,
                             format_func=lambda x: x.program_name or x.notice_id)
                if (chosen or {}).get("pick") != f"{sgg}:{n.notice_id}":
                    _set_notice(sgg, n, [], pick=f"{sgg}:{n.notice_id}")
                    chosen = ss[NOTICE]
            elif res.stage != "search" or not res.candidates:
                _no_result(sgg, label, res.message)
            else:
                st.caption(f"{res.message} 검색 출처는 {', '.join(nh.SOURCES)}입니다.")
                if res.followup_message:
                    st.info(res.followup_message)
                _pick_and_extract(sgg, res)
                if st.button("다시 찾기", key="g-refresh", type="tertiary", icon=":material/refresh:"):
                    _search(sgg, label, refresh=True)
                    st.rerun()
                if chosen is None:
                    st.caption("글을 골라 '조건 확인'을 누르면 공고에서 신청 조건을 뽑습니다.")
    if chosen is None:
        _later(2)
        return 2

    with ui.card("g2cond", "공고 조건"):
        edited = conditions_panel.render(chosen["notice"], chosen["sources"], allow_direct_edit=True, key="g-cond")
    if edited is not chosen["notice"]:
        _set_notice(sgg, edited, chosen["sources"], chosen.get("pick"))
        st.rerun()
    with ui.card("g2addr", "내 건물"):
        check = my_building.address_box(CHECK, chosen["notice"])
    if check is None:
        return 3
    result.render(check, chosen["notice"], chosen["sources"], key="g-s")
    return 4
