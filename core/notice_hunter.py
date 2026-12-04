"""공고 자동 탐색 (단계 7-1, 후순위).

순서: data/notices의 검수된 공고 → 네이버 검색(뉴스 + 웹문서) + 보조금통합포털 지방보조사업 → 없으면 조례 기준 판정 + 수동 업로드 안내.

- 검색 결과는 후보 링크 목록(제목, 출처, 날짜)으로만 보여 준다. 사용자가 고른 링크만 본문을 가져와 단계 6 분류·추출로 넘긴다.
- 자동 추출 결과는 검수 없이 저장하지 않는다(reviewed=False).
- 뉴스·보도자료 출처는 source_type=NEWS/PRESS_RELEASE로 표시하고 '원문 공고 확인 필요' 경고.
- robots.txt와 접근 제한을 존중한다. 첨부파일(HWP/PDF)은 링크만 보여 주고 사용자가 내려받아 업로드한다.

네이버 검색 API 설정
- 키를 발급받은 곳에 따라 엔드포인트·인증 헤더가 다르다 → NAVER_API_STYLE=developers | hub
- developers(네이버 개발자센터): 아래 NAVER_DEVELOPERS 값. ※ 공식 문서를 자동으로 읽지 못해(접근 차단)
  알려진 형식으로 넣었다. 실제 키로 응답을 확인하기 전까지 '확인 필요'.
- hub(NAVER API HUB): 사용자가 준 공식 가이드 PDF('뉴스 검색 결과 조회', 2026-11-15)로 확인한 값.
  GET https://naverapihub.apigw.ntruss.com/search/v1/news, 헤더 X-NCP-APIGW-API-KEY-ID / X-NCP-APIGW-API-KEY,
  파라미터 query, display(1~100), start(1~1000), sort(sim|date), format(json|xml). 응답 items: title, originallink,
  link, description(<b> 강조), pubDate. 오류 SE01~SE06(400), SE05(404), SE99(500).
  웹문서는 같은 경로의 /search/v1/webkr (2026-11-19 실제 키로 확인: news·webkr·blog·cafearticle 200, web·doc 404).
  응답 items: title, link, description(날짜 없음). NAVER_HUB_WEB_URL로 바꿀 수 있다.
- 하루 호출 한도 25,000회(가이드 기준, 검색 API 공통). 한 번 찾기에 3회(웹문서 2 + 뉴스 1).
"""

from __future__ import annotations

import html
import json
import logging
import os
import re
import time
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from datetime import date
from functools import lru_cache
from email.utils import parsedate_to_datetime
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from dotenv import load_dotenv

from core import regions, source_check
from core.conditions import NoticeConditions
from core.llm.base import LLMProvider, Part
from core.notices import load_notices, notices_for
from core.store import cache as api_cache
from core.store import usage

USER_AGENT = "notice-conditions-bot/0.1 (+municipal building safety tool)"
log = logging.getLogger(__name__)
_diags: ContextVar[list | None] = ContextVar("hunt_diagnostics", default=None)  # 이번 검색의 연결 진단(hunt가 연다)


def _diagnose(source: str, t0: float, exc: Exception | None = None, response: requests.Response | None = None) -> None:
    """요청 하나의 결과를 이번 검색 진단에 더하고, 실패면 로그에 남긴다(주소의 검색어·키는 남기지 않는다)."""
    d = source_check.classify(source, exc=exc, response=response, ms=int((time.perf_counter() - t0) * 1000))
    bucket = _diags.get()
    if bucket is not None:
        bucket.append(d)
    if not d.ok:
        log.warning("source=%s kind=%s ms=%d", d.source, d.kind, d.ms)


SOURCES = ("네이버 검색 API(웹문서·뉴스)", "보조금통합포털 지방보조사업")  # 화면에 적는 공고 검색 출처(실제로 부르는 것만)
TIMEOUT = 15
MAX_PAGE_BYTES = 3 * 1024 * 1024
DAILY_LIMIT = 25_000
ATTACHMENT_RE = re.compile(r"\.(hwpx?|pdf|zip|docx?|xlsx?)(\?|$)", re.I)
NEWS_HOST_HINT = ("news", "press", "media", "yna.co.kr", "newsis", "news1")

# 네이버 개발자센터 검색 API (확인 필요: 공식 문서 미확인, 실제 응답으로 검증할 것)
NAVER_DEVELOPERS = {
    "news_url": "https://openapi.naver.com/v1/search/news.json",
    "web_url": "https://openapi.naver.com/v1/search/webkr.json",
    "id_header": "X-Naver-Client-Id",
    "secret_header": "X-Naver-Client-Secret",
    "extra_params": {},
}

# NAVER API HUB 검색 (뉴스: 공식 가이드 PDF, 웹문서 webkr: 실제 호출로 확인)
NAVER_HUB = {
    "news_url": "https://naverapihub.apigw.ntruss.com/search/v1/news",
    "web_url": "https://naverapihub.apigw.ntruss.com/search/v1/webkr",  # 2026-11-19 실제 키로 응답 확인
    "id_header": "X-NCP-APIGW-API-KEY-ID",
    "secret_header": "X-NCP-APIGW-API-KEY",
    "extra_params": {"format": "json"},
}


class HunterError(RuntimeError):
    pass


class NotConfigured(HunterError):
    """키나 엔드포인트 설정이 없다."""


@dataclass
class Candidate:
    title: str
    url: str
    source: str  # 도메인
    date: str  # YYYY-MM-DD 또는 ""
    kind: str  # news | web
    snippet: str = ""
    score: int = 0  # 관련도(score_candidates)
    year: int | None = None  # 글의 연도(날짜·제목·주소에서)
    body: str = ""  # 본문을 이미 받은 후보(보조금 포털 상세). 있으면 주소를 열지 않는다
    region_codes: list[str] = field(default_factory=list)  # 적용 시군구를 이미 아는 후보(보조금 포털). AI가 읽은 지역 대신 쓴다
    scope: str = "sigungu"  # 'sigungu' | 'sido'(시·군·구 공고가 없어 시·도 단위로 넓혀 찾은 글)

    @property
    def source_type(self) -> str:
        if self.kind == "news":
            return "NEWS"
        if any(h in self.source for h in NEWS_HOST_HINT):
            return "PRESS_RELEASE"
        return "OFFICIAL_NOTICE"


@dataclass
class HuntResult:
    stage: str  # reviewed | search | none
    notices: list[NoticeConditions] = field(default_factory=list)
    candidates: list[Candidate] = field(default_factory=list)
    message: str = ""
    calls: int = 0
    auto: "AutoExtract | None" = None
    diagnostics: list = field(default_factory=list)  # source_check.Diagnosis, 출처마다 마지막 결과(저장된 검색 결과면 비어 있음)
    followup_message: str = ""  # 읽은 공고가 모두 마감이라 '추가 모집'을 더 찾았을 때의 안내


