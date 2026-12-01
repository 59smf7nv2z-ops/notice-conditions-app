"""검색 출처 연결 진단(core/source_check.py): 실패 종류 분류, 해외 접속 차단 판별, 로그."""

import logging
from datetime import date

import pytest
import requests
import responses

from core import notice_hunter as nh
from core import source_check as sc

URL = "https://www.bojo.go.kr/x"


def _resp(status: int, body: str = "") -> requests.Response:
    r = requests.Response()
    r.status_code, r._content = status, body.encode()
    return r


@pytest.mark.parametrize("exc, kind", [
    (requests.ConnectTimeout("timed out"), "timeout"),
    (requests.ReadTimeout("read timed out"), "timeout"),
    (requests.ConnectionError("[Errno 8] nodename nor servname provided, or not known"), "dns"),
    (requests.ConnectionError("Failed to resolve 'www.bojo.go.kr'"), "dns"),
    (requests.ConnectionError("[Errno 61] Connection refused"), "refused"),
    (requests.exceptions.SSLError("certificate verify failed"), "tls"),
])
def test_classify_exceptions(exc, kind):
    d = sc.classify("bojo", exc=exc, ms=120)
    assert (d.ok, d.kind) == (False, kind) and d.detail


@pytest.mark.parametrize("status, body, kind, ok", [
    (200, "<li>ok</li>", "ok", True),
    (403, "Forbidden", "http_403", False),
    (404, "", "http_4xx", False),
    (502, "", "http_5xx", False),
    (200, "<title>시스템오류</title>", "error_page", False),
])
def test_classify_responses(status, body, kind, ok):
    d = sc.classify("bojo", response=_resp(status, body), ms=50)
    assert (d.kind, d.ok) == (kind, ok)


def test_overseas_block_heuristic():
    bad = sc.Diagnosis("bojo", False, "timeout", "", 10000)
    good_naver = sc.Diagnosis("naver", True, "ok", "", 200)
    bad_naver = sc.Diagnosis("naver", False, "timeout", "", 10000)
    assert sc.overseas_block_likely([good_naver, bad]) is True
    assert sc.overseas_block_likely([bad_naver, bad]) is False  # 인터넷 자체 문제
    assert sc.overseas_block_likely([good_naver, sc.Diagnosis("bojo", True, "ok", "", 300)]) is False


def test_hunt_carries_diagnostics_and_logs(monkeypatch, caplog):
    monkeypatch.setattr(nh, "load_notices", lambda: [])
    monkeypatch.setattr(nh, "search_candidates", lambda *a, **k: ([], 3))
    monkeypatch.setattr(nh.time, "sleep", lambda s: None)
    with responses.RequestsMock() as rs, caplog.at_level(logging.WARNING, logger="core.notice_hunter"):
        rs.post(f"{nh.BOJO}/loadBsnsDetailLab.do", body=requests.ConnectTimeout("timed out"))
        res = nh.hunt("11110", "서울특별시 종로구", date(2026, 12, 1), has_ordinance=True, refresh=True)
    bojo = [d for d in res.diagnostics if d.source == "bojo"]
    assert bojo and bojo[-1].kind == "timeout" and not bojo[-1].ok
    assert "kind=timeout" in caplog.text and "serviceKey" not in caplog.text and "query=" not in caplog.text


def test_panel_shows_connection_state_and_block_hint(monkeypatch):
    from tests.test_app_smoke import fakes, open_home  # noqa: F401

    diags = [sc.Diagnosis("naver", True, "ok", "정상 (210ms)", 210), sc.Diagnosis("bojo", False, "timeout", "응답 시간 초과 (10,000ms)", 10000)]
    res = nh.HuntResult("none", message="보조금통합포털 검색에 실패했습니다(보조금통합포털 응답 시간 초과).", diagnostics=diags)
    monkeypatch.setattr(nh, "hunt", lambda *a, **k: res)
    at = open_home()
    at.session_state["region"] = {"sgg": "11110", "all": True, "dongs": [], "v": 9}
    at.run()
    at.button(key="home-search").click().run()
    text = " ".join(m.value for m in at.markdown)
    assert "✓ 네이버 검색 API: 정상" in text and "✗ 보조금통합포털: 응답 시간 초과" in text
    assert any("해외 접속을 막는 것으로" in w.value for w in at.warning)
