"""작업 화면 테마(실제 브라우저): 셸과 같은 파랑·회색 바탕·움직임 문법, 움직임 줄이기면 움직임 없음."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.helpers import WAIT, pick_dong, pick_region, route, start_guest

pytestmark = pytest.mark.e2e

BLUE = "rgb(29, 86, 188)"


def test_work_screen_uses_shell_tokens(app_server, page: Page):
    url, _ = app_server
    start_guest(page, url)
    route(page, "소규모 노후 건축물 검색")
    pick_region(page, "서울특별시", "종로구")
    pick_dong(page, "청운동")
    start = page.locator(".st-key-home-start button")
    expect(start).to_be_enabled(timeout=WAIT)
    expect(start).to_have_css("background-color", BLUE)  # 주 동작은 셸과 같은 파랑(색 전환이 끝난 뒤)
    assert page.evaluate("getComputedStyle(document.querySelector('[data-testid=stApp]')).backgroundColor") == "rgb(244, 245, 247)"
    assert "Apple SD Gothic Neo" in page.evaluate("getComputedStyle(document.body).fontFamily")
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--ease').trim()") == "cubic-bezier(0.22, 1, 0.36, 1)"


def test_reduced_motion_turns_screen_motion_off(app_server, page: Page):
    url, _ = app_server
    page.emulate_media(reduced_motion="reduce")
    start_guest(page, url)
    route(page, "소규모 노후 건축물 검색")
    view = page.locator('[class*="st-key-view-stage-home"]')
    expect(view).to_be_attached(timeout=WAIT)
    assert view.evaluate("v => getComputedStyle(v).animationName") == "none"
