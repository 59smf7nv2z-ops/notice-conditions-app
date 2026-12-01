"""Phase 3 Leaflet 폴백 E2E(결정 P3-B): 시험 페이지(naver_harness.py?engine=leaflet)로 지도만 띄운다."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_phase3_naver import WAIT, harness  # noqa: F401 - 같은 시험 서버를 쓴다

pytestmark = pytest.mark.e2e


def test_fallback_draws_with_legend_clear_of_scale(page: Page, harness):  # noqa: F811
    page.goto(harness + "/?engine=leaflet&n=300")
    frame = page.frame_locator("iframe").first
    frame.locator(".leaflet-container").wait_for(timeout=WAIT)
    frame.locator(".leaflet-control-scale").wait_for(timeout=WAIT)
    legend = frame.locator(".map-legend").bounding_box()
    scale = frame.locator(".leaflet-control-scale").bounding_box()
    overlap = not (legend["x"] > scale["x"] + scale["width"] or scale["x"] > legend["x"] + legend["width"]
                   or legend["y"] > scale["y"] + scale["height"] or scale["y"] > legend["y"] + legend["height"])
    assert not overlap
    assert frame.locator("svg[viewBox='0 0 30 40']").count() > 0 or frame.locator(".marker-cluster").count() > 0
    # 휠 한 칸: 줌이 0.25 단위로 움직인다(정수 단계로 튀지 않음)
    z0 = frame.locator(".leaflet-container").evaluate("el => { for (const k in window) { const v = window[k]; if (v && v._leaflet_id && v.getZoom) return v.getZoom(); } return null; }")
    box = frame.locator(".leaflet-container").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, -100)
    page.wait_for_timeout(800)
    z1 = frame.locator(".leaflet-container").evaluate("el => { for (const k in window) { const v = window[k]; if (v && v._leaflet_id && v.getZoom) return v.getZoom(); } return null; }")
    assert z0 is not None and 0 < z1 - z0 <= 1 and round((z1 - z0) * 4) == (z1 - z0) * 4
