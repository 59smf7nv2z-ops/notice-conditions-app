"""건축물대장 단건 캐시."""

from datetime import date

import pandas as pd
import pytest

from core import building_api
from core.building_cache import BuildingNotFound, connect, count, parse_lot, search_building, upsert_from_title_df
from core.pipeline import run_region


def rec(pk="A", bun="0012", ji="0003", floors=2, bjd="10100", gb="0", dong=""):
    return {
        "mgmBldrgstPk": pk, "platPlc": f"서울특별시 종로구 청운동 {int(bun)}-{int(ji)}번지", "newPlatPlc": "",
        "dongNm": dong, "grndFlrCnt": floors, "totArea": 120.5, "mainPurpsCdNm": "단독주택", "strctCdNm": "벽돌구조",
        "useAprDay": "19850301", "sigunguCd": "11110", "bjdongCd": bjd, "platGbCd": gb, "bun": bun, "ji": ji,
    }


def fake_fetch(rows, calls=None):
    def fetch(sgg, bjd, **_k):
        if calls is not None:
            calls.append(bjd)
        df = pd.DataFrame(rows)
        return building_api.DongResult(df, len(df), 1, 0.01, [], [])

    return fetch


def test_second_search_uses_cache(tmp_path):
    db, calls = tmp_path / "c.db", []
    fetch = fake_fetch([rec()], calls)
    first = search_building("11110", "청운동 12-3", path=db, fetch_dong=fetch)
    again = search_building("11110", "서울특별시 종로구 청운동 12-3번지", path=db, fetch_dong=fetch)
    assert (first.source, again.source, again.api_calls) == ("live", "cache", 0)
    assert calls == ["10100"]


@pytest.mark.parametrize("query", ["청운동 1", "청운동 12", "청운동 12-30", "청운동 산 12-3"])
def test_other_lot_is_never_returned(tmp_path, query):
    db = tmp_path / "c.db"
    with pytest.raises(BuildingNotFound):
        search_building("11110", query, path=db, fetch_dong=fake_fetch([rec()]))


def test_api_failure_stores_nothing(tmp_path):
    db = tmp_path / "c.db"

    def boom(sgg, bjd, **_k):
        raise building_api.BuildingApiServerError("503", "down")

    with pytest.raises(building_api.BuildingApiError):
        search_building("11110", "청운동 12-3", path=db, fetch_dong=boom)
    assert count("11110", path=db) == 0


def test_all_buildings_on_one_lot_kept_and_refreshed(tmp_path):
    db = tmp_path / "c.db"
    assert upsert_from_title_df("11110", pd.DataFrame([rec("A", dong="1동"), rec("B", floors=5, dong="2동")]), path=db) == 2
    found = search_building("11110", "청운동 12-3", path=db)
    assert [r.total_floors for r in found.rows] == [2, 5]
    upsert_from_title_df("11110", pd.DataFrame([rec("B")]), path=db)
    assert count("11110", path=db) == 1


def test_old_table_with_made_up_rows_is_dropped(tmp_path):
    import sqlite3

    db = tmp_path / "c.db"
    with sqlite3.connect(db) as conn:
        conn.execute("create table building_cache (lawd_cd text, address text)")
    with connect(db) as conn:
        names = {r[0] for r in conn.execute("select name from sqlite_master where type='table'")}
    assert names == {"building"}


def test_bad_or_outside_address(tmp_path):
    for bad in ("", "청운동", "역삼동 1", "부산광역시 해운대구 청운동 1", "자하문로 12"):
        with pytest.raises(ValueError):
            search_building("11110", bad, path=tmp_path / "c.db", fetch_dong=fake_fetch([rec()]))
    assert parse_lot("11110", "서울 종로구 청운동 산 1-2") == ("10100", "1", 1, 2)


def test_pipeline_persist_writes_and_survives_failure(tmp_path):
    db = tmp_path / "c.db"
    run_region("11110", ["10100"], None, None, date(2026, 11, 15), {}, fetch=fake_fetch([rec()]),
               persist=lambda s, _b, df: upsert_from_title_df(s, df, path=db))
    assert count("11110", path=db) == 1

    def boom(*_a):
        raise OSError("disk")

    result = run_region("11110", ["10100"], None, None, date(2026, 11, 15), {}, fetch=fake_fetch([rec()]), persist=boom)
    assert any("저장에 실패" in w for w in result.warnings)
