"""공고 찾기: '검색'을 누르면 네이버·보조금통합포털 검색 → 올해 공고로 보이는 글 여러 건을 분류·추출해 한 조건으로 합친다.

- search: '검색' 버튼을 눌렀을 때만 찾는다. 지역을 고르기만 해서는 호출하지 않는다. 네이버 웹문서 2회 → 그 지역 공식 사이트의
  신청 공고를 찾지 못했을 때만 뉴스 1회와 보조금통합포털을 더 찾는다. 올해 글은 글마다 LLM 1회(최대 3건). 읽은 공고가 모두 마감이면
  '추가 모집'을 웹문서로 한 번 더 찾는다. 합친 조건은 초안(미검수)으로 열고, 작업 화면 '공고'에서 고른 상태로,
  공고 지역(읍·면·동 전체)을 지역 선택에 적용한다.
- panel: 후보 목록(인터넷 주소). 여러 글에 체크해 '추출·합성'을 다시 할 수 있다. 같은 글은 LLM을 다시 부르지 않는다.
- 검수된 공고(접수 마감 전)가 있으면 검색하지 않는다. 첨부파일(HWP·PDF)은 링크만 보여 준다.
"""

from __future__ import annotations

import re
from datetime import date

import streamlit as st

from app import account, llm_notice, sidebar
from core.store import usage
from core import notice_hunter as nh
from core import source_check
from core.llm import factory
from core.llm.base import LLMError, usage_summary
from core.notice_merge import SOURCE_LABEL

KIND = {"news": ":gray-badge[뉴스]", "web": ":blue-badge[웹문서]", "bojo": ":violet-badge[보조사업]"}
SHOW_FIRST = 8  # 목록 앞에서 바로 보이는 글 수(나머지는 접어 둔다)
MAX_PICK = 6  # 한 번에 추출할 수 있는 글 수(글마다 LLM 1회)


def _hunts() -> dict:
    return st.session_state.setdefault("hunts", {})  # sigunguCd → HuntResult


def _cache(sgg: str, year: int) -> dict:
    """주소 → SourceResult(같은 글 LLM 재호출 방지). 실제 LLM 결과는 지자체 공용 DB 캐시, 샘플 결과는 이 세션에만."""
    if factory.status("extract").is_mock:
        return st.session_state.setdefault("extracted", {})
    return st.session_state.setdefault("extract_caches", {}).setdefault((sgg, year), nh.ExtractCache(sgg, year))


def _set_draft(sgg: str, a: nh.AutoExtract, provider_name: str) -> str:
    """합친 조건을 초안으로 열고 지역 선택·작업 화면 공고에 적용. 반환: 지역 안내문."""
    m = a.merged
    n = m.notice
    region = sidebar.apply_region(n.sigungu_codes or [sgg], n.local_gov or "", current=sgg)
    st.session_state["pending_notice"] = (list(n.sigungu_codes or [sgg]), n.notice_id)
    used = a.used
    st.session_state.pop("reviewed", None)  # 새 초안은 다시 검수해야 한다
    st.session_state["draft"] = {
        "region": region,
        "notice": n,
        "issues": m.issues,
        "classify": {
            "evidence": used[0].classify.evidence, "confidence": used[0].classify.confidence,
            "repair": any(r.classify.has_repair_section for r in used),
        },
        "provider": f"{provider_name}:{used[0].classify.usage.model} · 웹 글 {len(m.sources)}건",
        "usage": usage_summary(a.usages),
        "sources": [(i + 1, s.title, s.url, SOURCE_LABEL.get(s.notice.source_type, "글")) for i, s in enumerate(m.sources)],
    }
    return region


def search(sgg: str, label: str, eval_date: date, has_ordinance: bool, refresh: bool = False,
           skip_reviewed: bool = False) -> nh.HuntResult:
    """'검색' 버튼: 네이버·보조금통합포털 검색 → 올해 공고로 보이는 글 최대 3건을 추출해 합친다. 합치면 초안을 열고 다시 그린다."""
    hunts = _hunts()
    stt = factory.status("extract")
    try:
        usage.guard("search_api")
    except usage.LimitExceeded as e:
        res = hunts[sgg] = nh.HuntResult("none", message=str(e))
        return res
    provider = None if stt.is_mock else factory.get_provider("extract")  # 샘플 모드에선 검색만(샘플 조건이 실제처럼 보이지 않게)
    draft = st.session_state.get("draft") or {}
    if draft.get("origin") == "upload" and sgg in draft["notice"].sigungu_codes:
        provider = None  # 올린 공고문에서 뽑은 조건이 있으면 검색만 한다(덮어쓰지 않음)
    with st.spinner(f"{label} 공고 찾는 중" + ("" if provider is None else " · 찾으면 바로 조건 추출")):
        try:
            res = nh.hunt(sgg, label, eval_date, has_ordinance, auto_provider=provider, cache=_cache(sgg, eval_date.year), refresh=refresh,
                          known=account.own_notices(), skip_reviewed=skip_reviewed)
        except nh.HunterError as e:
            res = nh.HuntResult("none", message=str(e))
    hunts[sgg] = res
    a = res.auto
    if a and a.merged is not None:
        for code in a.merged.notice.sigungu_codes:  # 같은 공고 지역(수원시 4개 구 등)은 결과를 함께 쓴다
            hunts.setdefault(code, res)
        _set_draft(sgg, a, getattr(provider, "name", "mock"))
        st.rerun()
    return res


