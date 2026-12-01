"""네이버 지오코딩(BCODE 필터) 우선, 못 찾으면 브이월드. 결과는 호출 측 세션 dict에만(파일·DB 저장 없음)."""

from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest
import requests
import responses

from core import geocode
from core.store import db, usage

ROW = {"mgmBldrgstPk": "1", "status": "CANDIDATE", "platPlc": "서울특별시 종로구 청운동 1번지", "newPlatPlc": "",
       "sigunguCd": "11110", "bjdongCd": "10100", "platGbCd": "0", "bun": "0001", "ji": "0000"}
VW_OK = {"response": {"status": "OK", "result": {"crs": "EPSG:4326", "point": {"x": "126.9", "y": "37.5"}}}}


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("NAVER_MAP_KEY_ID", "kid-test")
    monkeypatch.setenv("NAVER_MAP_KEY_SECRET", "ksecret-test")
    monkeypatch.setenv("VWORLD_GEOCODER_KEY", "vw-test")
    monkeypatch.setattr(geocode, "load_dotenv", lambda *a, **k: None)


def df() -> pd.DataFrame:
    return pd.DataFrame([ROW])


@responses.activate
def test_naver_request_shape_and_parse(keys):
    responses.get(geocode.NAVER_GEOCODE_URL, json={"status": "OK", "addresses": [{"x": "126.97", "y": "37.58"}]})
    point = geocode.geocode_naver(requests.Session(), ROW["platPlc"], "1111010100", geocode.naver_keys())
    assert point == (37.58, 126.97)
    req = responses.calls[0].request
    q = parse_qs(urlparse(req.url).query)
    assert q["filter"] == ["BCODE@1111010100"] and q["query"] == [ROW["platPlc"]]
    assert req.headers["x-ncp-apigw-api-key-id"] == "kid-test" and req.headers["x-ncp-apigw-api-key"] == "ksecret-test"
    assert req.headers["Accept"] == "application/json"


def test_bcode_of():
    assert geocode.bcode_of(ROW) == "1111010100"
    assert geocode.bcode_of({"sigunguCd": "1111", "bjdongCd": "10100"}) == ""


@responses.activate
def test_naver_empty_falls_back_to_vworld(keys):
    responses.get(geocode.NAVER_GEOCODE_URL, json={"status": "OK", "addresses": []})
    responses.get(geocode.GEOCODER_URL, json=VW_OK)
    cache: dict = {}
    r = geocode.geocode_buildings(df(), cache)
    assert r.found == 1 and r.calls_by == {"naver": 1, "vworld": 1}
    (value,) = cache.values()
    assert value["provider"] == "vworld" and (value["lat"], value["lng"]) == (37.5, 126.9)


@responses.activate
def test_naver_hit_skips_vworld(keys):
    responses.get(geocode.NAVER_GEOCODE_URL, json={"status": "OK", "addresses": [{"x": "126.97", "y": "37.58"}]})
    cache: dict = {}
    r = geocode.geocode_buildings(df(), cache)
    assert r.calls_by == {"naver": 1} and next(iter(cache.values()))["provider"] == "naver"


@responses.activate
def test_no_naver_keys_uses_vworld_only(monkeypatch):
    monkeypatch.setattr(geocode, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("NAVER_MAP_KEY_ID", raising=False)
    monkeypatch.setenv("VWORLD_GEOCODER_KEY", "vw-test")
    responses.get(geocode.GEOCODER_URL, json=VW_OK)
    assert geocode.provider() == "vworld"
    r = geocode.geocode_buildings(df(), {})
    assert r.calls_by == {"vworld": 1} and all(geocode.NAVER_GEOCODE_URL not in c.request.url for c in responses.calls)


@responses.activate
def test_auth_error_message_has_no_key(keys):
    responses.get(geocode.NAVER_GEOCODE_URL, status=401, json={"error": {"errorCode": "200", "message": "Authentication Failed"}})
    r = geocode.geocode_buildings(df(), {})
    assert r.stopped and "kid-test" not in r.stopped and "ksecret-test" not in r.stopped


@responses.activate
def test_results_not_persisted_and_counted(keys):
    responses.get(geocode.NAVER_GEOCODE_URL, json={"status": "OK", "addresses": [{"x": "126.97", "y": "37.58"}]})
    usage.set_subject("account:5")
    try:
        geocode.geocode_buildings(df(), {})
    finally:
        usage.set_subject(None)
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM api_cache").fetchone()[0] == 0
    assert not db.cache_dir().exists() or not any(db.cache_dir().iterdir())
    assert usage.today_total("account:5", ("geocode_api",)) == 1
