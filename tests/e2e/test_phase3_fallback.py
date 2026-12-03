"""Phase 3 Leaflet 폴백 E2E(결정 P3-B): 시험 페이지(naver_harness.py?engine=leaflet)로 지도만 띄운다.

기능만 본다(경계·핀이 그려진다). 범례 위치·줌 단계 같은 모양은 UI 개편 때 바뀌므로 보지 않는다(2026-12-03 개편 지시).
"""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_phase3_naver import WAIT, harness  # noqa: F401 - 같은 시험 서버를 쓴다

pytestmark = pytest.mark.e2e


def test_fallback_draws_boundaries_and_pins(page: Page, harness):  # noqa: F811
    page.goto(harness + "/?engine=leaflet&n=300")
    frame = page.frame_locator("iframe").first
    frame.locator(".leaflet-container").wait_for(timeout=WAIT)
    frame.locator("path.leaflet-interactive").first.wait_for(timeout=WAIT)  # 정적 경계(GeoJSON)
    assert frame.locator(".leaflet-marker-icon").count() > 0  # 핀 또는 묶음
