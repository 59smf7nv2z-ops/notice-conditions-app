"""판정 결과 건물 좌표: 네이버 Geocoding(1순위, BCODE 필터) → 브이월드 지오코더 API 2.0(네이버 키가 없거나 못 찾을 때).

네이버(NCP Maps Geocoding)
- GET https://maps.apigw.ntruss.com/map-geocode/v2/geocode, 헤더 x-ncp-apigw-api-key-id / x-ncp-apigw-api-key / Accept: application/json
- query=지번주소, filter=BCODE@법정동코드10자리(같은 지번이 다른 동에 찍히지 않게). 응답 addresses[0].x(경도)·.y(위도)
- 결과는 저장하지 않는다(약관): 호출 측 세션 dict만. 키는 .env의 NAVER_MAP_KEY_ID / NAVER_MAP_KEY_SECRET

- 대상: CANDIDATE, NEEDS_CHECK (옵션으로 ORDINANCE_ONLY). NOT_ELIGIBLE은 지오코딩하지 않는다.
- 1순위 지번주소(platPlc, type=parcel), 실패 시 도로명주소(newPlatPlc, type=road).
- 같은 PNU(필지)는 한 번만 호출한다. 한 필지에 여러 동이 있으면 지도 마커 하나에 목록으로 넣는다.
- 브이월드 이용약관: 응답을 저장장치·DB에 저장할 수 없다 → 캐시는 호출 측이 넘기는 dict
  (st.session_state["geo"])만 쓴다. 파일 캐시 금지. 로그에 주소를 남기지 않는다.

실제 호출로 확인한 응답(2026-11-15)
- OK:        {"response": {"status": "OK", "result": {"crs": "EPSG:4326", "point": {"x": "126.97", "y": "37.57"}}, ...}}
- 못 찾음:   {"response": {"status": "NOT_FOUND", ...}}
- 키 오류:   {"response": {"status": "ERROR", "error": {"level": "2", "code": "INVALID_KEY", "text": "..."}}}
- 대장 platPlc 형식("○○동 2번지")을 그대로 넣어도 찾는다.
"""

from __future__ import annotations

import contextvars
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Callable

import pandas as pd
import requests
from dotenv import load_dotenv
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from core.building_api import make_pnu
from core.store import usage

GEOCODER_URL = "https://api.vworld.kr/req/address"
NAVER_GEOCODE_URL = "https://maps.apigw.ntruss.com/map-geocode/v2/geocode"
DEFAULT_CONCURRENCY = 5
TIMEOUT = 15
MAX_ATTEMPTS = 4
RETRY_WAIT = wait_exponential(multiplier=1, min=1, max=8)
DAILY_LIMIT = 40_000  # 브이월드 지오코더 일일 최대 호출

DEFAULT_STATUSES = ("CANDIDATE", "NEEDS_CHECK")
AUTH_ERROR_CODES = {"INVALID_KEY", "INCORRECT_KEY", "UNAVAILABLE_KEY", "OVER_REQUEST_LIMIT"}

ProgressFn = Callable[[int, int], None]


class GeocodeError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(f"브이월드 지오코더 오류({code}): {message}")
        self.code = code


class GeocodeAuthError(GeocodeError):
    """키 오류·일일 한도 초과 등. 더 부르지 않고 멈춘다."""


class _Retryable(GeocodeError):
    pass


def geocoder_key() -> str:
    load_dotenv()
    key = (os.environ.get("VWORLD_GEOCODER_KEY") or "").strip()
    if not key:
        raise GeocodeAuthError("NO_KEY", ".env에 VWORLD_GEOCODER_KEY가 없습니다.")
    return key


def naver_keys() -> tuple[str, str] | None:
    """(키 ID, 시크릿). 둘 다 있어야 네이버를 쓴다."""
    load_dotenv()
    kid, secret = (os.environ.get("NAVER_MAP_KEY_ID") or "").strip(), (os.environ.get("NAVER_MAP_KEY_SECRET") or "").strip()
    return (kid, secret) if kid and secret else None


