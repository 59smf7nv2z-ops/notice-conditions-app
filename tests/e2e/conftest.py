"""실제 브라우저 E2E: 임시 데이터 폴더로 Streamlit 서버를 띄운다(LLM은 샘플 모드). 실행: pytest -m e2e tests/e2e

- app_server: 빈 포트, 테스트 세션 전체가 같이 쓴다.
- journey_server: E2E_PORT(기본 8765, NCP 웹 서비스 URL에 등록한 주소). 전 구간 흐름(test_journey.py)이 모듈 범위로 쓴다.
  네이버 시험 페이지(test_phase3_naver.py)도 같은 포트를 모듈 범위로 쓰므로 병렬 실행(-n)은 하지 않는다.
"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[2]
# 전체 E2E를 한꺼번에 돌리면 서버가 느려 기본 5초 기다림으로는 가끔 모자란다 → 모든 expect 기본 30초
expect.set_options(timeout=30_000)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _port_busy(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def _serve(data: Path, port: int):
    """임시 데이터 폴더로 앱을 띄운다. 키는 .env에서 서버가 직접 읽는다(테스트 출력에 남기지 않음)."""
    (data / "notices").mkdir(exist_ok=True)
    env = os.environ | {
        "APP_DATA_DIR": str(data), "APP_DB_PATH": str(data / "app.db"), "APP_CACHE_DIR": str(data / "cache"),
        "APP_NOTICES_DIR": str(data / "notices"), "LLM_USAGE_LOG": str(data / "llm_usage.csv"),
        "LLM_PROVIDER": "mock", "APP_SECRET": "e2e-secret", "APP_ID": "", "APP_PASSWORD": "",
        # .env의 실제 DATABASE_URL은 쓰지 않는다. 시험용 빈 PostgreSQL로 돌리려면 E2E_DATABASE_URL
        "DATABASE_URL": os.environ.get("E2E_DATABASE_URL", ""),
        "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false",
    }
    log = open(data / "server.log", "w")  # noqa: SIM115 - 서버가 끝날 때까지 연다
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app/main.py", "--server.port", str(port), "--server.headless", "true"],
        cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    url = f"http://localhost:{port}"
    for _ in range(120):
        try:
            if urllib.request.urlopen(f"{url}/_stcore/health", timeout=1).status == 200:
                break
        except OSError:
            time.sleep(0.5)
    else:
        proc.terminate()
        raise RuntimeError("Streamlit 서버가 켜지지 않았습니다: " + (data / "server.log").read_text()[-2000:])
    return proc, log, url


def _stop(proc, log) -> None:
    proc.terminate()
    proc.wait(timeout=10)
    log.close()


@pytest.fixture(scope="session")
def app_server(tmp_path_factory):
    """(주소, 데이터 폴더). 서버 하나를 테스트 전체가 같이 쓴다."""
    data = tmp_path_factory.mktemp("e2e-data")
    proc, log, url = _serve(data, _free_port())
    yield url, data
    _stop(proc, log)


@pytest.fixture(scope="module")
def journey_server(tmp_path_factory):
    """(주소, 데이터 폴더). 네이버 지도가 인증되는 등록 포트(E2E_PORT)로 띄운다."""
    port = int(os.environ.get("E2E_PORT") or 8765)
    if _port_busy(port):
        pytest.fail(f"{port} 포트를 이미 쓰고 있습니다. 네이버 시험 페이지나 다른 앱을 끄고 다시 실행하세요.")
    data = tmp_path_factory.mktemp("journey-data")
    proc, log, url = _serve(data, port)
    yield url, data
    _stop(proc, log)


@pytest.fixture(scope="module")
def journey_page(browser):
    """흐름 전체가 쓰는 한 페이지(단계 사이에 로그인·조회 결과가 남게)."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page = ctx.new_page()
    yield page
    ctx.close()


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    """각 테스트의 결과를 item.rep_call 등에 붙인다(흐름 테스트가 앞 단계 실패를 보고 뒤 단계를 건너뛰게)."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
