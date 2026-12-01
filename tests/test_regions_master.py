"""행정구역 마스터: 이상 명칭 점검, 옛 이름으로 찾기, 미리 읽기(core/regions.py)."""

import time

import pytest

from core import regions


def test_master_has_no_anomalies():
    assert regions.audit() == []


@pytest.mark.parametrize("query, code", [
    ("광주광역시 서구", "12240"),
    ("광주 동구", "12210"),
    ("전라남도 목포", "12110"),
    ("전남 순천", "12150"),
    ("서울시 종로구", "11110"),
    ("강원도 춘천", "51110"),
])
def test_search_by_legacy_province_names(query, code):
    hits = regions.search(query)
    assert hits and hits[0].sigungu_cd == code and hits[0].bjdong_cd is None


def test_substring_aliases_do_not_hijack_search():
    """'광주'는 통합시 이름의 일부라 바꾸지 않는다 → 경기도 광주시도 그대로 찾는다."""
    labels = [h.label for h in regions.search("경기 광주")]
    assert labels and labels[0] == "경기도 광주시"


def test_warm_is_fast_second_time():
    regions.warm()
    t = time.perf_counter()
    regions.warm()
    assert time.perf_counter() - t < 0.05
