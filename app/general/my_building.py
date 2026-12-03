"""일반인용 경로 1 '내 건물 확인하기': 주소 → 필지 대장(캐시) → 조례 기준 판정 → '이 지역 지원 사업 바로 보기'.

로직은 core/address.py·core/store/cache.lot_cached·core/general.py. 여기는 기본 위젯 바인딩만.
세션 키(app/state.py 계약): general.check(경로 1 결과), shared.address(Lot), shared.region({sigungu_cd}), shared.geo(지오코딩, 세션만).
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date

import streamlit as st

from app.general import result
from core import address, building_api, general, geocode, ordinances
from core.conditions import NoticeConditions, NotJudgeableNoticeError
from core.store import cache, usage

CHECK = "general.check"


def _jibun_of(text: str) -> list[str]:
    """도로명 → 지번(네이버). 같은 주소는 이 세션 동안만 기억한다(지오코딩 결과는 DB에 두지 않는다)."""
    memo = st.session_state.setdefault("shared.geo", {})
    if text not in memo:
        memo[text] = geocode.naver_jibun(text)
    return memo[text]


def lookup(text: str, key: str, notice: NoticeConditions | None = None, refresh: bool = False) -> None:
    """주소 확인 → GeneralResult를 session_state[key]에. notice가 있으면 공고 기준. 실패는 화면에 알리고 이전 결과는 지운다."""
    ss = st.session_state
    ss.pop(key, None)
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
    ss["shared.region"] = {"sigungu_cd": lot.sigungu_cd}  # 다른 경로가 이어 받는다
    if notice is not None and notice.sigungu_codes and lot.sigungu_cd not in notice.sigungu_codes:
        st.warning("입력한 주소가 이 공고의 지역 밖입니다. 조례(없으면 법정) 기준으로만 봅니다.")
        notice = None
    ordinance = ordinances.get_ordinance(lot.sigungu_cd)
    try:
        ss[key] = general.check_building(lot, r.df, notice, ordinance, date.today())
    except NotJudgeableNoticeError:
        st.warning("이 공고는 신청형 안전점검 지원 공고가 아니라 건물 조건으로 판정하지 않습니다. 조례(없으면 법정) 기준으로 봅니다.")
        ss[key] = general.check_building(lot, r.df, None, ordinance, date.today())


def address_box(key: str, notice: NoticeConditions | None = None) -> general.GeneralResult | None:
    """주소 칸(앞에서 확인한 주소를 채워 둔다) + 확인 · 대장 다시 조회. 결과(없으면 None)."""
    ss = st.session_state
    prev = ss.get("shared.address")
    if prev and not ss.get(f"{key}-addr"):
        ss[f"{key}-addr"] = address.Lot(**prev).address
    st.caption(address.HELP)
    text = st.text_input("주소", key=f"{key}-addr")
    a, b = st.columns(2)
    # 비활성으로 두지 않는다: 글자는 칸을 벗어날 때 확정돼서, 치자마자 누르면 비활성 버튼이 클릭을 먹는다(빈 칸은 resolve가 알린다)
    if a.button("확인", key=f"{key}-go", type="primary", use_container_width=True):
        lookup(text, key, notice)
    if ss.get(key) is not None and b.button("대장 다시 조회", key=f"{key}-refresh", use_container_width=True):
        lookup(text, key, notice, refresh=True)
    return ss.get(key)


def render() -> None:
    st.subheader("내 건물 확인하기")
    res = address_box(CHECK)
    if res is None:
        return
    result.render(res, key="g-b")
    if st.button("이 지역 지원 사업 바로 보기 →", key="g-to-support", type="primary"):
        ss = st.session_state  # 지역·주소는 shared.region·shared.address로 넘어가고, 그 지역 지원 사업을 바로 찾는다
        ss.update({"general.step": "support", "general.autosearch": ss["shared.region"]["sigungu_cd"]})
        st.rerun()
