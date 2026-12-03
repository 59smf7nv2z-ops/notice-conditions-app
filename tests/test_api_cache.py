"""대장·공고 검색 결과 캐시(core/store/cache.py, notice_hunter.hunt). 다시 조회할 때까지 쓰고, 갱신 실패 때 지우지 않는다."""

from datetime import date

import pandas as pd
import pytest

from core import building_api
from core import notice_hunter as nh
from core.store import cache, db

TODAY = date(2026, 12, 1)


@pytest.fixture(autouse=True)
def _db():
    db.migrate()


def dong_result(area: float = 123.4) -> building_api.DongResult:
    cols = {c: [""] for c in building_api.COLUMNS}
    df = pd.DataFrame(cols).astype("object")
    df["bjdongCd"], df["platGbCd"], df["mgmBldrgstPk"], df["bun"] = ["01010"], ["0"], ["11110-100"], ["0012"]
    for c in building_api.NUMERIC_COLUMNS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["totArea"] = [area]
    return building_api.DongResult(df=df, total_count=1, api_calls=1, seconds=0.1, missing_fields=["x"], warnings=["w"])


def test_dong_cache_roundtrip_keeps_string_codes(monkeypatch):
    original = dong_result()
    monkeypatch.setattr(building_api, "fetch_dong", lambda sgg, bjd, **k: original)
    cache.fetch_dong_cached("11110", "10100")
    monkeypatch.setattr(building_api, "fetch_dong", lambda *a, **k: pytest.fail("API를 다시 부르면 안 된다"))
    hit = cache.fetch_dong_cached("11110", "10100")
    assert hit.api_calls == 0 and hit.missing_fields == ["x"] and hit.warnings == ["w"]
    pd.testing.assert_frame_equal(hit.df, original.df, check_dtype=False)
    assert hit.df.loc[0, "bjdongCd"] == "01010" and hit.df.loc[0, "bun"] == "0012"  # 코드가 숫자로 바뀌지 않는다
    assert cache.fetched_at_dong("11110", "10100") is not None and cache.fetched_at_dong("11110", "99999") is None


def test_refresh_calls_api_and_overwrites(monkeypatch):
    monkeypatch.setattr(building_api, "fetch_dong", lambda *a, **k: dong_result(100.0))
    cache.fetch_dong_cached("11110", "10100")
    monkeypatch.setattr(building_api, "fetch_dong", lambda *a, **k: dong_result(200.0))
    assert cache.fetch_dong_cached("11110", "10100", refresh=True).df.loc[0, "totArea"] == 200.0
    assert cache.fetch_dong_cached("11110", "10100").df.loc[0, "totArea"] == 200.0


def test_refresh_failure_keeps_old_cache(monkeypatch):
    monkeypatch.setattr(building_api, "fetch_dong", lambda *a, **k: dong_result(100.0))
    cache.fetch_dong_cached("11110", "10100")

    def down(*a, **k):
        raise building_api.BuildingApiServerError("99", "서버 오류")

    monkeypatch.setattr(building_api, "fetch_dong", down)
    with pytest.raises(building_api.BuildingApiServerError):
        cache.fetch_dong_cached("11110", "10100", refresh=True)
    assert cache.fetch_dong_cached("11110", "10100").df.loc[0, "totArea"] == 100.0


def test_hunt_cached_until_refresh(monkeypatch):
    monkeypatch.setattr(nh, "load_notices", lambda: [])
    calls = []
    cand = nh.Candidate("종로구 소규모 노후 건축물 안전점검 신청", "https://www.jongno.go.kr/1", "www.jongno.go.kr", "2026-03-01", "web",
                        score=9, year=2026, region_codes=["11110"])
    monkeypatch.setattr(nh, "search_candidates", lambda *a, **k: calls.append("naver") or ([cand], 3))
    monkeypatch.setattr(nh, "bojo_candidates", lambda *a, **k: calls.append("bojo") or [])
    first = nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    second = nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    # 종로구청 사이트의 신청 공고를 찾았으므로 보조금 포털은 찾지 않는다(final-search 통합)
    assert calls == ["naver"] and second.candidates == first.candidates and "저장된 검색 결과" in second.message
    assert "보조금통합포털은 찾지 않았습니다" in first.message and "보조금통합포털은 찾지 않았습니다" in second.message
    nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True, refresh=True)
    assert calls == ["naver", "naver"]


def test_portal_searched_when_no_official_notice(monkeypatch):
    """공식 사이트 신청 공고를 못 찾으면(뉴스만 있음·네이버 미설정) 보조금 포털을 찾는다."""
    monkeypatch.setattr(nh, "load_notices", lambda: [])
    calls = []
    news = nh.Candidate("종로구 노후 건축물 무료 안전점검", "https://news.example.com/1", "news.example.com", "2026-03-01", "news",
                        score=6, year=2026)
    monkeypatch.setattr(nh, "search_candidates", lambda *a, **k: calls.append("naver") or ([news], 3))
    monkeypatch.setattr(nh, "bojo_candidates", lambda *a, **k: calls.append("bojo") or [])
    nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    assert calls == ["naver", "bojo"]

    def not_configured(*a, **k):
        calls.append("naver")
        raise nh.NotConfigured("키 없음")

    monkeypatch.setattr(nh, "search_candidates", not_configured)
    nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True, refresh=True)
    assert calls == ["naver", "bojo", "naver", "bojo"]


