"""Phase 1 실제 브라우저 검증: 회원가입·동의·로그인(관할 없음), 게스트 카운터, 휠 선택기와 단계 왕복.

대장·공고 검색은 서버 DB 캐시를 미리 채워 외부 API를 부르지 않는다. 게스트 카운터 테스트만 실제 공고 검색(네이버·보조금 포털)을 부른다.
"""

import json
import sqlite3
from datetime import date

import pytest
from playwright.sync_api import Page, expect

from core import building_api
from core.store import cache, db
from tests.test_app_smoke import fake_items

pytestmark = pytest.mark.e2e
WAIT = 30_000


def server_db(monkeypatch, data):
    monkeypatch.setenv("APP_DB_PATH", str(data / "app.db"))
    db.migrate()


def settle(page: Page) -> None:
    """앱이 다시 그리기를 마칠 때까지(옛 요소에 붙는 data-stale 표시가 사라질 때까지) 기다린다."""
    page.wait_for_timeout(150)
    page.wait_for_function("() => !document.querySelector('[data-stale=true]')", timeout=WAIT)


def step(page: Page, name: str) -> None:
    """단계 표시줄 버튼. 전환 중에는 옛 단계 표시줄이 잠깐 남으므로 다 그린 뒤 누른다."""
    settle(page)
    page.get_by_role("button", name=name, exact=True).last.click(timeout=WAIT)
    settle(page)


def start_guest(page: Page, url: str) -> None:
    page.goto(url)
    page.get_by_role("tab", name="게스트로 이용").click(timeout=WAIT)
    page.get_by_role("button", name="게스트로 시작").click()
    expect(page.get_by_role("button", name="1 지역·공고 조건")).to_be_visible(timeout=WAIT)


def pick_region(page: Page, sido: str, gu: str) -> None:
    page.get_by_text("지역 선택").first.click()
    page.get_by_role("listbox", name="도·특별시·광역시").get_by_role("option", name=sido, exact=True).click()
    page.get_by_role("option", name=gu, exact=True).first.click(timeout=WAIT)


def test_signup_consent_login(app_server, page: Page):
    url, _ = app_server
    page.goto(url)
    page.get_by_role("tab", name="회원가입").click(timeout=WAIT)
    expect(page.get_by_text("관할")).to_have_count(0)  # 로그인 화면에 관할 지자체 선택이 없다
    page.get_by_label("ID").last.fill("e2euser")
    page.get_by_label("비밀번호(8자 이상)").fill("pw123456")
    page.get_by_label("비밀번호 확인").fill("pw123456")
    page.get_by_text("개인정보 수집·이용 동의(필수)에 동의합니다").click()
    page.get_by_role("button", name="가입하기").click()
    expect(page.get_by_text("필수 약관에 동의해야 합니다")).to_be_visible(timeout=WAIT)
    page.get_by_text("서비스 이용 수칙 동의(필수, 외부 LLM 전송 고지 포함)에 동의합니다").click()
    page.get_by_role("button", name="가입하기").click()
    expect(page.get_by_role("button", name="1 지역·공고 조건")).to_be_visible(timeout=WAIT)
    expect(page.get_by_text("사용자: e2euser 님")).to_be_visible()

    page.get_by_role("button", name="로그아웃").click()
    page.get_by_label("ID").first.fill("e2euser", timeout=WAIT)
    page.get_by_label("비밀번호", exact=True).first.fill("pw123456")
    page.get_by_role("button", name="로그인", exact=True).click()
    expect(page.get_by_text("사용자: e2euser 님")).to_be_visible(timeout=WAIT)


def test_guest_counter_recorded(app_server, page: Page, monkeypatch):
    url, data = app_server
    start_guest(page, url)
    pick_region(page, "세종특별자치시", "세종특별자치시")
    page.get_by_role("button", name="공고·조례 검색").click(timeout=WAIT)
    expect(page.get_by_text("공고 검색").first).to_be_visible(timeout=WAIT)
    page.wait_for_timeout(1000)
    with sqlite3.connect(data / "app.db") as conn:
        guests = conn.execute("SELECT guest_id, ip_hash FROM guests").fetchall()
        used = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM usage_daily WHERE subject LIKE 'guest:%' AND kind = 'search_api'").fetchone()[0]
    assert guests and all("." not in ip and ":" not in ip for _, ip in guests)  # IP 원문 없음
    assert used >= 1


def test_wheel_picker_and_step_roundtrip(app_server, page: Page, monkeypatch):
    url, data = app_server
    server_db(monkeypatch, data)
    df, missing = building_api.to_dataframe(fake_items("10100"))
    cache.put("bldg_title", "11110:10100", json.dumps({"df": df.to_json(orient="split", force_ascii=False),
                                                       "missing_fields": missing, "warnings": []}, ensure_ascii=False))
    cache.put("hunt", f"11110:{date.today().year}", json.dumps({"cands": [], "bojo": 0}))

    start_guest(page, url)
    pick_region(page, "서울특별시", "종로구")
    dongs = page.get_by_role("combobox", name="읍·면·동(여러 개)")
    dongs.click()
    page.keyboard.type("청운동")
    page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="공고·조례 검색").click()
    page.get_by_role("button", name="③ 후보 건물 찾기 →").click(timeout=WAIT)
    page.get_by_role("button", name="조회·판정").click(timeout=WAIT)
    expect(page.get_by_text("건축물대장 조회 0회")).to_be_visible(timeout=WAIT)  # 저장된 대장 → API 0회

    step(page, "3 안내문")
    expect(page.get_by_label("번호로 고르기")).to_be_visible(timeout=WAIT)
    page.get_by_label("번호로 고르기").fill("2")
    page.get_by_label("번호로 고르기").press("Enter")
    expect(page.get_by_text("선택 1건").first).to_be_visible(timeout=WAIT)

    # 단계 버튼은 화면이 다 바뀐 뒤 누른다(다시 그리는 중에 누른 클릭은 사라진 옛 버튼에 간다)
    step(page, "1 지역·공고 조건")
    expect(page.get_by_text("지역 선택").first).to_be_visible(timeout=WAIT)
    step(page, "2 후보 목록·지도")
    expect(page.get_by_role("button", name="조회·판정")).to_be_visible(timeout=WAIT)
    step(page, "3 안내문")
    expect(page.get_by_label("번호로 고르기")).to_have_value("2", timeout=WAIT)
    expect(page.get_by_text("선택 1건").first).to_be_visible()
