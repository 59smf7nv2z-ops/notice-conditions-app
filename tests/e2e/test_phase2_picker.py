"""Phase 2 지역 선택: 더미 항목 없음, 휠 튕김 없음, '읍·면·동 전체'면 개별 선택 숨김."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_phase1 import WAIT, start_guest

pytestmark = pytest.mark.e2e
DUMMY = ("고르세요", "골라 주세요")


def open_region(page: Page) -> None:
    page.get_by_text("지역 선택").first.click()
    expect(page.get_by_role("listbox", name="도·특별시·광역시")).to_be_visible(timeout=WAIT)


def option_texts(page: Page) -> list[str]:
    return [o.inner_text().strip() for o in page.get_by_role("option").all()]


def test_no_dummy_option_in_any_listbox(app_server, page: Page):
    url, _ = app_server
    start_guest(page, url)
    open_region(page)
    page.get_by_label("지역 이름으로 찾기").fill("중구")
    page.get_by_label("지역 이름으로 찾기").press("Enter")
    expect(page.get_by_role("listbox", name="찾은 지역", exact=False)).to_be_visible(timeout=WAIT)
    assert option_texts(page) and not any(t in DUMMY for t in option_texts(page))


def test_wheel_does_not_bounce(app_server, page: Page):
    """첫 선택으로 앱이 다시 그려지는 사이에 더 굴려도, 옛 값으로 끌려 돌아가지 않고 마지막 선택이 남는다."""
    url, _ = app_server
    start_guest(page, url)
    open_region(page)
    wheel = page.get_by_role("listbox", name="도·특별시·광역시")
    wheel.scroll_into_view_if_needed()
    page.wait_for_timeout(500)  # 페이지 스크롤이 끝난 뒤(페이지가 구르던 중이면 휠이 입력을 페이지로 넘긴다)
    box = wheel.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(600)  # 마우스를 잠시 올려 둬야 휠이 페이지 대신 굴러간다

    def roll(n: int) -> None:
        for _ in range(n):
            page.mouse.wheel(0, 100)
            page.wait_for_timeout(60)

    roll(3)                      # 서울 → 전남광주 → 부산
    page.wait_for_timeout(320)   # 부산을 앱으로 보내 다시 그리는 동안
    roll(3)                      # 대구 → 인천 → 대전
    page.wait_for_timeout(1500)
    tops = []
    for _ in range(20):
        tops.append(wheel.evaluate("el => el.scrollTop"))
        page.wait_for_timeout(50)
    assert max(tops) - min(tops) <= 1, f"멈춘 뒤에도 움직였다: {tops}"
    assert wheel.locator('[aria-selected="true"]').inner_text().strip() == "대전광역시"
    expect(page.get_by_role("listbox", name="구·군")).to_be_visible(timeout=WAIT)
    expect(page.get_by_role("option", name="유성구", exact=True)).to_be_visible(timeout=WAIT)  # 앱도 대전으로 바뀌었다


def test_all_dongs_hides_multiselect(app_server, page: Page):
    url, _ = app_server
    start_guest(page, url)
    open_region(page)
    page.get_by_role("listbox", name="도·특별시·광역시").get_by_role("option", name="서울특별시", exact=True).click()
    page.get_by_role("option", name="종로구", exact=True).first.click(timeout=WAIT)
    dongs = page.get_by_role("combobox", name="읍·면·동(여러 개)")
    expect(dongs).to_be_visible(timeout=WAIT)
    page.get_by_text("읍·면·동 전체 (87곳)").click()
    expect(dongs).to_have_count(0, timeout=WAIT)
    page.get_by_text("읍·면·동 전체 (87곳)").click()
    expect(dongs).to_be_visible(timeout=WAIT)
