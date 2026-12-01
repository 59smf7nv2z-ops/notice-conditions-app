"""Phase 3 실제 브라우저 검증: '후보 목록·지도' 한 화면, 표 행 → 오른쪽 '선택한 건물', '조건별 비교' 글자 잘림 없음.

대장은 서버 DB 캐시를 미리 채워 API를 부르지 않는다. 네이버 지도는 이 E2E 포트가 NCP에 등록돼 있지 않으면 인증 실패 → Leaflet으로 바뀐다.
"""

import json
from datetime import date

import pytest
from playwright.sync_api import Page, expect

from core import building_api
from core.store import cache
from tests.e2e.test_phase1 import WAIT, pick_region, server_db, settle, start_guest
from tests.test_app_smoke import fake_items

pytestmark = pytest.mark.e2e


def to_candidates(page: Page, app_server, monkeypatch) -> None:
    """종로구 청운동(가짜 대장 4건, 저장된 대장이라 API 0회)을 조회·판정한 '2 후보 목록·지도'까지."""
    url, data = app_server
    server_db(monkeypatch, data)
    df, missing = building_api.to_dataframe(fake_items("10100"))
    cache.put("bldg_title", "11110:10100", json.dumps({"df": df.to_json(orient="split", force_ascii=False),
                                                       "missing_fields": missing, "warnings": []}, ensure_ascii=False))
    cache.put("hunt", f"11110:{date.today().year}", json.dumps({"cands": [], "bojo": 0}))

    page.set_viewport_size({"width": 1280, "height": 900})
    start_guest(page, url)
    pick_region(page, "서울특별시", "종로구")
    dongs = page.get_by_role("combobox", name="읍·면·동(여러 개)")
    dongs.click()
    page.keyboard.type("청운동")
    page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="공고·조례 검색").click()
    page.get_by_role("button", name="③ 후보 건물 찾기 →").click(timeout=WAIT)
    page.get_by_role("button", name="조회·판정").click(timeout=WAIT)
    expect(page.get_by_text("건축물대장 조회 0회")).to_be_visible(timeout=WAIT)
    settle(page)


def test_single_screen_and_comparison_not_clipped(app_server, page: Page, monkeypatch):
    to_candidates(page, app_server, monkeypatch)
    # 한 화면: 화면 나누기 없음, 좌표 버튼·지도 안내·후보 표가 같이 있다
    expect(page.get_by_role("radiogroup")).to_have_count(0)
    expect(page.get_by_role("button", name="지도 좌표 불러오기", exact=False)).to_be_visible(timeout=WAIT)
    expect(page.get_by_text("핀을 누르면 건물 상세가", exact=False)).to_be_visible()
    grid = page.locator("[data-testid=stDataFrame]").last
    expect(grid).to_be_visible()

    # 표 첫 행 고르기(행 머리 칸) → 오른쪽 '선택한 건물'
    grid.scroll_into_view_if_needed()
    box = grid.bounding_box()
    page.mouse.click(box["x"] + 12, box["y"] + 35 + 17)
    expect(page.get_by_role("heading", name="선택한 건물")).to_be_visible(timeout=WAIT)
    settle(page)
    cells = page.locator("[data-testid=stTable]").last.locator("td, th")
    assert cells.count() > 0
    clipped = cells.evaluate_all("els => els.filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent)")
    assert clipped == []
