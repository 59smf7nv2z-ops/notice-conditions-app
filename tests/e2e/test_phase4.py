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


def test_report_from_uploaded_docx(app_server, page: Page, monkeypatch, tmp_path):
    from core import doc_parse
    from tests.test_doc_parse import docx_bytes

    to_candidates(page, app_server, monkeypatch)
    page.get_by_role("button", name="상급자 보고서").click(timeout=WAIT)
    settle(page)
    page.get_by_role("tab", name="보고서 틀로 만들기").click(timeout=WAIT)
    tpl = tmp_path / "틀.docx"
    tpl.write_bytes(docx_bytes())
    page.locator("[data-testid=stFileUploaderDropzoneInput]").last.set_input_files(str(tpl))
    expect(page.get_by_text("표 1개", exact=False)).to_be_visible(timeout=WAIT)
    page.get_by_role("button", name="AI로 보고서 쓰기").click(timeout=WAIT)  # E2E 서버는 샘플(mock) LLM
    settle(page)
    with page.expect_download(timeout=WAIT) as dl:
        page.get_by_role("button", name="보고서 내려받기 (Word)").click(timeout=WAIT)
    got = doc_parse.parse("결과.docx", dl.value.path().read_bytes())
    table = next(b for b in got.blocks if b.kind == "table")
    assert [len(r) for r in table.rows] == [3, 3, 3]
    assert any(b.kind == "para" and b.text.startswith("[샘플]") for b in got.blocks)
