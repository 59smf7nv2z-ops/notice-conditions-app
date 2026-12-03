"""E2E 공용 도우미: 다시 그리기 기다리기, 단계 이동, 게스트 시작, 지역 고르기, 서버 DB·대장 캐시 채우기."""

from __future__ import annotations

import json
from datetime import date

from playwright.sync_api import Locator, Page, expect

from core import building_api
from core.store import cache, db

WAIT = 30_000


def server_db(monkeypatch, data) -> None:
    """테스트 프로세스가 E2E 서버와 같은 DB 파일을 쓰게(캐시를 미리 채우거나 결과를 읽을 때)."""
    monkeypatch.setenv("APP_DB_PATH", str(data / "app.db"))
    db.migrate()


def settle(page: Page) -> None:
    """앱이 다시 그리기를 마칠 때까지(옛 요소에 붙는 data-stale 표시가 사라질 때까지) 기다린다."""
    page.wait_for_timeout(150)
    page.wait_for_function("() => !document.querySelector('[data-stale=true]')", timeout=WAIT)


def click(target: Locator) -> None:
    """다시 그리기를 마친 뒤 누른다(다시 그리는 중의 클릭은 사라진 옛 요소에 간다)."""
    settle(target.page)
    target.click(timeout=WAIT)
    settle(target.page)


def step(page: Page, name: str) -> None:
    """단계 표시줄 버튼. 전환 중에는 옛 단계 표시줄이 잠깐 남으므로 다 그린 뒤 누른다."""
    click(page.get_by_role("button", name=name, exact=True).last)


def open_work(page: Page) -> None:
    """로그인 뒤 허브에서 실무용으로."""
    click(page.get_by_role("button", name="실무용", exact=True))
    expect(page.get_by_role("button", name="1 지역·공고 조건")).to_be_visible(timeout=WAIT)


def switch(page: Page, name: str) -> None:
    """위쪽 용도 전환(처음 | 일반인용 | 실무용 | 저장된 작업)."""
    click(page.locator('[data-testid="stRadio"]').first.get_by_text(name, exact=True))


def start_guest(page: Page, url: str) -> None:
    page.goto(url)
    page.get_by_role("tab", name="게스트로 이용").click(timeout=WAIT)
    page.get_by_role("button", name="게스트로 시작").click()
    open_work(page)


def pick_region(page: Page, sido: str, gu: str) -> None:
    if page.get_by_role("listbox", name="도·특별시·광역시").count() == 0:  # '소규모 노후건축물 검색'은 누를 때마다 열고 닫는다
        page.get_by_role("button", name="소규모 노후건축물 검색").click()
    click(page.get_by_role("listbox", name="도·특별시·광역시").first.get_by_role("option", name=sido, exact=True))
    click(page.get_by_role("option", name=gu, exact=True).first)


def general_search(page: Page, sido: str, sgg: str) -> None:
    """위쪽 전환 → 일반인용 '내 지역 지원 사업 보기' → 시·도/시·군·구 → 지원 사업 찾기(웹 공고 검색은 여기에만 있다)."""
    switch(page, "일반인용")
    click(page.get_by_role("button", name="내 지역 지원 사업 보기"))
    for label, name in (("시·도", sido), ("시·군·구", sgg)):
        page.get_by_role("combobox", name=label).click(timeout=WAIT)
        page.keyboard.type(name)
        page.keyboard.press("Enter")
        settle(page)
    click(page.get_by_role("button", name="지원 사업 찾기"))


def seed_ledger(sgg: str, bjdong: str, items: list[dict]) -> None:
    """저장된 대장으로 넣어 '조회·판정'이 API를 부르지 않게. 올해 공고 검색 결과도 빈 것으로 넣는다."""
    df, missing = building_api.to_dataframe(items)
    cache.put("bldg_title", f"{sgg}:{bjdong}", json.dumps({"df": df.to_json(orient="split", force_ascii=False),
                                                         "missing_fields": missing, "warnings": []}, ensure_ascii=False))
    cache.put("hunt", f"{sgg}:{date.today().year}", json.dumps({"cands": [], "bojo": 0}))


def pick_dong(page: Page, name: str) -> None:
    """읍·면·동 칸에 이름을 쳐서 펼친 목록의 그 동을 누른다.

    휠을 막 고른 뒤에는 휠이 포커스를 잠깐 되가져가 펼친 목록이 닫힐 수 있다 → 목록이 열릴 때까지 다시 누른다.
    """
    box = page.get_by_role("combobox", name="읍·면·동(여러 개)")
    menu = page.locator('[data-testid="stMultiSelectDropdown"]')
    for _ in range(5):
        settle(page)
        box.click(timeout=WAIT)
        page.wait_for_timeout(300)
        if menu.count():
            break
    page.keyboard.type(name)
    menu.get_by_role("option", name=name, exact=True).first.click(timeout=WAIT)
    page.keyboard.press("Escape")
    settle(page)
    expect(page.locator("[data-testid=stMultiSelect]").first).to_contain_text(name, timeout=WAIT)


def run_judgement(page: Page) -> None:
    """처음 화면(조례 기준)에서 후보 건물 찾기 → 조회·판정(저장된 대장이라 API 0회)."""
    page.get_by_role("button", name="③ 후보 건물 찾기 →").click(timeout=WAIT)
    page.get_by_role("button", name="조회·판정").click(timeout=WAIT)
    expect(page.get_by_text("건축물대장 조회 0회")).to_be_visible(timeout=WAIT)
    settle(page)


def to_candidates(page: Page, app_server, monkeypatch) -> None:
    """종로구 청운동(가짜 대장 4건)을 조회·판정한 '2 후보 목록·지도'까지."""
    from tests.test_app_smoke import fake_items

    url, data = app_server
    server_db(monkeypatch, data)
    seed_ledger("11110", "10100", fake_items("10100"))
    page.set_viewport_size({"width": 1280, "height": 900})
    start_guest(page, url)
    pick_region(page, "서울특별시", "종로구")
    pick_dong(page, "청운동")
    run_judgement(page)