def test_hunt_not_cached_when_a_source_failed(monkeypatch):
    monkeypatch.setattr(nh, "load_notices", lambda: [])
    calls = []
    monkeypatch.setattr(nh, "search_candidates", lambda *a, **k: calls.append("naver") or ([], 3))

    def down(*a, **k):
        calls.append("bojo")
        raise nh.HunterError("보조금통합포털 연결 실패")

    monkeypatch.setattr(nh, "bojo_candidates", down)
    nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    assert calls == ["naver", "bojo", "naver", "bojo"]  # 실패한 결과는 저장하지 않아 다음에 다시 찾는다


def _age(namespace: str, days: int) -> None:
    with db.connect() as conn:
        conn.execute("UPDATE api_cache SET fetched_at = ? WHERE namespace = ?",
                     ((pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)).isoformat(), namespace))


def test_hunt_cache_expires_after_cache_days(monkeypatch):
    """공고 검색 결과는 지자체 공용으로 CACHE_DAYS(7일)까지만 쓰고, 지나면 다시 찾는다."""
    monkeypatch.setattr(nh, "load_notices", lambda: [])
    calls = []
    cand = nh.Candidate("종로구 소규모 노후 건축물 안전점검 신청", "https://www.jongno.go.kr/1", "www.jongno.go.kr", "2026-03-01", "web",
                        score=9, year=2026, region_codes=["11110"])
    monkeypatch.setattr(nh, "search_candidates", lambda *a, **k: calls.append("naver") or ([cand], 3))
    monkeypatch.setattr(nh, "bojo_candidates", lambda *a, **k: [])
    nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    _age("hunt", nh.CACHE_DAYS - 1)
    nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    assert calls == ["naver"]
    _age("hunt", nh.CACHE_DAYS + 1)
    nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    assert calls == ["naver", "naver"]


def test_extract_cache_is_shared_between_sessions(monkeypatch):
    """같은 지자체·연도·글은 다른 세션(계정·게스트)도 LLM을 다시 부르지 않는다. 연결 실패 같은 결과는 공유하지 않는다."""
    from core.conditions import BusinessType, NoticeConditions
    from core.llm.base import Usage
    from core.llm.extractor import ClassifyResult, ExtractResult

    calls = []

    def fake_process(cand, provider, sigungu_cd=None, session=None):
        calls.append(cand.url)
        if cand.url.endswith("/down"):
            return nh.SourceResult(cand, status="skipped", reason="페이지 연결 실패")
        page = nh.PageContent(cand.url, "본문 " * 100, [("공고문.hwp", cand.url + "/f.hwp")])
        cls = ClassifyResult(BusinessType.APPLY_INSPECTION, "근거", "high", True, Usage("anthropic", "m1", input_tokens=500))
        ext = ExtractResult(NoticeConditions(notice_id="n1", program_name="안전점검", sigungu_codes=["11110"],
                                             business_type=BusinessType.APPLY_INSPECTION, min_years=30), ["확인할 점"])
        return nh.SourceResult(cand, page, cls, ext, status="used")

    monkeypatch.setattr(nh, "process_source", fake_process)
    ok = nh.Candidate("종로구 안전점검 신청", "https://www.jongno.go.kr/1", "www.jongno.go.kr", "2026-03-01", "web", year=2026)
    down = nh.Candidate("종로구 안전점검", "https://www.jongno.go.kr/down", "www.jongno.go.kr", "", "web")
    first = nh.extract_sources([ok, down], provider=None, sigungu_cd="11110", cache=nh.ExtractCache("11110", 2026))
    again = nh.extract_sources([ok, down], provider=None, sigungu_cd="11110", cache=nh.ExtractCache("11110", 2026))
    assert calls == [ok.url, down.url, down.url]  # 두 번째 세션은 성공한 글을 다시 읽지 않는다
    r = again.sources[0]
    assert (r.status, r.candidate, r.page.attachments) == ("used", ok, [("공고문.hwp", ok.url + "/f.hwp")])
    assert r.extract.notice == first.sources[0].extract.notice and r.extract.issues == ["확인할 점"]
    assert r.classify.has_repair_section and r.classify.usage.model == "m1" and r.classify.usage.input_tokens == 0
    nh.extract_sources([ok], provider=None, sigungu_cd="11140", cache=nh.ExtractCache("11140", 2026))  # 다른 지자체는 따로
    assert calls[-1] == ok.url
    _age("notice_extract", nh.CACHE_DAYS + 1)
    nh.extract_sources([ok], provider=None, sigungu_cd="11110", cache=nh.ExtractCache("11110", 2026))
    assert calls.count(ok.url) == 3
