"""공고 검색 정확도: 동명 구 교차 검증, 시·도 확장 검색, 전년도 배지, 출처 표시."""

from datetime import date
from types import SimpleNamespace

import pytest

from core import notice_hunter as nh
from core import regions
from core.llm.base import Usage
from core.llm.mock import sample_extract

TODAY = date(2026, 12, 1)
BUSAN_JUNG = regions.search("부산 중구")[0].sigungu_cd


class Gov:
    """AI가 지자체를 gov로 읽었다고 돌려주는 가짜 공급자(신청형 안전점검)."""

    name, model = "fake", "fake"

    def __init__(self, gov: str):
        self.gov = gov

    def generate_json(self, system, parts, schema):
        data = sample_extract().model_dump() | {"local_gov": {"value": self.gov, "evidence": None}}
        return schema(business_type="APPLY_INSPECTION", business_evidence=None, has_repair_section=False, **data), Usage("f", "f")


def page_with(text: str):
    return lambda url, session=None: nh.PageContent(url, text * 8, [])


def web(title: str = "중구 소규모 노후건축물 안전점검 신청 안내") -> nh.Candidate:
    return nh.Candidate(title, "https://www.example.go.kr/1", "www.example.go.kr", "", "web", score=9, year=2026)


def test_homonym_without_province_is_rejected(monkeypatch):
    monkeypatch.setattr(nh, "fetch_page", page_with("중구청 건축과 소규모 노후건축물 무료 안전점검 신청을 받습니다. "))
    r = nh.process_source(web(), Gov("중구"), BUSAN_JUNG)
    assert r.status == "region_mismatch" and "같은 이름" in r.reason


def test_homonym_with_province_text_is_accepted(monkeypatch):
    monkeypatch.setattr(nh, "fetch_page", page_with("부산광역시 중구청 소규모 노후건축물 무료 안전점검 신청을 받습니다. "))
    assert nh.process_source(web(), Gov("중구"), BUSAN_JUNG).status == "used"


def test_unique_name_still_accepted_without_codes(monkeypatch):
    monkeypatch.setattr(nh, "fetch_page", page_with("종로구청 소규모 노후건축물 무료 안전점검 신청을 받습니다. "))
    assert nh.process_source(web("종로구 안전점검"), Gov("종로구청"), "11110").status == "used"


def test_sido_fallback_only_when_empty(monkeypatch):
    monkeypatch.setattr(nh, "load_notices", lambda: [])
    monkeypatch.setattr(nh, "bojo_candidates", lambda *a, **k: [])
    sido_cand = nh.Candidate("부산 소규모 노후건축물 안전점검 신청", "https://www.busan.go.kr/1", "www.busan.go.kr", "", "web",
                             score=8, year=2026, scope="sido")
    calls = []

    def fake(region, today, session=None, display=20, sido_only=False):
        calls.append(sido_only)
        return ([sido_cand], 1) if sido_only else ([], 3)

    monkeypatch.setattr(nh, "search_candidates", fake)
    r = nh.hunt(BUSAN_JUNG, "부산광역시 중구", TODAY, has_ordinance=True)
    assert calls == [False, True] and r.candidates == [sido_cand] and r.calls == 4 and "시·도 단위" in r.message

    calls.clear()
    monkeypatch.setattr(nh, "search_candidates", lambda *a, sido_only=False, **k: calls.append(sido_only) or ([web()], 3))
    nh.hunt(BUSAN_JUNG, "부산광역시 중구", TODAY, has_ordinance=True, refresh=True)
    assert calls == [False]  # 시·군·구 후보가 있으면 넓히지 않는다


def test_sido_scoring_needs_province_name():
    target = nh.sido_target(BUSAN_JUNG)
    keep = nh.Candidate("부산 소규모 노후 건축물 안전점검 신청 안내", "https://news.example.com/a", "news.example.com", "2026-03-01", "news")
    other = nh.Candidate("소규모 노후 건축물 안전점검 신청 안내", "https://news.example.com/b", "news.example.com", "2026-03-01", "news")
    got = nh.score_candidates([keep, other], target, TODAY)
    assert [c.url for c in got] == [keep.url]
    assert target.query_name == "부산" and nh.queries_for_sido(target, TODAY)[0][1].startswith("부산 소규모 노후건축물 안전점검")


@pytest.mark.parametrize("year, badge", [(2025, True), (2026, False), (None, False)])
def test_prev_year(year, badge):
    c = nh.Candidate("t", "https://x", "x", "", "web", year=year)
    assert nh.prev_year(c, TODAY) is badge


def test_sources_constant_has_no_gov24():
    assert nh.SOURCES == ("네이버 검색 API(웹문서·뉴스)", "보조금통합포털 지방보조사업")
    assert not any("보조금24" in s for s in nh.SOURCES)


def test_list_shows_badges(monkeypatch):
    from tests.test_app_smoke import fakes, open_home  # noqa: F401
    cands = [nh.Candidate("2025년 종로구 노후 건축물 안전점검 신청", "https://www.jongno.go.kr/a", "www.jongno.go.kr", "2025-03-01", "web",
                          score=6, year=2025),
             nh.Candidate("서울 소규모 노후건축물 안전점검", "https://news.example.com/b", "news.example.com", "2026-03-01", "news",
                          score=5, year=2026, scope="sido")]
    monkeypatch.setattr(nh, "hunt", lambda *a, **k: nh.HuntResult("search", candidates=cands, message="검색 후보 2건."))
    at = open_home()
    at.session_state["region"] = {"sgg": "11110", "all": True, "dongs": [], "v": 9}
    at.run()
    at.button(key="home-search").click().run()
    text = " ".join(m.value for m in at.markdown)
    assert text.count("전년도 참고용") == 1 and text.count("시·도 단위") == 1
    captions = " ".join(c.value for c in at.caption)
    assert all(s in captions for s in nh.SOURCES) and "보조금24" not in captions