# ---------------------------------------------------------------- 네이버 검색


def _clean(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def naver_config() -> dict:
    load_dotenv()
    style = (os.environ.get("NAVER_API_STYLE") or "developers").strip().lower()
    cid = (os.environ.get("NAVER_CLIENT_ID") or "").strip()
    secret = (os.environ.get("NAVER_CLIENT_SECRET") or "").strip()
    if style == "hub":
        cfg = dict(NAVER_HUB)
        for key in ("news_url", "web_url", "id_header", "secret_header"):  # 가이드가 바뀌면 .env로 덮어쓴다
            override = (os.environ.get(f"NAVER_HUB_{key.upper()}") or "").strip()
            if override:
                cfg[key] = override
    elif style == "developers":
        cfg = dict(NAVER_DEVELOPERS)
    else:
        raise NotConfigured(f"NAVER_API_STYLE은 developers 또는 hub: {style}")
    missing = [n for n, v in (("NAVER_CLIENT_ID", cid), ("NAVER_CLIENT_SECRET", secret)) if not v]
    if missing:
        raise NotConfigured(f".env에 {', '.join(missing)}가 비어 있습니다(Client ID와 Client Secret 둘 다 필요).")
    cfg.update(style=style, id=cid, secret=secret)
    return cfg


def _naver_date(item: dict) -> str:
    raw = item.get("pubDate") or item.get("postdate") or ""
    if re.fullmatch(r"\d{8}", raw):
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
    try:
        return parsedate_to_datetime(raw).date().isoformat()
    except (TypeError, ValueError):
        return ""


def parse_naver(payload: dict, kind: str) -> list[Candidate]:
    out = []
    for it in payload.get("items") or []:
        url = it.get("originallink") or it.get("link") or ""
        if not url.startswith("http"):
            continue
        out.append(
            Candidate(
                title=_clean(it.get("title", "")),
                url=url,
                source=urlparse(url).netloc,
                date=_naver_date(it),
                kind=kind,
                snippet=_clean(it.get("description", ""))[:200],
            )
        )
    return out


# ---------------------------------------------------------------- 검색어·관련도

SIDO_SHORT = {
    "충청북도": "충북", "충청남도": "충남", "전라북도": "전북", "전북특별자치도": "전북", "전라남도": "전남",
    "경상북도": "경북", "경상남도": "경남", "전남광주통합특별시": "광주",
}


@dataclass(frozen=True)
class SearchTarget:
    query_name: str  # 검색어에 넣는 이름: '대전 중구'(같은 이름이 여러 곳), '수원시'(일반구는 시 단위로 공고)
    term: str  # 제목·요약에 있어야 하는 지역 말: '중구', '수원'
    qualifier: str = ""  # 같은 이름이 여러 곳이면 함께 있어야 하는 시·도 약칭: '대전'


def _short_sido(sido: str) -> str:
    return SIDO_SHORT.get(sido, sido[:2])


@lru_cache(maxsize=1)
def _name_counts() -> dict[str, int]:
    """시·군·구(일반구를 둔 시는 시) 이름이 전국에 몇 번 나오는지. '중구' 7, '고성군' 2 …"""
    seen: dict[str, set[str]] = {}
    for sido in regions.list_sido():
        for _, name in regions.list_sigungu(sido):
            seen.setdefault(name.split(" ")[0], set()).add(sido)
    return {k: len(v) for k, v in seen.items()}


def search_target(region: str) -> SearchTarget:
    """시군구코드(5자리) 또는 '대전광역시 중구' 같은 이름 → 검색어용 지역 이름."""
    full = (regions.name_of(region) if re.fullmatch(r"\d{5}", region) else region) or region
    toks = full.split()
    short = _short_sido(toks[0])
    if len(toks) == 1:  # 세종처럼 시·도 단위
        return SearchTarget(short, short)
    name = toks[1]  # '경기도 수원시 장안구' → 수원시(소규모 노후건축물 점검은 시 건축안전센터가 공고)
    term = name[:-1] if len(name) >= 3 and name[-1] in "시군구" else name
    if _name_counts().get(name, 1) > 1:
        return SearchTarget(f"{short} {name}", term, short)
    return SearchTarget(name, term)


def queries_for(target: SearchTarget, today: date) -> list[tuple[str, str, dict]]:
    """(검색 종류, 검색어, 추가 파라미터). 웹문서는 구청·시청 게시판 공고를, 뉴스는 보도된 모집 소식을 찾는다.

    공고 제목에 흔한 말: '소규모 노후 건축물 (무료) 안전점검 신청 안내·모집 공고'. 연도를 넣은 검색어로 올해 공고를 앞으로 끌어온다.
    블로그·카페는 광고가 대부분이라 쓰지 않는다.
    """
    n = target.query_name
    return [
        ("web", f"{n} 소규모 노후건축물 안전점검 신청", {}),
        ("web", f"{today.year}년 {n} 소규모 노후 건축물 안전점검 공고", {}),
        ("news", f"{n} 노후 건축물 무료 안전점검 신청", {"sort": "sim"}),
    ]


def sido_target(region: str) -> SearchTarget:
    """시·도 단위로 넓혀 찾을 때의 지역 이름('부산'). 제목·요약에 이 이름이 있어야 한다."""
    full = (regions.name_of(region) if re.fullmatch(r"\d{5}", region) else region) or region
    short = _short_sido(full.split()[0])
    return SearchTarget(short, short)


def queries_for_sido(target: SearchTarget, today: date) -> list[tuple[str, str, dict]]:
    """시·군·구 공고가 없을 때 한 번만(웹문서 1회)."""
    return [("web", f"{target.query_name} 소규모 노후건축물 안전점검 {today.year}", {})]


def prev_year(c: Candidate, today: date) -> bool:
    """전년도 글(참고용 배지)."""
    return c.year == today.year - 1


RELEVANT_RE = re.compile(r"노후\s*(건축물|건물)|소규모\s*건축물|건축물\s*(무료\s*)?안전\s*점검")
NOISE_RE = re.compile(r"점검기관|점검단|후보자|매뉴얼|관리자\s*교육|간판|승강기|교량|재건축|재개발|정비사업|빈집|모아타운|어린이|놀이시설|결재|조례|자치법규|회의록|의회")
APPLY_RE = re.compile(r"신청|모집|접수|공고|안내")
DONE_RE = re.compile(r"완료|마쳐|마무리|결과|성료|계획")
# 여러 기관이 함께 쓰는 관공서 사이트: 한 글에 지역 이름이 있어도 사이트 전체를 그 지역 것으로 보지 않는다
SHARED_HOSTS = ("opengov.", "news.seoul.go.kr", "elis.go.kr", "law.go.kr", "molit.go.kr", "korea.kr", "epeople.go.kr", "kira.or.kr")
LOCAL_GOV_HOST_RE = re.compile(r"\.go\.kr$|\.(seoul|busan|daegu|incheon|gwangju|daejeon|ulsan)\.kr$")
FILE_URL_RE = re.compile(r"filedown|fileDownload|download\.|FileDown|DWN\.jsp", re.I)
AUTO_MIN_SCORE = 5  # 자동 추출 기준: 올해 글(또는 작년 관공서 공고) 이상
CACHE_DAYS = 7  # 공고 검색·추출 결과를 지자체 공용으로 쓰는 기간(지나면 다시 찾는다. '다시 검색'은 언제든)
SHARED_STATUSES = ("used", "other_type", "region_mismatch")  # LLM이 읽은 결과만 공용 저장(연결 실패 등은 다시 시도)
AUTO_MAX_SOURCES = 3  # 자동으로 합치는 글 수(글마다 LLM 1회)


def _year_of(c: Candidate) -> int | None:
    if c.date:
        return int(c.date[:4])
    for pat, text in ((r"(20\d\d)\s*년", c.title), (r"(?<!\d)(20\d\d)[01]\d[0-3]\d", c.url), (r"(20\d\d)\s*[.년]", c.snippet)):
        m = re.search(pat, text)
        if m:
            return int(m.group(1))
    return None


def _official(host: str) -> bool:
    """지자체·관공서 사이트(구청 사이트는 seogu.gwangju.kr처럼 go.kr이 아닌 곳도 있다)."""
    return bool(LOCAL_GOV_HOST_RE.search(host))


_CHO = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "", "j", "jj", "ch", "k", "t", "p", "h"]
_JUNG = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae", "oe", "yo", "u", "wo", "we", "wi", "yu", "eu", "ui", "i"]
_JONG = ["", "k", "k", "k", "n", "n", "n", "t", "l", "k", "m", "l", "l", "l", "p", "l", "m", "p", "p", "t", "t", "ng", "t", "t", "k", "t", "p", "t"]


