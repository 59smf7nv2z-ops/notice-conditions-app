"""개편 구조 핵심 흐름(실제 브라우저, 기능만): 가입 → 허브 → 일반인 경로 1 → 저장 → 경로 2(지역 이어 받기) → 용도 전환 왕복 → 저장된 작업 불러오기.

모양·위치는 보지 않는다(UI 전면 개편 예정). 대장·공고 검색은 서버 DB 캐시를 채워 외부 API를 부르지 않는다. LLM은 샘플(mock).
"""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.helpers import WAIT, click, seed_ledger, server_db, switch
from tests.e2e.test_phase2 import signup
from tests.test_app_smoke import fake_items

pytestmark = pytest.mark.e2e


def test_general_paths_save_switch_and_load(app_server, page: Page, monkeypatch):
    url, data = app_server
    server_db(monkeypatch, data)
    seed_ledger("11110", "10100", fake_items("10100"))  # 청운동 1~4번지, 지원 사업 검색 결과는 비어 있음

    signup(page, url, "general01")
    click(page.get_by_role("button", name="일반인용", exact=True))
    click(page.get_by_role("button", name="내 건물 확인하기"))
    page.get_by_label("주소").fill("서울 종로구 청운동 1")
    click(page.get_by_role("button", name="확인", exact=True))
    expect(page.get_by_text("결과: 해당 가능")).to_be_visible(timeout=WAIT)  # 1980년 사용승인 → 조례 기준 해당
    click(page.get_by_role("button", name="이 결과 저장"))
    expect(page.get_by_text("저장했습니다")).to_be_visible(timeout=WAIT)

    click(page.get_by_role("button", name="이 지역 지원 사업 바로 보기 →"))
    expect(page.get_by_role("heading", name="내 지역 지원 사업 보기")).to_be_visible(timeout=WAIT)
    expect(page.get_by_role("combobox", name="시·군·구")).to_have_value("종로구")  # 지역을 이어 받았다
    click(page.get_by_role("button", name="지원 사업 찾기"))
    expect(page.get_by_text("지원 사업 공고를 찾지 못했습니다", exact=False)).to_be_visible(timeout=WAIT)

    switch(page, "실무용")  # 용도를 바꿨다 돌아와도 일반인용 화면·결과가 남아 있다
    expect(page.get_by_role("button", name="1 지역·공고 조건")).to_be_visible(timeout=WAIT)
    switch(page, "일반인용")
    expect(page.get_by_text("지원 사업 공고를 찾지 못했습니다", exact=False)).to_be_visible(timeout=WAIT)

    click(page.get_by_role("button", name="조례 기준 확인하기"))
    expect(page.get_by_label("주소")).to_have_value("서울 종로구 청운동 1", timeout=WAIT)  # 앞에서 넣은 주소가 그대로 있다

    switch(page, "저장된 작업")
    expect(page.get_by_text("일반인용 확인 결과 · 1건")).to_be_visible(timeout=WAIT)
    click(page.get_by_role("button", name="불러오기").first)
    expect(page.get_by_role("heading", name="저장한 확인 결과")).to_be_visible(timeout=WAIT)
    expect(page.get_by_text("결과: 해당 가능")).to_be_visible()


def test_guest_has_no_saved_works(app_server, page: Page):
    url, _ = app_server
    page.goto(url)
    page.get_by_role("tab", name="게스트로 이용").click(timeout=WAIT)
    page.get_by_role("button", name="게스트로 시작").click()
    expect(page.get_by_role("button", name="저장된 작업 불러오기")).to_be_disabled(timeout=WAIT)
    expect(page.locator('[data-testid="stRadio"]').first.get_by_text("저장된 작업", exact=True)).to_have_count(0)
