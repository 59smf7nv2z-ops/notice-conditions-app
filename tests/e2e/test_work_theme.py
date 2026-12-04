"""작업 화면 테마(실제 브라우저): 셸과 같은 파랑·회색 바탕·움직임 문법, 움직임 줄이기면 움직임 없음."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.helpers import WAIT, pick_dong, pick_region, route, settle, start_guest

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


WHITE, SOFT_BLUE = "rgb(255, 255, 255)", "rgb(232, 239, 249)"
CSS_OF = "(sel) => { const e = document.querySelector(sel); const c = getComputedStyle(e); return [c.backgroundColor, c.borderTopColor, c.borderTopWidth]; }"


def test_inputs_and_uploader_follow_the_theme(app_server, page: Page):
    """Streamlit 1.67은 data-baseweb을 붙이지 않는다: 선택 상자·고른 항목 칩·글 상자·파일 올리기가 기본(회색·파랑 채움·영어) 그대로가 아니다."""
    url, _ = app_server
    start_guest(page, url)
    pick_region(page, "서울특별시", "종로구")
    pick_dong(page, "청운동")
    assert page.evaluate(CSS_OF, '[data-testid="stMultiSelect"] > div > div')[0] == WHITE  # 다중선택 상자는 흰 바탕
    tag = page.locator('[data-testid="stMultiSelectTagsContainer"] > span > span').first
    expect(tag).to_have_css("background-color", SOFT_BLUE, timeout=WAIT)  # 고른 항목 칩은 옅은 파랑(파랑 채움은 주 동작 하나)
    route(page, "내 지역 지원 사업 찾기")
    expect(page.locator('[data-testid="stSelectbox"]').first).to_be_visible(timeout=WAIT)
    assert page.evaluate(CSS_OF, '[data-testid="stSelectbox"] > div > div')[0] == WHITE
    for _ in range(4):  # 다시 그리는 중에 누른 클릭은 목록을 열지 못한다: 열릴 때까지 다시 누른다
        settle(page)
        page.get_by_role("combobox", name="시·도").click(timeout=WAIT)
        if page.get_by_role("listbox").count():
            break
        page.wait_for_timeout(400)
    drop = page.locator('div:has(> [data-testid="stSelectboxVirtualDropdown"])').first  # 펼친 목록은 누른 자리에서 커진다(pop-in)
    expect(drop).to_be_attached(timeout=WAIT)
    assert drop.evaluate("d => getComputedStyle(d).animationName") == "pop-in"
    page.keyboard.press("Escape")
    route(page, "사업 공고 직접 업로드")
    expect(page.locator('[data-testid="stFileUploaderDropzone"] button').first).to_be_visible(timeout=WAIT)
    label = page.locator('[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p').first
    assert label.evaluate("p => getComputedStyle(p).fontSize") == "0px"  # 영어 'Upload'는 보이지 않고
    assert label.evaluate("p => getComputedStyle(p, '::after').content") == '"파일 고르기"'  # 한글 이름이 대신 보인다
    assert page.locator('[data-testid="stFileUploaderDropzone"] button').first.evaluate("b => getComputedStyle(b).backgroundColor") == WHITE