def result(sgg: str) -> nh.HuntResult | None:
    """이 시군구에서 '검색'을 누른 결과(없으면 None)."""
    return _hunts().get(sgg)


def summary(res: nh.HuntResult | None, eval_date: date, label: str) -> None:
    """화면 위 몇 줄: 찾은 공고·인터넷 주소·자동 추출 결과."""
    if res is None:
        return
    a = res.auto
    if res.stage == "reviewed":
        lines = [f"**{n.program_name or n.notice_id}** · {n.summary() or '판정 조건 없음(법정 기준)'}" for n in res.notices]
        st.success(f"공고: {label}의 {res.message} 작업 화면 '공고'에서 고르세요.  \n" + "  \n".join(lines))
        return
    if res.followup_message:
        st.info(res.followup_message)
    if a and a.merged is not None:
        links = " · ".join(f"[{s.title[:40]}]({s.url})" for s in a.merged.sources)
        st.success(f"공고 글 {len(a.merged.sources)}건에서 조건을 뽑아 합쳤습니다: {links}")
        return
    if a and a.region_mismatch:
        st.warning("찾은 글이 모두 다른 지역 공고라 적용하지 않았습니다. 아래 '공고 검색 결과'에서 다른 글을 고르세요.")
        return
    if a and a.error:
        st.error(f"공고에서 조건을 뽑지 못했습니다({a.error}). 아래 '공고 검색 결과'에서 다른 글을 고르거나, {GUIDE}")
        return
    if a and a.sources:
        st.info("올해 글을 열어 봤지만 조건을 뽑을 수 있는 공고가 아니었습니다(" + "; ".join(r.reason for r in a.sources[:3])
                + "). 아래 '공고 검색 결과'에서 다른 글을 고르거나, " + GUIDE)
        return
    st.info(f"공고 검색: {res.message}")


GUIDE = "실패한 글은 원문 사이트에서 직접 확인하거나, 공고 파일을 내려받아 '공고문 직접 올리기'로 올려 주세요."


def _go_upload() -> None:
    st.session_state["home_mode"] = "upload"  # 처음 화면의 '공고문 직접 올리기' 칸을 연다


def _status_lines(a: nh.AutoExtract, prefix: str | None = None) -> None:
    """글별 결과. 실패한 글이 있으면 안내와(prefix가 있으면) '공고 파일 올리기로 가기' 버튼."""
    tags = {s.url: i + 1 for i, s in enumerate(a.merged.sources)} if a.merged else {}
    for r in a.sources:
        if r.status == "used" and r.candidate.url in tags:
            st.markdown(f"✓ [출처 {tags[r.candidate.url]}] [{r.candidate.title}]({r.candidate.url})")
        elif r.status == "used":
            why = a.merged.reasons.get(r.candidate.url, "합치지 않았습니다") if a.merged else "합치지 않았습니다"
            st.markdown(f"– [{r.candidate.title}]({r.candidate.url}) · {why}")
        else:
            st.markdown(f"✗ [{r.candidate.title}]({r.candidate.url}) · {r.reason}")
    if any(r.status != "used" for r in a.sources):
        st.caption(GUIDE + " 제목을 누르면 원문이 새 탭에서 열립니다.")
        if prefix:
            st.button("공고 파일 올리기로 가기", key=f"{prefix}-go-upload", icon=":material/upload_file:", on_click=_go_upload)


def _md(text: str) -> str:
    """검색 결과 글자를 마크다운에 그대로 보이게(링크·강조·수식 기호가 해석되지 않도록)."""
    return re.sub(r"([\\`*_\[\]<>#|~$])", r"\\\1", text)


RECOMMENDED = ":green-badge[추천 · 공식 사이트 신청 안내]"
PREV_YEAR = ":orange-badge[전년도 참고용]"
SIDO_SCOPE = ":gray-badge[시·도 단위]"


def _cand_row(c: nh.Candidate, value: bool, key: str, today: date, recommended: bool = False) -> bool:
    """검색 결과 한 건: 체크 · 제목(원문 링크) · 구분·출처·날짜 · 요약. 체크했으면 True. recommended면 '추천' 표시."""
    with st.container(border=True):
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


def _diagnostics(res: nh.HuntResult) -> None:
    """검색 출처별 연결 결과(이번 검색에서 마지막 요청). 문제가 있으면 펼쳐 둔다."""
    if not res.diagnostics:
        return
    bad = [d for d in res.diagnostics if not d.ok]
    with st.expander("검색 출처 연결 상태" + (" · 문제 있음" if bad else ""), expanded=bool(bad)):
        for d in res.diagnostics:
            st.markdown(f"{'✓' if d.ok else '✗'} {source_check.SOURCE_NAME.get(d.source, d.source)}: {d.detail}")
        if source_check.overseas_block_likely(res.diagnostics):
            st.warning(BLOCK_HINT)


