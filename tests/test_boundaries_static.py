"""법정동 경계: 단순화(경량), 정적 파일 우선 → 없으면 실행 중 받기, 파일 크기 한도."""

import json
import math
from pathlib import Path

import pytest
import responses

from core import boundaries as b

ROOT = Path(__file__).resolve().parents[1]


def circle(n: int = 1000, r_deg: float = 0.01, lat: float = 37.58, lng: float = 126.97) -> list:
    ring = [[lng + r_deg * math.cos(2 * math.pi * i / n), lat + r_deg * math.sin(2 * math.pi * i / n)] for i in range(n)]
    return ring + [ring[0]]


def area(ring: list) -> float:
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:]))) / 2


def fc(*rings, props=None) -> dict:
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": props or {}, "geometry": {"type": "MultiPolygon", "coordinates": [[r] for r in rings]}}]}


def test_simplify_keeps_shape_and_shrinks():
    src = circle()
    out = b.simplify(fc(src))["features"][0]["geometry"]["coordinates"][0][0]
    assert len(out) < 100 and abs(area(out) - area(src)) / area(src) < 0.02
    assert all(len(str(v).split(".")[1]) <= 5 for p in out for v in p)


def test_simplify_never_drops_rings():
    tiny = [[126.97, 37.58], [126.97001, 37.58], [126.97001, 37.58001], [126.97, 37.58001], [126.97, 37.58]]
    out = b.simplify(fc(tiny))["features"][0]["geometry"]["coordinates"][0][0]
    assert len(out) >= 4 and out[0] == out[-1]



def test_simplify_drops_specks_but_keeps_largest_part():
    big, speck = circle(), circle(20, 0.0002, lat=37.5, lng=126.5)  # 반지름 약 20m 섬
    out = b.simplify(fc(big, speck))["features"][0]["geometry"]["coordinates"]
    assert len(out) == 1  # 작은 섬은 버린다
    only = b.simplify(fc(speck))["features"][0]["geometry"]["coordinates"]
    assert len(only) == 1  # 조각이 하나뿐이면 작아도 남긴다

@responses.activate
def test_static_file_preferred_over_api(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "STATIC_DIR", tmp_path)
    feats = [
        {"type": "Feature", "properties": {"level": "sigungu", "code": "11110", "name": "서울특별시 종로구"},
         "geometry": {"type": "MultiPolygon", "coordinates": [[circle(8)]]}},
        {"type": "Feature", "properties": {"level": "emd", "code": "11110101", "name": "서울특별시 종로구 청운동"},
         "geometry": {"type": "MultiPolygon", "coordinates": [[circle(8, 0.005)]]}},
    ]
    (tmp_path / "11110.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    sig = b.sigungu_boundary("11110", cache={})
    emd = b.emd_boundaries("11110", cache={})
    assert sig["features"][0]["properties"]["sig_cd"] == "11110"
    props = emd["features"][0]["properties"]
    assert (props["emd_cd"], props["full_nm"]) == ("11110101", "서울특별시 종로구 청운동")
    assert len(responses.calls) == 0  # API를 부르지 않는다
    monkeypatch.setattr(b, "data_key", lambda: "TEST")
    responses.get(b.DATA_URL, json={"response": {"status": "NOT_FOUND"}})
    b.emd_boundaries("11140", cache={})  # 파일이 없는 지역은 실행 중에 받는다
    assert len(responses.calls) == 1


def test_boundary_files_within_budget():
    files = list((ROOT / "data" / "boundaries").glob("*.geojson"))
    assert all(f.stat().st_size <= 120_000 for f in files), [f.name for f in files if f.stat().st_size > 120_000]
    assert sum(f.stat().st_size for f in files) <= 15 * 1024 * 1024  # 만들기 스크립트가 보고하는 단위(MiB)와 같게
