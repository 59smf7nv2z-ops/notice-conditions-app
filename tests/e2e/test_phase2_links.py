"""원문·출처 링크는 모두 새 탭(target=_blank, rel=noopener noreferrer)으로 연다."""

import json
from dataclasses import asdict
from datetime import date

import pytest
from playwright.sync_api import Page, expect

from core import notice_hunter as nh
from core.store import cache
from tests.e2e.test_phase1 import WAIT, pick_region, server_db, start_guest

pytestmark = pytest.mark.e2e


def test_all_external_links_open_new_tab(app_server, page: Page, monkeypatch):
    url, data = app_server
    server_db(monkeypatch, data)
    year = date.today().year
    cands = [
        nh.Candidate(f"{year}년 마포구 소규모 노후건축물 안전점검 신청", "https://www.mapo.go.kr/notice/1", "www.mapo.go.kr",
                     f"{year}-03-01", "web", score=9, year=year),
        nh.Candidate(f"{year - 1}년 마포구 노후 건축물 점검", "https://news.example.com/a", "news.example.com", f"{year - 1}-05-01",
                     "news", score=2, year=year - 1),
    ]
    cache.put("hunt", f"11440:{year}", json.dumps({"cands": [asdict(c) for c in cands], "bojo": 0}, ensure_ascii=False))

    start_guest(page, url)
    pick_region(page, "서울특별시", "마포구")
    page.get_by_role("button", name="공고·조례 검색").click()
    page.get_by_text("공고 검색 결과 · 여러 글을 골라 조건 합치기").click(timeout=WAIT)
    expect(page.get_by_role("link", name=cands[0].title)).to_be_visible(timeout=WAIT)
    expect(page.get_by_text("전년도 참고용")).to_be_visible()

    links = page.locator('[data-testid="stMain"] a[href^="http"]')
    assert links.count() >= 2
    for i in range(links.count()):
        a = links.nth(i)
        assert a.get_attribute("target") == "_blank", a.get_attribute("href")
        assert "noopener" in (a.get_attribute("rel") or ""), a.get_attribute("href")
