"""검색 출처(네이버·보조금 포털) 연결 진단. 실패를 종류별로 나눠 화면·로그에 남긴다(키·검색어는 넣지 않는다).

해외 접속 차단 판별: 같은 검색에서 네이버는 정상인데 보조금 포털만 시간 초과·연결 거부·403이면,
국내 사이트가 해외 접속을 막는 것으로 본다(Streamlit Cloud처럼 서버가 해외에 있을 때 흔함).
"""

from __future__ import annotations

from dataclasses import dataclass

import requests

KIND_TEXT = {
    "ok": "정상",
    "dns": "주소(DNS)를 찾지 못함",
    "timeout": "응답 시간 초과",
    "refused": "연결 거부·끊김",
    "tls": "보안 연결(TLS) 실패",
    "http_403": "접근 거부(HTTP 403)",
    "http_4xx": "요청 오류(HTTP 4xx)",
    "http_5xx": "서버 오류(HTTP 5xx)",
    "error_page": "오류 화면 응답",
}
SOURCE_NAME = {"naver": "네이버 검색 API", "bojo": "보조금통합포털"}
BLOCK_KINDS = {"timeout", "refused", "http_403"}
DNS_HINTS = ("name or service not known", "nodename nor servname", "getaddrinfo", "name resolution", "failed to resolve")


@dataclass(frozen=True)
class Diagnosis:
    source: str  # 'naver' | 'bojo'
    ok: bool
    kind: str
    detail: str  # 화면용 한국어(키·검색어 없음)
    ms: int


def classify(source: str, exc: Exception | None = None, response: requests.Response | None = None, ms: int = 0) -> Diagnosis:
    if exc is not None:
        if isinstance(exc, requests.exceptions.SSLError):  # SSLError는 ConnectionError의 하위라 먼저
            kind = "tls"
        elif isinstance(exc, requests.Timeout):  # ConnectTimeout도 ConnectionError의 하위라 먼저
            kind = "timeout"
        elif isinstance(exc, requests.ConnectionError) and any(h in str(exc).lower() for h in DNS_HINTS):
            kind = "dns"
        else:
            kind = "refused"
    elif response is not None:
        s = response.status_code
        if s == 403:
            kind = "http_403"
        elif 400 <= s < 500:
            kind = "http_4xx"
        elif s >= 500:
            kind = "http_5xx"
        elif "시스템오류" in (response.text or "")[:2000]:
            kind = "error_page"
        else:
            kind = "ok"
    else:
        kind = "refused"
    return Diagnosis(source, kind == "ok", kind, KIND_TEXT[kind] + (f" ({ms:,}ms)" if ms else ""), ms)


def overseas_block_likely(diags: list[Diagnosis]) -> bool:
    bojo_blocked = any(d.source == "bojo" and not d.ok and d.kind in BLOCK_KINDS for d in diags)
    naver_ok = any(d.source == "naver" and d.ok for d in diags)
    return bojo_blocked and naver_ok