def _vworld_key() -> str | None:
    try:
        return geocoder_key()
    except GeocodeAuthError:
        return None


def provider() -> str:
    """1순위 공급자: 'naver' | 'vworld' | 'none'."""
    return "naver" if naver_keys() else "vworld" if _vworld_key() else "none"


def bcode_of(row: dict | pd.Series) -> str:
    """법정동코드 10자리(시군구 5 + 법정동 5). 형식이 틀리면 ''(필터 없이 네이버를 부르지 않는다)."""
    sgg, bjd = _clean(row.get("sigunguCd")), _clean(row.get("bjdongCd"))
    return sgg + bjd if len(sgg) == 5 and len(bjd) == 5 and (sgg + bjd).isdigit() else ""


def geocode_naver(session: requests.Session, address: str, bcode10: str, keys: tuple[str, str]) -> tuple[float, float] | None:
    """네이버 Geocoding 한 건 → (위도, 경도). 못 찾으면 None. 인증 오류면 GeocodeAuthError(메시지에 키 없음)."""
    headers = {"x-ncp-apigw-api-key-id": keys[0], "x-ncp-apigw-api-key": keys[1], "Accept": "application/json"}
    params = {"query": address, "filter": f"BCODE@{bcode10}"}
    for attempt in Retrying(
        retry=retry_if_exception_type((_Retryable, requests.Timeout, requests.ConnectionError)),
        stop=stop_after_attempt(MAX_ATTEMPTS),
        wait=RETRY_WAIT,
        reraise=True,
    ):
        with attempt:
            usage.record("geocode_api")
            r = session.get(NAVER_GEOCODE_URL, params=params, headers=headers, timeout=TIMEOUT)
            if r.status_code in (401, 403):
                raise GeocodeAuthError("NAVER_AUTH", "네이버 지오코딩 인증 실패: NAVER_MAP_KEY_ID·SECRET과 NCP Maps(Geocoding) 이용 신청을 확인하세요.")
            if r.status_code == 429 or r.status_code >= 500:
                raise _Retryable(str(r.status_code), f"네이버 지오코딩 일시 오류(HTTP {r.status_code})")
            if r.status_code >= 400:
                raise GeocodeError(str(r.status_code), f"네이버 지오코딩 요청 오류(HTTP {r.status_code})")
            try:
                found = r.json().get("addresses") or []
                return (float(found[0]["y"]), float(found[0]["x"])) if found else None
            except (ValueError, KeyError, TypeError) as e:
                raise _Retryable("PARSE", "네이버 지오코딩 응답을 읽지 못했습니다") from e
    raise AssertionError("unreachable")


