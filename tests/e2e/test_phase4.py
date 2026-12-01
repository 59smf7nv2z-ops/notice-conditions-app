"""Phase 4 실제 브라우저 검증: ③ 안내문 필터, 상급자 보고서 보기."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_phase1 import WAIT, settle, step
from tests.e2e.test_phase3 import to_candidates

pytestmark = pytest.mark.e2e


def test_multiselect_closes_after_pick(app_server, page: Page, monkeypatch):
    to_candidates(page, app_server, monkeypatch)
    step(page, "3 안내문")
    page.get_by_role("button", name="확인필요", exact=True).click(timeout=WAIT)  # 판정 상태 pills
    settle(page)
    page.get_by_role("button", name="주용도", exact=True).click(timeout=WAIT)  # 필터할 항목 추가 pills
    settle(page)
    page.get_by_role("combobox", name="주용도").click(timeout=WAIT)
    menu = page.locator('[data-testid="stMultiSelectDropdown"] [role="listbox"]')  # 사이드바 휠도 listbox라 펼침 목록만
    expect(menu).to_have_count(1, timeout=WAIT)
    menu.get_by_role("option").first.click(timeout=WAIT)
    expect(menu).to_have_count(0, timeout=5_000)  # 고르면 목록이 닫힌다
    expect(page.get_by_role("switch", name="해당 건물 빼기")).to_be_visible()