def panel(sgg: str, label: str, eval_date: date, has_ordinance: bool, prefix: str) -> None:
    """후보 목록과 여러 글 추출·합성."""
    hunts = _hunts()
    c1, c2 = st.columns([1, 3])
    llm_notice.note(c2, factory.status("extract").is_mock)  # 찾으면 올해 글을 바로 LLM으로 추출한다
    if c1.button("다시 검색" if sgg in hunts else "공고 검색", key=f"{prefix}-hunt-btn", icon=":material/search:"):
        search(sgg, label, eval_date, has_ordinance, refresh=sgg in hunts)  # '다시 검색'은 저장된 검색 결과를 쓰지 않는다
    res: nh.HuntResult | None = hunts.get(sgg)
    if res is None:
        c2.caption("'공고 검색'을 누르면 " + " · ".join(nh.SOURCES) + "에서 이 지역 공고를 찾아 조건을 추출합니다.")
        return
    c2.caption(res.message + (f" (검색 호출 {res.calls}회)" if res.calls else ""))
    _diagnostics(res)
    if res.stage == "reviewed":
        for n in res.notices:
            link = f" · [원문]({n.source_url})" if n.source_url else ""
            when = f"접수 {n.apply_start or '?'}~{n.apply_end or '?'}" if n.apply_start or n.apply_end else "접수기간 없음"
            st.markdown(f"- {n.program_name or n.notice_id} · {when}{link}  \n  {n.summary() or '판정 조건 없음(법정 기준)'}")
        return
    if res.stage != "search":
        return
    a = res.auto
    if a and a.sources:
        with st.expander(f"추출한 글 {len(a.sources)}건", expanded=a.merged is None):
            _status_lines(a, prefix)
            pages = [r for r in a.sources if r.page and r.page.attachments]
            for r in pages[:3]:
                st.caption(f"첨부파일 — {r.candidate.source}(공고문 원본이면 내려받아 직접 올리세요)")
                for label_, url in r.page.attachments[:10]:
                    st.markdown(f"- [{label_}]({url})")

    checked = {r.candidate.url for r in a.used} if a else set()
    rec = nh.recommended_notice(res.candidates)  # 공식 사이트의 신청·공고 안내 한 건: 아무것도 안 골랐으면 미리 체크
    if rec and not checked:
        checked.add(rec.url)
    st.caption("올해 글, 구청 사이트, 신청 안내일수록 위에 놓았습니다. 체크한 글을 각각 추출해 같은 사업끼리 한 조건으로 합칩니다.")
    sig = hash(frozenset(checked)) & 0xFFFFFFFF  # 추출 뒤에는 쓴 글에 체크가 새로 놓이게
    cands = res.candidates
    row = lambda i, c: _cand_row(c, c.url in checked, f"{prefix}-cand-{sgg}-{sig:x}-{i}", eval_date, c is rec)  # noqa: E731
    picked = [c for i, c in enumerate(cands[:SHOW_FIRST]) if row(i, c)]
    if len(cands) > SHOW_FIRST:
        with st.expander(f"나머지 {len(cands) - SHOW_FIRST}건"):
            picked += [c for i, c in enumerate(cands[SHOW_FIRST:], SHOW_FIRST) if row(i, c)]
    if not picked:
        return
    if len(picked) > MAX_PICK:
        st.warning(f"한 번에 {MAX_PICK}건까지 추출합니다. 앞의 {MAX_PICK}건만 씁니다.")
        picked = picked[:MAX_PICK]
    stt = factory.status("extract")
    new = [c for c in picked if c.url not in _cache(sgg, eval_date.year)]
    cost = "샘플 결과(외부 전송 없음)" if stt.is_mock else (f"{stt.label}로 본문 {len(new)}건 전송" if new else "이미 추출한 글")
    if llm_notice.button(f"고른 글 {len(picked)}건에서 조건 뽑아 합치기 · {cost}", key=f"{prefix}-extract", mock=stt.is_mock,
                         ratio=(3, 2), type="primary"):
        try:
            usage.guard("llm_call")
        except usage.LimitExceeded as e:
            st.error(str(e))
            return
        provider = factory.get_provider("extract")
        with st.spinner("본문 가져와 추출하는 중"):
            try:
                a2 = nh.extract_sources(picked, provider, sgg, max_sources=len(picked), max_tries=len(picked), cache=_cache(sgg, eval_date.year))
            except LLMError as e:
                st.error(str(e))
                return
        res.auto = a2
        if not stt.is_mock:
            nh.search_after_closure(res, sgg, eval_date)
        if a2.merged is None:
            st.warning("고른 글에서 조건을 뽑지 못했습니다.")
            _status_lines(a2)
            return
        _set_draft(sgg, a2, provider.name)
        st.rerun()
