"""실제 브라우저 E2E: 임시 데이터 폴더로 Streamlit 서버를 띄운다(LLM은 샘플 모드). 실행: pytest -m e2e tests/e2e"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def app_server(tmp_path_factory):
    """(주소, 데이터 폴더). 서버 하나를 테스트 전체가 같이 쓴다."""
    data = tmp_path_factory.mktemp("e2e-data")
    (data / "notices").mkdir()
    port = _free_port()
    env = os.environ | {
        "APP_DATA_DIR": str(data), "APP_DB_PATH": str(data / "app.db"), "APP_CACHE_DIR": str(data / "cache"),
        "APP_NOTICES_DIR": str(data / "notices"),
        "BUILDING_CACHE_DB": str(data / "building_cache.db"),  # 로컬에 쌓인 단건 조회 캐시(실주소)를 읽지 않게
        "LLM_PROVIDER": "mock", "APP_SECRET": "e2e-secret", "APP_ID": "", "APP_PASSWORD": "",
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
    yield url, data
    proc.terminate()
    proc.wait(timeout=10)
    log.close()
