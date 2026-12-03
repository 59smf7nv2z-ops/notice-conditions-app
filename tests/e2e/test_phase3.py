"""Phase 3 실제 브라우저 검증: '후보 목록·지도' 한 화면, 표 행 → 오른쪽 '선택한 건물', '조건별 비교' 글자 잘림 없음.

대장은 서버 DB 캐시를 미리 채워 API를 부르지 않는다. 네이버 지도는 이 E2E 포트가 NCP에 등록돼 있지 않으면 인증 실패 → Leaflet으로 바뀐다.
"""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.helpers import WAIT, settle, to_candidates

pytestmark = pytest.mark.e2e


def test_single_screen_and_comparison_not_clipped(app_server, page: Page, monkeypatch):
    to_candidates(page, app_server, monkeypatch)
    # 한 화면: 화면 나누기 없음, 좌표 버튼·지도 안내·후보 표가 같이 있다
    expect(page.get_by_role("radiogroup")).to_have_count(1)  # 위쪽 용도 전환뿐(목록 | 지도 나누기 없음)
    expect(page.get_by_role("button", name="지도 좌표 불러오기", exact=False)).to_be_visible(timeout=WAIT)
    expect(page.get_by_text("핀을 누르면 건물 상세가", exact=False)).to_be_visible()
    grid = page.locator("[data-testid=stDataFrame]").filter(has_text="지도").last  # 대조표(맨 앞 '지도에 표시' 체크)
    expect(grid).to_be_visible()

    # 대조표 첫 행의 '지도에 표시' 체크 → 지도 이동·오른쪽 '선택한 건물'
    grid.scroll_into_view_if_needed()
    box = grid.bounding_box()
    page.mouse.click(box["x"] + 36, box["y"] + 35 + 17)  # 체크 상자 가운데
    expect(page.get_by_role("heading", name="선택한 건물")).to_be_visible(timeout=WAIT)
    settle(page)
    cells = page.locator("[data-testid=stTable]").last.locator("td, th")
    assert cells.count() > 0
    clipped = cells.evaluate_all("els => els.filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent)")
    assert clipped == []