def naver_jibun(address: str, session: requests.Session | None = None) -> list[str]:
    """도로명(또는 아무) 주소 → 네이버가 찾은 지번 주소 목록. 키가 없으면 GeocodeAuthError. 결과는 저장하지 않는다(호출한 화면이 세션에만)."""
    keys = naver_keys()
    if not keys:
        raise GeocodeAuthError("NO_KEY", "도로명 주소를 찾으려면 네이버 지도 키가 필요합니다. 지번(읍·면·동과 번지)으로 입력해 주세요.")
    session = session or requests.Session()
    headers = {"x-ncp-apigw-api-key-id": keys[0], "x-ncp-apigw-api-key": keys[1], "Accept": "application/json"}
    usage.record("geocode_api")
    try:
        r = session.get(NAVER_GEOCODE_URL, params={"query": address}, headers=headers, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise GeocodeError("NETWORK", "네이버 지오코딩에 연결하지 못했습니다. 잠시 뒤 다시 시도하세요.") from e
    if r.status_code in (401, 403):
        raise GeocodeAuthError("NAVER_AUTH", "네이버 지오코딩 인증 실패: NAVER_MAP_KEY_ID·SECRET과 NCP Maps(Geocoding) 이용 신청을 확인하세요.")
    if r.status_code >= 400:
        raise GeocodeError(str(r.status_code), f"네이버 지오코딩 오류(HTTP {r.status_code})")
    try:
        return [a.get("jibunAddress") or "" for a in r.json().get("addresses") or []]
    except ValueError as e:
        raise GeocodeError("PARSE", "네이버 지오코딩 응답을 읽지 못했습니다") from e


def parse_geocode(status_code: int, payload: dict) -> tuple[float, float] | None:
    """응답 → (위도, 경도). 못 찾으면 None. 오류면 예외."""
    if status_code >= 500:
        raise _Retryable(str(status_code), f"서버 오류(HTTP {status_code})")
    resp = payload.get("response") or {}
    status = resp.get("status")
    if status == "OK":
        p = (resp.get("result") or {}).get("point") or {}
        try:
            return float(p["y"]), float(p["x"])
        except (KeyError, TypeError, ValueError) as e:
            raise GeocodeError("PARSE", "좌표가 없습니다.") from e
    if status == "NOT_FOUND":
        return None
    err = resp.get("error") or {}
    code = str(err.get("code") or status or status_code)
    if code in AUTH_ERROR_CODES:
        raise GeocodeAuthError(code, str(err.get("text") or ""))
    raise _Retryable(code, str(err.get("text") or "알 수 없는 오류"))


def geocode_address(session: requests.Session, address: str, type_: str, key: str) -> tuple[float, float] | None:
    params = {
        "service": "address",
        "request": "getcoord",
        "version": "2.0",
        "crs": "epsg:4326",
        "address": address,
        "refine": "true",
        "simple": "false",
        "format": "json",
        "type": type_,
        "key": key,
    }
    for attempt in Retrying(
        retry=retry_if_exception_type((_Retryable, requests.Timeout, requests.ConnectionError)),
        stop=stop_after_attempt(MAX_ATTEMPTS),
        wait=RETRY_WAIT,
        reraise=True,
    ):
        with attempt:
            usage.record("geocode_api")
            r = session.get(GEOCODER_URL, params=params, timeout=TIMEOUT)
            try:
                payload = r.json()
            except ValueError as e:
                raise _Retryable("PARSE", f"JSON이 아닌 응답(HTTP {r.status_code})") from e
            return parse_geocode(r.status_code, payload)
    raise AssertionError("unreachable")


def parcel_key(row: dict | pd.Series) -> str:
    """같은 필지는 한 번만 부르기 위한 키. PNU를 못 만들면(블록 지번 등) 건물 단위."""
    pnu = make_pnu(row)
    return pnu if pnu else f"pk:{row.get('mgmBldrgstPk', '')}"


def _clean(v: object) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    return str(v).strip()


@dataclass
class GeocodeResult:
    calls: int = 0
    found: int = 0
    not_found: list[str] = field(default_factory=list)  # 필지 키
    errors: dict[str, str] = field(default_factory=dict)
    stopped: str | None = None  # 키 오류 등으로 멈춘 경우 사유
    calls_by: dict[str, int] = field(default_factory=dict)  # 공급자별 호출 수


def targets(df: pd.DataFrame, statuses: tuple[str, ...] = DEFAULT_STATUSES) -> pd.DataFrame:
    return df[df["status"].isin(statuses)]


def pending_parcels(df: pd.DataFrame, cache: dict, statuses: tuple[str, ...] = DEFAULT_STATUSES) -> dict[str, dict]:
    """아직 캐시에 없는 필지 → 대표 행(주소). 예상 호출 수 안내용."""
    out: dict[str, dict] = {}
    for row in targets(df, statuses).to_dict("records"):
        k = parcel_key(row)
        if k not in cache and k not in out:
            out[k] = row
    return out


def geocode_buildings(
    df: pd.DataFrame,
    cache: dict,
    *,
    statuses: tuple[str, ...] = DEFAULT_STATUSES,
    concurrency: int = DEFAULT_CONCURRENCY,
    progress: ProgressFn | None = None,
    session: requests.Session | None = None,
    key: str | None = None,
    provider_name: str | None = None,
) -> GeocodeResult:
    """판정 결과의 대상 건물 좌표를 cache[필지키] = {"lat","lng","type","provider"} | None 로 채운다.

    네이버 키가 있으면 필지마다 네이버(BCODE 필터) → 못 찾으면 브이월드(키가 있을 때). key를 넘기면 브이월드만(기존 호출).
    """
    todo = pending_parcels(df, cache, statuses)
    result = GeocodeResult()
    if not todo:
        return result
    prov = provider_name or ("vworld" if key else provider())
    nkeys = naver_keys() if prov == "naver" else None
    vkey = key or _vworld_key()
    if prov == "none" or (prov == "vworld" and not vkey):
        raise GeocodeAuthError("NO_KEY", "지오코딩 키가 없습니다. .env에 NAVER_MAP_KEY_ID·SECRET 또는 VWORLD_GEOCODER_KEY를 넣으세요.")
    session = session or requests.Session()

    def work(row: dict) -> tuple[dict | None, dict[str, int]]:
        calls: dict[str, int] = {}
        addr, bcode = _clean(row.get("platPlc")), bcode_of(row)
        if nkeys and addr and bcode:
            calls["naver"] = 1
            point = geocode_naver(session, addr, bcode, nkeys)
            if point:
                return {"lat": point[0], "lng": point[1], "type": "parcel", "provider": "naver"}, calls
        if not vkey:
            return None, calls
        for a, type_ in ((addr, "parcel"), (_clean(row.get("newPlatPlc")), "road")):
            if not a:
                continue
            calls["vworld"] = calls.get("vworld", 0) + 1
            point = geocode_address(session, a, type_, vkey)
            if point:
                return {"lat": point[0], "lng": point[1], "type": type_, "provider": "vworld"}, calls
        return None, calls

    done = 0
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
        # 일꾼 스레드에도 지금 사용자(사용량 주체)를 넘긴다
        futures = {ex.submit(contextvars.copy_context().run, work, row): k for k, row in todo.items()}
        for f in as_completed(futures):
            k = futures[f]
            done += 1
            try:
                value, calls = f.result()
            except GeocodeAuthError as e:
                result.stopped = str(e)
                for other in futures:
                    other.cancel()
                break
            except Exception as e:  # noqa: BLE001 - 필지 하나 실패는 기록하고 계속
                result.errors[k] = str(e)
                continue
            for name, n in calls.items():
                result.calls_by[name] = result.calls_by.get(name, 0) + n
            result.calls += sum(calls.values())
            cache[k] = value
            if value:
                result.found += 1
            else:
                result.not_found.append(k)
            if progress:
                progress(done, len(todo))
    return result


_MISSING = object()


def attach_coords(df: pd.DataFrame, cache: dict) -> pd.DataFrame:
    """parcel_key, lat, lng, geo_status('OK' | '좌표 없음' | '미조회') 컬럼을 붙인 사본."""
    out = df.reset_index(drop=True).copy()
    n = len(out)
    keys, lat, lng, geo = [], [], [], []
    for i in range(n):
        k = parcel_key(out.iloc[i])
        keys.append(k)
        hit = cache.get(k, _MISSING)
        if hit is _MISSING:
            lat.append(None), lng.append(None), geo.append("미조회")
        elif hit is None:
            lat.append(None), lng.append(None), geo.append("좌표 없음")
        else:
            lat.append(hit["lat"]), lng.append(hit["lng"]), geo.append("OK")
    data = {c: out[c].tolist() for c in out.columns}
    data["parcel_key"] = keys
    data["lat"] = lat
    data["lng"] = lng
    data["geo_status"] = geo
    return pd.DataFrame(data)