def romanize(text: str) -> str:
    """한글 → 로마자(국어의 로마자 표기법, 단순화). 지자체 사이트 주소 비교용: 종로→jongno, 중구→junggu, 고성→goseong."""
    out = []
    syl = [ord(ch) - 0xAC00 for ch in text if 0 <= ord(ch) - 0xAC00 < 11172]
    for i, v in enumerate(syl):
        cho, jung, jong = v // 588, (v % 588) // 28, v % 28
        c = _CHO[cho]
        if i > 0 and cho == 5:  # ㄹ 앞 받침에 따른 소리: ㅇ·ㅁ·ㄱ·ㅂ 뒤 n, ㄴ·ㄹ 뒤 l
            prev = syl[i - 1] % 28
            c = "n" if prev in (21, 16, 1, 17) else "l" if prev in (4, 8) else "r"
            if prev == 4:  # 신라 → silla
                out[-1] = out[-1][:-1] + "l"
        elif i > 0 and cho == 11 and syl[i - 1] % 28 not in (0, 21):  # 받침 + ㅇ: 받침이 넘어가 소리남(근사)
            c = ""
        out.append(c + _JUNG[jung] + _JONG[jong])
    return "".join(out)


def _host_is_region(host: str, target: SearchTarget) -> bool:
    """사이트 주소가 그 지자체 것으로 보이는지: www.djjunggu.go.kr(대전 중구), www.goseong.go.kr(고성), suwon.go.kr."""
    h = host.replace("-", "").lower()
    name = romanize(target.term if target.term.endswith(("구", "군")) or len(target.term) < 2 else target.term)
    if not name or name not in h:
        return False
    if not target.qualifier:
        return True
    q = romanize(target.qualifier)
    initials = "".join(_CHO[(ord(ch) - 0xAC00) // 588][:1] for ch in target.qualifier if 0 <= ord(ch) - 0xAC00 < 11172)
    return q in h or h.split(".")[-3:-2] == [q] or h.replace("www.", "").startswith(initials + name)


def _shared(host: str) -> bool:
    return any(h in host for h in SHARED_HOSTS)


def _newsish(url: str, host: str) -> bool:
    return any(h in host for h in NEWS_HOST_HINT) or "articleView" in url or "/news/" in url


def is_file_link(c: Candidate) -> bool:
    """첨부파일 바로가기(HWP·PDF 내려받기). 본문을 자동으로 가져오지 않는다."""
    return bool(FILE_URL_RE.search(c.url) or ATTACHMENT_RE.search(c.url) or ATTACHMENT_RE.search(c.title))


def score_candidates(cands: list[Candidate], target: SearchTarget, today: date) -> list[Candidate]:
    """관련 없는 글·다른 지역 글을 빼고 점수순으로. 점수: 올해 +4·작년 +1·더 오래 -2, 관공서 +3, 신청·모집 +2, 완료·결과 -2, 뉴스 -1.

    지역 확인: 제목·요약에 지역 이름(같은 이름이 여러 곳이면 시·도 약칭도)이 있거나, 그런 글이 올라온 관공서 도메인의 글.
    """
    def text(c: Candidate) -> str:
        return f"{c.title} {c.snippet}"

    def names_region(t: str) -> bool:
        return target.term in t and (not target.qualifier or target.qualifier in t)

    kept = [c for c in cands if RELEVANT_RE.search(text(c)) and "점검" in text(c) and not NOISE_RE.search(c.title)]
    for c in kept:
        if c.kind == "web" and _newsish(c.url, c.source):
            c.kind = "news"  # 웹문서 검색에 나온 기사
    # 제목에 지역 이름이 있는 글이 올라온 지자체 사이트 → 그 사이트 글은 제목에 지역 이름이 없어도 같은 지역
    domains = {c.source for c in kept if _official(c.source) and not _shared(c.source)
               and (names_region(c.title) or _host_is_region(c.source, target))}
    out = []
    for c in kept:
        if c.source in domains:
            pass
        elif _official(c.source):
            if not names_region(c.title):  # 다른 지자체·공용 사이트 글은 제목에 지역 이름이 있어야
                continue
        elif not names_region(text(c)):
            continue
        c.year = _year_of(c)
        s = 0
        if c.year == today.year:
            s += 4
        elif c.year == today.year - 1:
            s += 1
        elif c.year is not None:
            s -= 2
        s += 3 if _official(c.source) else 0
        s += 2 if APPLY_RE.search(c.title) else 0
        s -= 2 if DONE_RE.search(c.title) else 0
        s -= 1 if c.kind == "news" else 0
        c.score = s
        out.append(c)
    return sorted(out, key=lambda c: (c.score, c.date or str(c.year or "")), reverse=True)


def search_candidates(region_name: str, today: date, session: requests.Session | None = None, display: int = 20,
                      sido_only: bool = False, *, followup: bool = False) -> tuple[list[Candidate], int]:
    """region_name: 시군구코드(5자리) 또는 '대전광역시 중구' 같은 이름. 반환: (관련도순 후보, 호출 횟수).

    sido_only: 시·도 단위로 넓혀 한 번 더 찾는다(시·군·구 후보가 없을 때). 받은 글은 scope='sido'.
    followup: 읽은 공고가 모두 마감일 때 '추가 모집' 웹문서만 한 번 찾는다.
    웹문서에서 그 지역 공식 사이트의 신청 공고를 찾으면 뉴스는 찾지 않는다(local_official).
    """
    cfg = naver_config()
    session = session or requests.Session()
    headers = {cfg["id_header"]: cfg["id"], cfg["secret_header"]: cfg["secret"]}
    target = sido_target(region_name) if sido_only else search_target(region_name)
    seen: dict[str, Candidate] = {}
    calls = 0
    urls = {"news": cfg["news_url"], "web": cfg["web_url"]}
    queries = (queries_for_sido if sido_only else queries_for)(target, today)
    if followup:
        queries = [("web", f"{today.year}년 {target.query_name} 노후 건축물 안전점검 추가 모집", {})]
    for kind, q, extra in queries:
        if kind == "news" and local_official(list(seen.values()), target, today):
            break  # 그 지역 공식 신청 공고가 이미 있으면 뉴스는 부르지 않는다
        url = urls[kind]
        if not url:
            continue  # 웹문서 엔드포인트가 설정되지 않음
        params = {"query": q, "display": display, "start": 1, **cfg.get("extra_params", {}), **extra}
        t0 = time.perf_counter()
        try:
            usage.record("search_api")
            r = session.get(url, params=params, headers=headers, timeout=TIMEOUT)
        except requests.RequestException as e:
            _diagnose("naver", t0, exc=e)
            raise HunterError("네이버 검색에 연결하지 못했습니다. 잠시 뒤 다시 시도하세요.") from e
        _diagnose("naver", t0, response=r)
        calls += 1
        if r.status_code in (401, 403):
            raise HunterError("네이버 검색 인증 실패: Client ID·Secret과 NAVER_API_STYLE을 확인하세요.")
        if r.status_code == 429:
            raise HunterError("네이버 검색 호출 한도를 넘었습니다.")
        if r.status_code >= 400:
            code = ""
            try:
                body = r.json()
                code = body.get("errorCode") or (body.get("error") or {}).get("errorCode") or ""
            except (ValueError, AttributeError):
                pass
            raise HunterError(f"네이버 검색 오류(HTTP {r.status_code}{' ' + str(code) if code else ''})")
        try:
            payload = r.json()
        except ValueError as e:
            raise HunterError("네이버 검색 응답을 읽지 못했습니다(JSON 아님).") from e
        for c in parse_naver(payload, kind):
            seen.setdefault(c.url, c)
    out = score_candidates(list(seen.values()), target, today)
    for c in out if sido_only else []:
        c.scope = "sido"
    return out, calls


# ---------------------------------------------------------------- 보조금통합포털(보탬e) 지방보조사업
# 공개 API가 없어 포털 통합검색 화면이 쓰는 요청을 그대로 쓴다(2026-11-30 확인, robots.txt는 /wisenut/만 막음).
# 목록: POST /loadBsnsDetailLab.do → HTML 조각 10건씩. 항목마다 f_labDtlbzPopup(연도, 시도코드, 자치단체코드, 사업ID).
# 상세: POST /ca/retrieveLabDtlbzDetailAjax.do → JSON(사업명·자치단체·사업내용·지원조건·지원대상). 목록 요청에서 받은 세션 쿠키가 필요.
# 공고문이 아니라 자치단체가 등록한 보조사업 정보다: 접수기간·신청방법은 대개 없고 지원조건(연수·면적)이 있다.

BOJO = "https://www.bojo.go.kr"
BOJO_QUERY = "소규모 노후건축물"
BOJO_MAX_PAGES = 10
BOJO_SIDO = {  # 포털의 시도 선택 값(행정기관코드). 광주광역시·전라남도 옛 코드는 2026년 사업이 없다
    "서울특별시": "6110000", "전남광주통합특별시": "6130000", "부산광역시": "6260000", "대구광역시": "6270000",
    "인천광역시": "6280000", "대전광역시": "6300000", "세종특별자치시": "5690000", "울산광역시": "6310000",
    "경기도": "6410000", "충청북도": "6430000", "충청남도": "6440000", "경상북도": "6470000", "경상남도": "6480000",
    "제주특별자치도": "6500000", "강원특별자치도": "6530000", "전북특별자치도": "6540000",
}
BOJO_ITEM_RE = re.compile(r"f_labDtlbzPopup\('(\d{4})','(\d+)','(\d+)','(\w+)'")
# 2026년 통합 전 옛 시·도 기관코드: 전남광주통합특별시 본청 사업이 어느 지역 것인지 사업 ID 앞자리로 가린다(옛 광주 = 구, 옛 전남 = 시·군)
BOJO_LEGACY_SIDO = {"6290000": True, "6460000": False}  # 기관코드 → 구 지역인지
_bojo_names: dict[str, str] = {}  # 자치단체 기관코드 → 이름(바뀌지 않으니 실행 중에는 기억해 상세 호출을 줄인다)
# shortcut: 서버를 켠 뒤 첫 검색은 그 시·도 자치단체마다 상세를 한 번씩 연다(서울 약 13초). 느리면 기관코드↔시군구코드 표를 두고 selSigungu로 거른다


def _bojo_candidate(d: dict, today: date, own: bool) -> Candidate:
    """own: 고른 지역 자체의 사업(아니면 그 시·도 본청 사업)."""
    whole = d.get("wdrLcgvCode") == d.get("labSfrndCode")
    region = d.get("wdrLcgvNm", "") + ("" if whole else f" {d.get('labSfrndNm', '')}")
    val = lambda k: html_to_text(str(d.get(k) or ""))  # noqa: E731
    body = "\n".join([
        "[보조금통합포털 지방보조사업 정보: 자치단체가 등록한 보조사업 내용이며 신청 공고문이 아님]",
        f"사업명: {val('manageBsnsNm')}", f"자치단체: {region}", f"사업연도: {d.get('bsnsyear')}",
        f"사업기간: {d.get('bsnsBeginDe')} ~ {d.get('bsnsEndDe')}", f"사업목적: {val('bsnsPurpsCn')}",
        f"당해년도 사업비: {d.get('totBsnsAmount')}원", f"주요사업내용: {val('bsnsCn')}",
        f"지원조건: {val('sportCndCn')}", f"지원대상: {val('sportCn')}",
    ])  # 등록일은 넣지 않는다(AI가 공고일로 읽어 회차가 틀어진다). 후보 날짜로만 쓴다
    year = int(d["bsnsyear"])
    # 구청 공고(같은 해 7~9점)보다 뒤. 올해 사업이면 자동 추출 기준(5) 이상: 이 시·군·구 사업 6, 시·도 본청 사업 5. 작년 사업은 목록에만
    score = (4 if year == today.year else 1) + (2 if own else 1)
    codes = regions.resolve_local_gov(region)["codes"]
    legacy = BOJO_LEGACY_SIDO.get(str(d.get("manageBsnsId", ""))[:7]) if whole else None
    if legacy is not None:  # '소규모노후건축물안전점검지원 (광주)'가 목포·순천에 걸리지 않게
        codes = [c for c in codes if (regions.name_of(c) or "").endswith("구") == legacy]
    m = re.match(r"(\d{4})\.(\d\d)\.(\d\d)", d.get("frstRegistDt") or "")
    share = (f"{BOJO}/bojo.do?popShareUrl=/ia/getIA006000Popup.do?&bsnsyear={d['bsnsyear']}&wdrLcgvCode={d['wdrLcgvCode']}"
             f"&labSfrndCode={d['labSfrndCode']}&manageBsnsId={d['manageBsnsId']}&pid=POPUP&title=지방보조사업정보")
    return Candidate(title=val("manageBsnsNm"), url=share, source="www.bojo.go.kr", date="-".join(m.groups()) if m else "",
                     kind="bojo", snippet=val("sportCndCn")[:200], score=score, year=year, body=body, region_codes=codes)


BOJO_TIMEOUT = 10
BOJO_TRIES = 3


def _bojo_post(session: requests.Session, path: str, data: dict, ajax: bool = False) -> requests.Response:
    """포털 요청 하나. 일시 오류(연결 끊김·시간 초과·5xx·200으로 오는 '시스템오류' 화면)는 잠시 뒤 다시 시도한다."""
    headers = {"User-Agent": USER_AGENT} | ({"X-Requested-With": "XMLHttpRequest"} if ajax else {})
    err = HunterError("보조금통합포털 연결 실패")
    for attempt in range(BOJO_TRIES):
        if attempt:
            time.sleep(attempt)
        t0 = time.perf_counter()
        try:
            usage.record("search_api")
            r = session.post(f"{BOJO}{path}", headers=headers, data=data, timeout=BOJO_TIMEOUT)
        except requests.Timeout as e:
            _diagnose("bojo", t0, exc=e)
            err = HunterError("보조금통합포털 응답 시간 초과")
            continue
        except requests.RequestException as e:
            _diagnose("bojo", t0, exc=e)
            err = HunterError("보조금통합포털 연결 실패")
            continue
        _diagnose("bojo", t0, response=r)
        if r.status_code < 500 and "시스템오류" not in r.text[:2000]:
            return r
        err = HunterError(f"보조금통합포털 서버 오류(HTTP {r.status_code})")
    raise err


def bojo_candidates(region: str, today: date, session: requests.Session | None = None) -> list[Candidate]:
    """region: 시군구코드(5자리) 또는 '서울특별시 종로구'. 그 시·도 지방보조사업을 검색해 이 시·군·구(와 시·도 본청) 사업만 남긴다.

    올해 사업이 없으면 작년 것을 본다. 목록에는 자치단체 이름이 없어, 처음 보는 자치단체코드마다 상세를 한 번 열어 이름을 알아낸다.
    """
    full = (regions.name_of(region) if re.fullmatch(r"\d{5}", region) else region) or ""
    toks = full.split()
    sido = BOJO_SIDO.get(toks[0]) if toks else None
    if not sido:
        return []
    name = toks[1] if len(toks) > 1 else toks[0]  # 일반구는 시 이름: '경기도 수원시 장안구' → 수원시
    session = session or requests.Session()
    for year in (today.year, today.year - 1):
        items: list[tuple[str, ...]] = []
        for page in range(BOJO_MAX_PAGES):
            r = _bojo_post(session, "/loadBsnsDetailLab.do", {
                "query": BOJO_QUERY, "realQuery": BOJO_QUERY, "collection": "bsns",
                "startCount": page * 10, "selectYear": year, "selSido": sido,
            })
            if r.status_code >= 400:
                raise HunterError(f"보조금통합포털 검색 오류(HTTP {r.status_code})")
            got = list(dict.fromkeys(BOJO_ITEM_RE.findall(r.text)))  # 제목·버튼에 두 번씩 나온다
            items += got
            if len(got) < 10:
                break
        out = []
        for y, w, code, bid in dict.fromkeys(items):
            if code != w and _bojo_names.get(code, name) != name:
                continue  # 이미 아는 다른 시·군·구
            r = _bojo_post(session, "/ca/retrieveLabDtlbzDetailAjax.do",
                           {"bsnsyear": y, "wdrLcgvCode": w, "labSfrndCode": code, "manageBsnsId": bid}, ajax=True)
            try:
                d = r.json()["data"]
            except (ValueError, KeyError, TypeError):
                continue  # 상세를 못 읽은 사업은 건너뛴다
            if not isinstance(d, dict):
                continue
            _bojo_names[code] = d.get("labSfrndNm") or ""
            text = " ".join(str(d.get(k) or "") for k in ("manageBsnsNm", "bsnsPurpsCn", "bsnsCn", "sportCndCn", "sportCn"))
            own = _bojo_names[code] == name  # 세종은 시·도가 곧 지역
            if (own or code == w) and RELEVANT_RE.search(text) and "점검" in text:
                c = _bojo_candidate(d, today, own)
                if not (re.fullmatch(r"\d{5}", region) and c.region_codes and region not in c.region_codes):
                    out.append(c)  # 시·도 본청 사업이라도 이 시·군·구에 해당하지 않으면 뺀다
        if out:
            return sorted(out, key=lambda c: c.score, reverse=True)
    return []


# ---------------------------------------------------------------- 본문 가져오기


@dataclass
class PageContent:
    url: str
    text: str
    attachments: list[tuple[str, str]]  # (링크 글자, 절대 URL) — 내려받지 않는다


def robots_allows(url: str, session: requests.Session | None = None) -> bool:
    p = urlparse(url)
    robots = f"{p.scheme}://{p.netloc}/robots.txt"
    rp = robotparser.RobotFileParser()
    try:
        r = (session or requests).get(robots, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    except requests.RequestException:
        return True  # robots.txt를 못 읽으면 일반 규칙대로 허용
    if r.status_code in (401, 403):
        return False
    if r.status_code >= 400:
        return True
    rp.parse(r.text.splitlines())
    return rp.can_fetch(USER_AGENT, url)


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|nav|footer|header)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d|table)>", "\n", raw)
    raw = re.sub(r"(?i)</t[dh]>", " | ", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    lines = [re.sub(r"[ \t ]+", " ", ln).strip(" |") for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def find_attachments(raw: str, base_url: str) -> list[tuple[str, str]]:
    out = []
    for href, label in re.findall(r'(?is)<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', raw):
        label_text = _clean(label)
        if ATTACHMENT_RE.search(href) or ATTACHMENT_RE.search(label_text) or "download" in href.lower() or "fileDown" in href:
            out.append((label_text or href, urljoin(base_url, html.unescape(href))))
    return list(dict.fromkeys(out))


def fetch_page(url: str, session: requests.Session | None = None) -> PageContent:
    if not url.startswith(("http://", "https://")):
        raise HunterError("http(s) 링크만 가져옵니다.")
    session = session or requests.Session()
    if not robots_allows(url, session):
        raise HunterError("이 사이트의 robots.txt가 자동 수집을 허용하지 않습니다. 직접 열어 확인하세요.")
    r = session.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True)
    if r.status_code in (401, 403):
        raise HunterError("접근이 제한된 페이지입니다. 직접 열어 확인하세요.")
    if r.status_code >= 400:
        raise HunterError(f"페이지를 가져오지 못했습니다(HTTP {r.status_code}).")
    ctype = r.headers.get("Content-Type", "")
    if "html" not in ctype and "text" not in ctype:
        raise HunterError("HTML 페이지가 아닙니다(첨부파일은 내려받아 직접 업로드하세요).")
    body = r.raw.read(MAX_PAGE_BYTES + 1, decode_content=True)
    if len(body) > MAX_PAGE_BYTES:
        raise HunterError("페이지가 너무 큽니다.")
    raw = body.decode(r.encoding or r.apparent_encoding or "utf-8", errors="replace")
    return PageContent(url=url, text=html_to_text(raw), attachments=find_attachments(raw, url))


def _page_of(cand: Candidate, session: requests.Session | None = None) -> PageContent:
    return PageContent(cand.url, cand.body, []) if cand.body else fetch_page(cand.url, session)


def page_parts(page: PageContent) -> list[Part]:
    return [Part.of_text(f"[웹 페이지: {urlparse(page.url).netloc}]\n{page.text[:60_000]}", name=page.url)]


def extract_from_candidate(cand: Candidate, provider: LLMProvider, session: requests.Session | None = None, page: PageContent | None = None):
    """고른 링크 하나 → 본문 → 분류·추출. 결과는 reviewed=False(검수 전 저장 금지), 원문 주소를 남긴다."""
    from core.llm import extractor

    from core.conditions import BusinessType
    from core.llm import prompts

    page = page or _page_of(cand, session)
    parts = page_parts(page)
    if cand.kind == "bojo":  # 보조사업 정보: 직권 점검으로 적힌 사업도 대상 건축물 조건을 뽑는다
        accept = (BusinessType.APPLY_INSPECTION, BusinessType.EX_OFFICIO_INSPECTION)
        c, r = extractor.analyze(parts, provider, task=prompts.BOJO_TASK, accept=accept)
    else:
        c, r = extractor.analyze(parts, provider)  # 분류 + 추출 한 번에
    if r is None:
        return page, c, None
    if cand.kind == "bojo":
        # 회차는 사업연도로 본다(합칠 때 공고일·연도를 씀). 보조사업 정보에는 공고일이 없다
        r.notice = r.notice.model_copy(update={"year": str(cand.year), "notice_date": None,
                                               **({"sigungu_codes": cand.region_codes} if cand.region_codes else {})})
        r.issues.insert(0, "보조금통합포털 지방보조사업 정보에서 뽑은 조건입니다(공고문 아님). 접수기간·신청방법은 구청 공고로 확인하세요")
        if c.business_type == BusinessType.EX_OFFICIO_INSPECTION:
            r.issues.insert(1, "직권 점검 사업으로 분류됐습니다(지자체가 대상을 고름). 대상 건축물 조건으로만 참고하세요")
    st = cand.source_type
    if st in ("NEWS", "PRESS_RELEASE") or r.notice.source_type in ("NEWS", "PRESS_RELEASE"):
        r.notice = r.notice.model_copy(update={"source_type": st if st != "OFFICIAL_NOTICE" else r.notice.source_type})
        msg = "뉴스·보도자료 출처입니다. 원문 공고를 확인하세요"
        r.issues = [msg] + [i for i in r.issues if i != msg]
    r.notice = r.notice.model_copy(update={"reviewed": False, "source_url": cand.url})
    return page, c, r


def _region_named(sigungu_cd: str, text: str) -> bool:
    """AI가 지자체를 특정하지 못한 글을 받아도 되는지. 동명 구('중구' 등)면 본문에 그 시·도 이름(정식·약칭)이 있어야 한다."""
    toks = (regions.name_of(sigungu_cd) or "").split()
    if len(toks) < 2 or _name_counts().get(toks[1], 1) <= 1:
        return True
    return toks[0] in text or _short_sido(toks[0]) in text


@dataclass
class SourceResult:
    """글 하나의 처리 결과."""

    candidate: Candidate
    page: PageContent | None = None
    classify: object | None = None  # extractor.ClassifyResult
    extract: object | None = None  # extractor.ExtractResult (안전점검 신청형일 때)
    status: str = ""  # used | other_type | region_mismatch | skipped | error
    reason: str = ""


@dataclass
class AutoExtract:
    """여러 글을 분류·추출해 한 공고 조건으로 합친 결과(core.notice_merge)."""

    sources: list[SourceResult] = field(default_factory=list)
    merged: object | None = None  # notice_merge.Merged
    error: str = ""

    @property
    def used(self) -> list[SourceResult]:
        return [r for r in self.sources if r.status == "used"]

    @property
    def extract(self):
        """합친 결과(extractor.ExtractResult 모양). 쓸 글이 없으면 None."""
        if self.merged is None:
            return None
        from core.llm.extractor import ExtractResult

        return ExtractResult(self.merged.notice, self.merged.issues)

    @property
    def skipped(self) -> list[tuple[str, str]]:
        return [(r.candidate.url, r.reason) for r in self.sources if r.status in ("skipped", "error")]

    @property
    def region_mismatch(self) -> bool:
        return not self.used and any(r.status == "region_mismatch" for r in self.sources)

    @property
    def usages(self) -> list:
        return [r.classify.usage for r in self.sources if r.classify is not None]


def source_to_json(r: SourceResult) -> str:
    """공용 캐시에 넣을 모양. 토큰 사용량은 빼고(다시 셀 비용이 아니므로) 모델 이름만 남긴다."""
    c, e = r.classify, r.extract
    return json.dumps({
        "candidate": asdict(r.candidate), "page": asdict(r.page) if r.page else None, "status": r.status, "reason": r.reason,
        "classify": c and {"business_type": c.business_type.value, "evidence": c.evidence, "confidence": c.confidence,
                           "has_repair_section": c.has_repair_section, "provider": c.usage.provider, "model": c.usage.model},
        "extract": e and {"notice": e.notice.model_dump(mode="json"), "issues": e.issues},
    }, ensure_ascii=False)


def source_from_json(raw: str) -> SourceResult:
    from core.conditions import BusinessType
    from core.llm.base import Usage
    from core.llm.extractor import ClassifyResult, ExtractResult

    d = json.loads(raw)
    c, e, p = d["classify"], d["extract"], d["page"]
    return SourceResult(
        candidate=Candidate(**d["candidate"]),
        page=p and PageContent(p["url"], p["text"], [tuple(a) for a in p["attachments"]]),
        classify=c and ClassifyResult(BusinessType(c["business_type"]), c["evidence"], c["confidence"], c["has_repair_section"],
                                      Usage(c["provider"], c["model"], note="저장된 추출 결과(LLM을 다시 부르지 않음)")),
        extract=e and ExtractResult(NoticeConditions.model_validate(e["notice"]), e["issues"]),
        status=d["status"], reason=d["reason"],
    )


class ExtractCache(dict):
    """extract_sources의 cache: 이 세션 dict + api_cache 'notice_extract'(시군구·연도·글 주소, CACHE_DAYS일).

    같은 지자체 공고를 다른 계정·게스트·일반인용이 다시 고르면 LLM을 부르지 않는다. 샘플 모드 결과는 넣지 말 것(화면이 plain dict를 넘긴다).
    """

    def __init__(self, sigungu_cd: str, year: int):
        super().__init__()
        self.prefix = f"{sigungu_cd}:{year}:"

    def __contains__(self, url) -> bool:
        if dict.__contains__(self, url):
            return True
        hit = api_cache.get("notice_extract", self.prefix + url, max_age_days=CACHE_DAYS)
        if hit:
            dict.__setitem__(self, url, source_from_json(hit[0]))
        return bool(hit)

    def __setitem__(self, url, r: SourceResult) -> None:
        dict.__setitem__(self, url, r)
        if r.status in SHARED_STATUSES:
            api_cache.put("notice_extract", self.prefix + url, source_to_json(r))


def auto_pick(cands: list[Candidate]) -> list[Candidate]:
    """자동 추출에 쓸 글: 점수 기준 이상, 첨부파일 바로가기 제외, 점수순."""
    return [c for c in cands if c.score >= AUTO_MIN_SCORE and not is_file_link(c)]


def local_official(cands: list[Candidate], target: SearchTarget, today: date) -> Candidate | None:
    """그 지역 지자체 사이트(여러 기관 공용 사이트 제외)의 올해(또는 연도 모름) 신청·모집 공고 한 건."""
    ranked = score_candidates(list(cands), target, today)
    return recommended_notice([
        c for c in ranked
        if _host_is_region(c.source, target) and not _shared(c.source) and c.year in (None, today.year)
        and re.search(r"신청|접수|모집|지원\s*사업\s*공고", c.title)
    ])


def recommended_notice(cands: list[Candidate]) -> Candidate | None:
    """관련도순 지역 검색 결과에서 신청 안내로 보이는 공식 게시물 한 건을 고른다."""
    for c in auto_pick(cands):
        if c.source_type != "OFFICIAL_NOTICE" or not _official(c.source):
            continue
        if re.search(r"보도자료|수행기관|입찰|선정결과", c.title) or DONE_RE.search(c.title):
            continue
        if APPLY_RE.search(c.title):
            return c
    return None


def process_source(
    cand: Candidate, provider: LLMProvider, sigungu_cd: str | None = None, session: requests.Session | None = None,
) -> SourceResult:
    """글 하나: 본문 가져오기 → 분류·추출(LLM 1회) → 지역 확인."""
    from core.llm.base import LLMError

    r = SourceResult(cand)
    if is_file_link(cand):
        r.status, r.reason = "skipped", "첨부파일 링크입니다(내려받아 직접 올리세요)"
        return r
    try:
        r.page = _page_of(cand, session)
    except (HunterError, requests.RequestException) as e:
        r.status, r.reason = "skipped", str(e) if isinstance(e, HunterError) else "페이지 연결 실패"
        return r
    if len(r.page.text) < 150 or "점검" not in r.page.text:
        r.status, r.reason = "skipped", "본문에 공고 내용이 없습니다(첨부파일에만 있을 수 있음)"
        return r
    try:
        _, r.classify, r.extract = extract_from_candidate(cand, provider, page=r.page)
    except LLMError as e:
        r.status, r.reason = "error", str(e)
        return r
    if r.extract is None:
        from core.conditions import BUSINESS_TYPE_LABEL

        r.status, r.reason = "other_type", f"'{BUSINESS_TYPE_LABEL[r.classify.business_type]}' 글이라 조건을 뽑지 않았습니다"
    elif sigungu_cd and r.extract.notice.sigungu_codes and sigungu_cd not in r.extract.notice.sigungu_codes:
        r.status, r.reason = "region_mismatch", f"다른 지역 글입니다({r.extract.notice.local_gov or '?'})"
    elif sigungu_cd and not r.extract.notice.sigungu_codes and not _region_named(sigungu_cd, r.page.text):
        r.status, r.reason = "region_mismatch", "지자체를 특정할 수 없습니다(같은 이름의 구가 여러 곳이고 본문에 시·도 이름이 없음)"
    else:
        r.status = "used"
    return r


def extract_sources(
    cands: list[Candidate], provider: LLMProvider, sigungu_cd: str | None = None,
    session: requests.Session | None = None, max_sources: int = 3, max_tries: int = 5,
    cache: dict | None = None,
) -> AutoExtract:
    """글 여러 개를 차례로 추출해(최대 max_sources건 성공, max_tries건 시도) 합친다.

    cache: {주소: SourceResult}(ExtractCache면 지자체 공용). 같은 글을 다시 고르면 LLM을 다시 부르지 않는다.
    """
    from core import notice_merge

    out = AutoExtract()
    for cand in cands[:max_tries]:
        if len(out.used) >= max_sources:
            break
        if cache is not None and cand.url in cache:
            r = cache[cand.url]
        else:
            r = process_source(cand, provider, sigungu_cd, session)
            if cache is not None and r.status != "error":
                cache[cand.url] = r
        out.sources.append(r)
    if out.used:
        out.merged = notice_merge.merge([
            notice_merge.MergeSource(r.extract.notice, r.extract.issues, r.candidate.url, r.candidate.title, r.candidate.year,
                                     program_id=r.candidate.url if r.candidate.kind == "bojo" else "")
            for r in out.used
        ])
    elif any(r.status == "error" for r in out.sources):
        out.error = next(r.reason for r in out.sources if r.status == "error")
    return out


# ---------------------------------------------------------------- 전체 순서


def search_after_closure(res: HuntResult, region: str, today: date, session: requests.Session | None = None) -> None:
    """실제로 읽은 신청 공고가 모두 마감이면 새 링크만 한 번 더 찾는다."""
    if res.followup_message or not res.auto or not res.auto.used:
        return
    if any(r.extract.notice.period_status(today)[0] != "CLOSED" for r in res.auto.used):
        return
    try:
        candidates, calls = search_candidates(region, today, session, followup=True)
    except HunterError as exc:
        res.followup_message = f"추가 모집 검색에 실패했습니다: {exc}. 다시 찾아 주세요."
        return
    res.calls += calls
    if not calls:
        res.followup_message = "웹문서 검색 설정이 없어 추가 모집을 조회할 수 없습니다."
        return
    known = {c.url for c in res.candidates}
    fresh = [c for c in candidates if c.url not in known]
    res.candidates = sorted([*res.candidates, *fresh], key=lambda c: (c.score, c.date or str(c.year or "")), reverse=True)
    res.message = f"검색 후보 {len(res.candidates)}건."
    if fresh:
        res.followup_message = f"확인된 공고가 모두 마감되어 추가 모집을 검색했습니다. 새 후보 {len(fresh)}건의 접수 기간을 확인해 주세요."
    else:
        res.followup_message = "확인된 공고가 모두 마감되어 추가 모집을 검색했지만 새 후보를 찾지 못했습니다."


def hunt(
    sigungu_cd: str, region_name: str, today: date, has_ordinance: bool,
    session: requests.Session | None = None, auto_provider: LLMProvider | None = None, cache: dict | None = None,
    refresh: bool = False, known: list[NoticeConditions] | None = None, skip_reviewed: bool = False,
) -> HuntResult:
    """검수된 공고(접수 마감 전) → 네이버·보조금 포털 검색 → (auto_provider가 있으면) 올해 글 상위 몇 건을 추출해 합친다.

    region_name은 화면 표시용. 검색어는 시군구코드로 만든다(search_target).
    검색 후보는 지역·연도별로 저장해 두고 refresh(다시 검색) 때만 새로 찾는다. 출처 하나라도 실패한 결과는 저장하지 않는다.
    cache는 글별 LLM 추출 결과(extract_sources 참고)다.
    """
    pool = list(known or []) + load_notices()  # known: 계정·세션 공고
    reviewed = [] if skip_reviewed else [n for n in notices_for(sigungu_cd, pool) if n.reviewed and n.period_status(today)[0] != "CLOSED"]
    if reviewed:
        return HuntResult("reviewed", notices=reviewed, message=f"검수된 공고 {len(reviewed)}건이 있습니다.")
    region = sigungu_cd if re.fullmatch(r"\d{5}", sigungu_cd or "") else region_name
    key, saved, diagnostics = f"{region}:{today.year}", "", []
    hit = None if refresh else api_cache.get("hunt", key, max_age_days=CACHE_DAYS)
    if hit:
        d = json.loads(hit[0])
        cands, calls, note, n_bojo, widened = [Candidate(**c) for c in d["cands"]], 0, "", d["bojo"], d.get("widened", False)
        skipped = d.get("portal_skipped", False)
        saved = f" 저장된 검색 결과({hit[1][:10]} 검색)입니다. 새로 찾으려면 '다시 찾기'를 누르세요."
    else:
        token = _diags.set([])
        try:
            cands, calls, note, n_bojo, widened, skipped = _search(region, today, session)
        finally:
            got = _diags.get() or []
            _diags.reset(token)
        diagnostics = list({d.source: d for d in got}.values())  # 출처마다 마지막 결과
        if not note:  # 네이버 미설정·포털 실패가 없을 때만 저장(다음에 다시 찾게)
            api_cache.put("hunt", key, json.dumps({"cands": [asdict(c) for c in cands], "bojo": n_bojo, "widened": widened, "portal_skipped": skipped},
                                                  ensure_ascii=False))
    if widened:
        saved = " 시·군·구 공고가 없어 시·도 단위로 넓혀 찾았습니다." + saved
    if skipped:
        saved = " 이 지역 공식 사이트의 신청 공고를 찾아 뉴스·보조금통합포털은 찾지 않았습니다." + saved
    if not cands:
        return HuntResult("none", calls=calls, message=note + "이 지역 공고를 찾지 못했습니다. " + _fallback(has_ordinance) + saved,
                          diagnostics=diagnostics)
    res = HuntResult("search", candidates=cands, calls=calls, diagnostics=diagnostics,
                     message=note + f"검색 후보 {len(cands)}건" + (f"(보조금통합포털 지방보조사업 {n_bojo}건)." if n_bojo else ".") + saved)
    if auto_provider is not None:
        picks = auto_pick(cands)
        if picks:
            res.auto = extract_sources(picks, auto_provider, sigungu_cd, session, max_sources=AUTO_MAX_SOURCES, cache=cache)
            search_after_closure(res, sigungu_cd or region_name, today, session)
        else:
            res.message += " 올해 공고로 보이는 글이 없어 자동 추출은 하지 않았습니다. 링크를 골라 추출하세요."
    return res


def _search(region: str, today: date, session: requests.Session | None) -> tuple[list[Candidate], int, str, int, bool, bool]:
    """네이버 → (그 지역 공식 신청 공고를 못 찾았을 때만) 보조금 포털.
    (관련도순 후보, 네이버 호출 수, 실패 안내, 포털 후보 수, 시·도로 넓혔는지, 공식 공고가 있어 포털을 건너뛰었는지).

    시·군·구 후보가 하나도 없으면 시·도 단위로 한 번 더 찾는다(세종처럼 시·도가 곧 지역이면 넓히지 않음). 실패 안내가 있으면 저장하지 않는다.
    """
    cands, calls, note = [], 0, ""
    try:
        cands, calls = search_candidates(region, today, session)
    except NotConfigured as e:
        note = f"네이버 검색을 쓸 수 없습니다({e}). "
    skipped = bool(cands) and local_official(cands, search_target(region), today) is not None
    bojo: list[Candidate] = []
    if not skipped:  # 공식 사이트 검색이 실패하면(못 찾음·네이버 미설정) 키가 필요 없는 보조금 포털을 찾는다
        try:  # 포털 장애로 네이버 결과까지 잃지 않게 실패는 안내만
            bojo = bojo_candidates(region, today, session)
        except (HunterError, requests.RequestException) as e:
            note += f"보조금통합포털 검색에 실패했습니다({e}). 잠시 뒤 '다시 찾기'를 눌러 보세요. "
    widened = False
    toks = ((regions.name_of(region) if re.fullmatch(r"\d{5}", region) else region) or "").split()
    if not cands and not bojo and not note and len(toks) > 1:
        cands, more = search_candidates(region, today, session, sido_only=True)
        calls, widened = calls + more, True
    return sorted(cands + bojo, key=lambda c: c.score, reverse=True), calls, note, len(bojo), widened, skipped  # 같은 점수는 네이버 글이 앞


def _fallback(has_ordinance: bool) -> str:
    base = "조례 기준으로 판정합니다" if has_ordinance else "법정 기준(30년)으로 판정합니다"
    return base + ". 공고 파일이 있으면 아래 '공고 파일 올려 조건 추출'에서 직접 올려 주세요."
