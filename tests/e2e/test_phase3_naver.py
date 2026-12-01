"""Phase 3 네이버 지도 E2E(결정 P3-G). 가짜 필지 3,000개를 그리는 시험 페이지(naver_harness.py)를 E2E_PORT(기본 8765)에 띄운다.

NCP '웹 서비스 URL'에 http://localhost:8765 가 등록돼 있어야 한다. 키가 없거나 인증이 실패하면 건너뛴다.
"""

import os
import subprocess
import sys
import time
import urllib.request

import pytest
from playwright.sync_api import Page

from app import naver_map
from tests.e2e.conftest import ROOT

pytestmark = pytest.mark.e2e
WAIT = 30_000


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    if not naver_map.key_id():
        pytest.skip("NAVER_MAP_KEY_ID 없음")
    port = int(os.environ.get("E2E_PORT") or 8765)
    log = open(tmp_path_factory.mktemp("naver") / "server.log", "w")  # noqa: SIM115
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "tests/e2e/naver_harness.py", "--server.port", str(port), "--server.headless", "true",
         "--browser.gatherUsageStats", "false"],
        cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
    )
    url = f"http://localhost:{port}"
    for _ in range(120):
        try:
            if urllib.request.urlopen(f"{url}/_stcore/health", timeout=1).status == 200:
                break
        except OSError:
            time.sleep(0.5)
    yield url
    proc.terminate()
    proc.wait(timeout=10)
    log.close()


def open_map(page: Page, url: str) -> float:
    """지도가 처음 그려질 때까지 걸린 초(컴포넌트가 나타난 뒤 거품이 보일 때까지). 인증 실패면 skip."""
    page.goto(url)
    page.wait_for_selector(".nm-wrap", timeout=WAIT)
    t0 = time.monotonic()
    page.wait_for_function(
        "() => document.querySelector('.nm-bubble') || window.__ncaNaverAuthFailed || !document.querySelector('.nm-msg').hidden",
        timeout=WAIT,
    )
    took = time.monotonic() - t0
    page.wait_for_timeout(2000)  # 인증 실패는 지도를 그린 뒤 비동기로 온다
    if page.evaluate("() => !!window.__ncaNaverAuthFailed || !document.querySelector('.nm-msg').hidden"):
        pytest.skip("네이버 지도 인증 실패: NCP 웹 서비스 URL에 " + url + " 등록 필요")
    return took


def test_many_pins_stay_responsive(page: Page, harness):
    assert open_map(page, harness) < 2.0
    assert page.locator(".nm-bubble").count() == 2  # 낮은 줌: 동 거품 두 개(3,000개 핀이 아님)


def test_naver_map_click_and_zoom(page: Page, harness):
    open_map(page, harness)
    assert page.evaluate("() => !!document.querySelector('.nm-wrap')._map")
    # 동 경계 클릭 → dong
    box = page.locator(".nm-map").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.82, box["y"] + box["height"] * 0.2)
    page.get_by_text("dong=11110102").wait_for(timeout=WAIT)
    # 거품 → 줌 16, 핀이 생기고 누르면 pick
    page.locator(".nm-bubble").first.click()
    page.wait_for_function("() => document.querySelector('.nm-wrap')._map.getZoom() >= 16 && document.querySelector('.nm-wrap')._markers.size > 0",
                           timeout=WAIT)
    assert page.locator(".nm-bubble").count() == 0
    page.locator(".nm-map svg[role=img]").first.click(force=True)  # 핀이 겹치면 맨 위 핀이 눌린다(어느 핀이든 pick)
    page.get_by_text("pick=p").wait_for(timeout=WAIT)


def test_switching_region_replaces_all_boundaries(page: Page, harness):
    open_map(page, harness + "/?n=50")
    count = "() => document.querySelector('.nm-wrap')._map.data.getAllFeature().length"
    assert page.evaluate(count) == 3  # 시군구 1 + 동 2
    page.get_by_role("button", name="다른 시군구로 바꾸기").click()
    page.wait_for_function(count + " === 2", timeout=WAIT)  # 옛 경계 3개가 모두 지워지고 새 경계 2개만
