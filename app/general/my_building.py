"""일반인용 경로 1 '내 건물 확인하기': 주소 → 필지 대장(캐시) → 조례 기준 판정 → '이 지역 지원 사업 바로 보기'.

로직은 core/address.py·core/store/cache.lot_cached·core/general.py. 여기는 기본 위젯 바인딩만.
세션 키(app/state.py 계약): general.check(GeneralResult), shared.address(Lot), shared.region({sigungu_cd}), shared.geo(지오코딩, 세션만).
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date

import streamlit as st

from core import address, building_api, general, geocode, ordinances
from core.store import cache, usage

CHECK = "general.check"
SHOW = 30  # 한 필지에 건물이 많으면(궁궐·단지 등 100동 넘게) 앞의 몇 동만 펼쳐 보인다


def _jibun_of(text: str) -> list[str]:
    """도로명 → 지번(네이버). 같은 주소는 이 세션 동안만 기억한다(지오코딩 결과는 DB에 두지 않는다)."""
    memo = st.session_state.setdefault("shared.geo", {})
    if text not in memo:
        memo[text] = geocode.naver_jibun(text)
    return memo[text]


def lookup(text: str, refresh: bool = False) -> None:
    """주소 확인 → 결과를 general.check에. 실패는 화면에 알리고 이전 결과는 지운다."""
    ss = st.session_state
    ss.pop(CHECK, None)
    try:
        lot = address.resolve(text, _jibun_of)
        usage.guard("building_api")
        with st.spinner("건축물대장 조회 중"):
            r = cache.lot_cached(lot.sigungu_cd, lot.bjdong_cd, lot.plat_gb, lot.bun, lot.ji, refresh=refresh)
    except (address.AddressError, geocode.GeocodeError, usage.LimitExceeded) as e:
        st.error(str(e))
        return
    except building_api.BuildingApiError as e:
        st.error(f"건축물대장 조회에 실패했습니다: {e}")
        return
    ss["shared.address"] = asdict(lot)
    ss["shared.region"] = {"sigungu_cd": lot.sigungu_cd}  # 경로 2(지원 사업 보기)가 이어 받는다
    ss[CHECK] = general.check_building(lot, r.df, None, ordinances.get_ordinance(lot.sigungu_cd), date.today())


def show(res: general.GeneralResult) -> None:
    """예비 확인 결과(경로 1·2 공용)."""
    st.markdown(f"**{res.address}** · 판정 기준: {res.basis_name} · 기준일 {res.eval_date}")
    if not res.buildings:
        st.warning("건축물대장에서 이 지번의 건물을 찾지 못했습니다. 지번을 확인하거나, 대장이 없는 건물인지 구청에 문의하세요.")
        return
    st.markdown(f"#### 결과: {res.label}")
    for i, b in enumerate(res.buildings[:SHOW]):
        with st.expander(f"{b.name} — {b.label}", expanded=i == 0):
            st.write(f"주용도 {b.use or '-'} · 구조 {b.structure or '-'} · 사용승인 {b.approval or '-'}"
                     f"{f' ({b.age}년 경과)' if b.age is not None else ''} · 지상 {b.floors or '-'} · 연면적 {b.area or '-'}")
            if b.reason:
                st.caption(b.reason)
            if b.checks:
                st.dataframe(b.checks, hide_index=True, use_container_width=True)
    if len(res.buildings) > SHOW:
        st.caption(f"이 필지의 건물 {len(res.buildings)}동 중 {SHOW}동만 보입니다(해당 가능·확인 필요가 앞).")
    st.info(general.NOTICE_ONLY)


def render() -> None:
    ss = st.session_state
    st.subheader("내 건물 확인하기")
    st.caption(address.HELP)
    text = st.text_input("주소", key="g-addr")
    a, b = st.columns([1, 1])
    if a.button("확인", key="g-addr-go", type="primary", disabled=not text.strip(), use_container_width=True):
        lookup(text)
    res = ss.get(CHECK)
    if res is None:
        return
    if b.button("대장 다시 조회", key="g-addr-refresh", use_container_width=True):
        lookup(text, refresh=True)
        res = ss.get(CHECK)
        if res is None:
            return
    show(res)
    if st.button("이 지역 지원 사업 바로 보기 →", key="g-to-support", type="primary"):
        ss["general.step"] = "support"  # 지역·주소는 shared.region·shared.address로 넘어간다
        st.rerun()
