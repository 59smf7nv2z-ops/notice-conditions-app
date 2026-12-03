"""일반인용 핵심 로직: 주소 해석(core/address.py), 필지 대장 캐시(cache.lot_cached), 한 필지 판정(core/general.py)."""

import json
from datetime import date

import pandas as pd
import pytest

from core import address, building_api, general
from core.address import AddressError, Lot
from core.conditions import BusinessType, NoticeConditions
from core.store import cache, db

TODAY = date(2026, 12, 3)


@pytest.fixture(autouse=True)
def _db():
    db.migrate()


@pytest.mark.parametrize("text, want", [
    ("서울특별시 종로구 청운동 12-3", ("11110", "10100", "0", 12, 3)),
    ("서울 종로구 청운동 12번지", ("11110", "10100", "0", 12, 0)),
    ("종로구 청운동 산 5-1", ("11110", "10100", "1", 5, 1)),
    ("청운동 산12", ("11110", "10100", "1", 12, 0)),
    ("당진시 송악읍 가학리 123 (가학리)", ("44270", "25342", "0", 123, 0)),
    ("경기도 성남시 분당구 정자동 178-1 그린팩토리", ("41135", "10300", "0", 178, 1)),  # 네이버 지번 주소 끝의 건물 이름
])
def test_parse_jibun(text, want):
    lot = address.parse_jibun(text)
    assert (lot.sigungu_cd, lot.bjdong_cd, lot.plat_gb, lot.bun, lot.ji) == want


def test_lot_address_text():
    assert Lot("11110", "10100", "1", 5, 1, "서울특별시 종로구 청운동").address == "서울특별시 종로구 청운동 산 5-1"
    assert Lot("11110", "10100", "0", 12, 0, "서울특별시 종로구 청운동").address == "서울특별시 종로구 청운동 12"


def test_same_dong_name_needs_more_and_road_goes_to_geocoder():
    with pytest.raises(AddressError, match="여러 곳"):
        address.parse_jibun("대흥동 10")
    assert address.parse_jibun("대전 중구 대흥동 10").sigungu_cd == "30140"
    assert address.parse_jibun("서울 종로구 자하문로 1") is None  # 도로명은 지번이 아니다
    assert address.parse_jibun("12-3") is None
    with pytest.raises(AddressError, match="지번 주소로 읽지 못했습니다"):
        address.resolve("서울 종로구 자하문로 1")  # 지오코더 없음
    asked = []
    lot = address.resolve("서울 종로구 자하문로 1", lambda q: asked.append(q) or ["서울특별시 종로구 청운동 12-3"])
    assert asked == ["서울 종로구 자하문로 1"] and (lot.bjdong_cd, lot.bun, lot.ji) == ("10100", 12, 3)
    with pytest.raises(AddressError, match="여러 곳으로"):
        address.resolve("중앙로 1", lambda q: ["대전광역시 중구 대흥동 1", "대구광역시 중구 동인동1가 1"])
    with pytest.raises(AddressError, match="찾지 못했습니다"):
        address.resolve("없는로 1", lambda q: [])


def _ledger(rows: list[dict]) -> building_api.DongResult:
    cols = {c: [r.get(c, "") for r in rows] for c in building_api.COLUMNS}
    df, _ = building_api.to_dataframe([{c: cols[c][i] for c in cols} for i in range(len(rows))])
    return building_api.DongResult(df, len(rows), 1, 0.0, [], [])


def _row(pk: str, bun: str, ji: str = "0000", **kw) -> dict:
    return {"mgmBldrgstPk": pk, "sigunguCd": "11110", "bjdongCd": "10100", "platGbCd": "0", "bun": bun, "ji": ji, "bldNm": "",
            "dongNm": "", "mainAtchGbCdNm": "주건축물", "regstrGbCdNm": "일반", "strctCdNm": "철근콘크리트구조",
            "mainPurpsCdNm": "단독주택", "grndFlrCnt": "2", "totArea": "120.5", "useAprDay": "19850301", **kw}


def test_lot_cache_order(monkeypatch):
    """필지 캐시 → 동 전체 캐시에서 고르기 → API(필지 조건). 다시 조회(refresh)는 늘 API."""
    calls = []
    monkeypatch.setattr(building_api, "fetch_dong", lambda s, b, extra=None, **k: calls.append(extra) or _ledger([_row("p1", "0012", "0003")]))
    r = cache.lot_cached("11110", "10100", "0", 12, 3)
    assert calls == [{"platGbCd": "0", "bun": "0012", "ji": "0003"}] and list(r.df["mgmBldrgstPk"]) == ["p1"]
    assert cache.lot_cached("11110", "10100", "0", 12, 3).api_calls == 0 and len(calls) == 1
    cache.lot_cached("11110", "10100", "0", 12, 3, refresh=True)
    assert len(calls) == 2

    dong = _ledger([_row("a", "0007"), _row("b", "0007"), _row("c", "0008")])  # 이 동 전체를 실무용에서 이미 받았다
    cache.put("bldg_title", "11110:10100", json.dumps({"df": dong.df.to_json(orient="split", force_ascii=False),
                                                       "missing_fields": [], "warnings": []}))
    r = cache.lot_cached("11110", "10100", "0", 7, 0)
    assert len(calls) == 2 and sorted(r.df["mgmBldrgstPk"]) == ["a", "b"]
    assert cache.lot_cached("11110", "10100", "1", 7, 0).df.empty  # 산 7은 다른 필지


def test_check_building_uses_same_engine_with_general_labels():
    lot = Lot("11110", "10100", "0", 7, 0, "서울특별시 종로구 청운동")
    df = _ledger([_row("old", "0007", bldNm="가동"), _row("new", "0007", useAprDay="20200101", dongNm="나동"),
                  _row("annex", "0007", mainAtchGbCdNm="부속건축물")]).df
    res = general.check_building(lot, df, None, None, TODAY)  # 조례 자료 없음 → 법정 기준(30년)
    assert res.basis == "ordinance" and res.basis_name.startswith("법정 기준")
    assert [b.label for b in res.buildings] == ["해당 가능", "해당 없음", "해당 없음"] and res.label == "해당 가능"
    old = res.buildings[0]
    assert old.name == "가동" and old.age == 41 and old.floors == "2층" and old.area == "120.50㎡"
    assert any(c["조건"] == "경과연수" for c in old.checks)
    assert general.GeneralResult.from_payload(json.loads(json.dumps(res.to_payload()))) == res  # 저장·불러오기 그대로

    notice = NoticeConditions(notice_id="n", program_name="종로 안전점검", sigungu_codes=["11110"],
                              business_type=BusinessType.APPLY_INSPECTION, min_years=50)
    by_notice = general.check_building(lot, df, notice, None, TODAY)
    assert by_notice.basis == "notice" and by_notice.basis_name == "공고 · 종로 안전점검"
    assert by_notice.buildings[0].label == "해당 없음"  # 공고(50년) 미달. '조례 기준만 해당'은 조례에 규모 수치가 있을 때만(실무와 같은 엔진)
    assert "경과연수 미달" in by_notice.buildings[0].reason

    empty = general.check_building(lot, pd.DataFrame(), None, None, TODAY)
    assert empty.buildings == [] and empty.status is None and empty.label == "건물 없음"
