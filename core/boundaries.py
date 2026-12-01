"""브이월드 2D 데이터 API 2.0 — 행정경계 GeoJSON.

레이어(실제 호출로 확인, 2026-11-15)
- 시군구 LT_C_ADSIGG_INFO: sig_cd(5자리), sig_kor_nm, full_nm
- 읍면동 LT_C_ADEMD_INFO: emd_cd(8자리 = sigunguCd + bjdongCd 앞 3자리), emd_kor_nm, full_nm
- 리     LT_C_ADRI_INFO:   li_cd(10자리 = 법정동코드), li_kor_nm, full_nm
- 새 코드(전남광주통합특별시 12210, 인천 제물포구 28125, 수원시 장안구 41111)로 조회됨. 옛 코드 29110은 NOT_FOUND.
- attrFilter: "emd_cd:=:11110101", "emd_cd:like:11110". like는 부분 일치라 결과를 코드 앞자리로 다시 거른다.
- geometry=true면 EPSG:4326 MultiPolygon. size 최대 1000.

정적 파일(경량): data/boundaries/{시군구코드}.geojson이 있으면 API를 부르지 않고 쓴다(scripts/build_boundaries.py가 만든다).
  2D데이터 API는 공공데이터포털에서 '공공저작물 출처표시(공공누리 제1유형)'(2026-12-01 확인) → 출처 표기와 함께 단순화본을 둔다.
  파일 형식: features마다 properties {level: 'sigungu'|'emd', code, name(전체 이름)}. 약 10m 단순화, 좌표 소수 5자리.
캐시: 파일이 없는 지역은 실행 중에 받아 호출 측이 넘기는 dict(세션)에만 둔다.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

DATA_URL = "https://api.vworld.kr/req/data"
STATIC_DIR = Path(__file__).resolve().parents[1] / "data" / "boundaries"
TIMEOUT = 30
PAGE_SIZE = 1000
MAX_ATTEMPTS = 4
RETRY_WAIT = wait_exponential(multiplier=1, min=1, max=8)

SIGUNGU, EMD, RI = "LT_C_ADSIGG_INFO", "LT_C_ADEMD_INFO", "LT_C_ADRI_INFO"
CODE_FIELD = {SIGUNGU: "sig_cd", EMD: "emd_cd", RI: "li_cd"}
NAME_FIELD = {SIGUNGU: "sig_kor_nm", EMD: "emd_kor_nm", RI: "li_kor_nm"}


class BoundaryError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(f"브이월드 2D 데이터 오류({code}): {message}")
        self.code = code


class _Retryable(BoundaryError):
    pass


def data_key() -> str:
    load_dotenv()
    key = (os.environ.get("VWORLD_DATA_KEY") or "").strip()
    if not key:
        raise BoundaryError("NO_KEY", ".env에 VWORLD_DATA_KEY가 없습니다.")
    return key


def empty_fc() -> dict:
    return {"type": "FeatureCollection", "features": []}


def _get(session: requests.Session, params: dict) -> dict:
    for attempt in Retrying(
        retry=retry_if_exception_type((_Retryable, requests.Timeout, requests.ConnectionError)),
        stop=stop_after_attempt(MAX_ATTEMPTS),
        wait=RETRY_WAIT,
        reraise=True,
    ):
        with attempt:
            r = session.get(DATA_URL, params=params, timeout=TIMEOUT)
            if r.status_code >= 500:
                raise _Retryable(str(r.status_code), "서버 오류")
            try:
                return r.json().get("response") or {}
            except ValueError as e:
                raise _Retryable("PARSE", f"JSON이 아닌 응답(HTTP {r.status_code})") from e
    raise AssertionError("unreachable")


def fetch_layer(
    layer: str,
    attr_filter: str,
    *,
    code_prefix: str | None = None,
    cache: dict | None = None,
    session: requests.Session | None = None,
    key: str | None = None,
) -> dict:
    """레이어 조회 → FeatureCollection. code_prefix가 있으면 코드 앞자리로 다시 거른다(like 부분 일치 보정)."""
    ck = (layer, attr_filter, code_prefix)
    if cache is not None and ck in cache:
        return cache[ck]
    key = key or data_key()
    session = session or requests.Session()
    features: list[dict] = []
    page = 1
    while True:
        resp = _get(
            session,
            {
                "service": "data",
                "request": "GetFeature",
                "data": layer,
                "format": "json",
                "geometry": "true",
                "attribute": "true",
                "crs": "EPSG:4326",
                "attrFilter": attr_filter,
                "size": str(PAGE_SIZE),
                "page": str(page),
                "key": key,
            },
        )
        status = resp.get("status")
        if status == "NOT_FOUND":
            break
        if status != "OK":
            err = resp.get("error") or {}
            raise BoundaryError(str(err.get("code") or status), str(err.get("text") or ""))
        fc = (resp.get("result") or {}).get("featureCollection") or {}
        features += fc.get("features") or []
        total_pages = int(((resp.get("page") or {}).get("total")) or 1)
        if page >= total_pages:
            break
        page += 1
    if code_prefix:
        field = CODE_FIELD[layer]
        features = [f for f in features if str(f.get("properties", {}).get(field, "")).startswith(code_prefix)]
    out = {"type": "FeatureCollection", "features": features}
    if cache is not None:
        cache[ck] = out
    return out


def _rdp(points: list, eps: float) -> list:
    """더글라스-포이커(평면 좌표, 미터)."""
    if len(points) < 3:
        return points
    (x1, y1), (x2, y2) = points[0], points[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = math.hypot(dx, dy) or 1e-12
    far, i_far = -1.0, 0
    for i in range(1, len(points) - 1):
        x, y = points[i]
        d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / norm if (dx or dy) else math.hypot(x - x1, y - y1)
        if d > far:
            far, i_far = d, i
    if far <= eps:
        return [points[0], points[-1]]
    return _rdp(points[: i_far + 1], eps)[:-1] + _rdp(points[i_far:], eps)


def _simplify_ring(ring: list, tolerance_m: float, digits: int) -> list:
    lat0 = sum(p[1] for p in ring) / len(ring)
    kx, ky = 111_320 * math.cos(math.radians(lat0)), 110_540  # 경위도 1도 ≈ 미터
    pts = [(p[0] * kx, p[1] * ky) for p in ring]
    keep = _rdp(pts[:-1], tolerance_m) + [pts[-1]] if len(pts) > 4 else pts  # 닫힌 링: 마지막 점은 첫 점과 같다
    out = [[round(x / kx, digits), round(y / ky, digits)] for x, y in keep]
    if len(out) < 4:  # 다각형이 사라지지 않게 원래 링(반올림만)
        out = [[round(p[0], digits), round(p[1], digits)] for p in ring]
    out[-1] = out[0]
    return out


def _area_m2(ring: list) -> float:
    lat0 = sum(p[1] for p in ring) / len(ring)
    kx, ky = 111_320 * math.cos(math.radians(lat0)), 110_540
    return abs(sum(x1 * kx * y2 * ky - x2 * kx * y1 * ky for (x1, y1), (x2, y2) in zip(ring, ring[1:]))) / 2


def simplify(fc: dict, tolerance_m: float = 10.0, digits: int = 5) -> dict:
    """FeatureCollection(Polygon/MultiPolygon)을 단순화한 사본.

    지도에서 보이지 않을 만큼 작은 조각((5×허용 오차)² 미만: 10m면 50m×50m)은 버린다: 구멍, 그리고 여러 조각 중 작은 섬.
    다각형마다 가장 큰 조각은 크기와 상관없이 남긴다(경계가 사라지지 않게).
    """
    min_area = (5 * tolerance_m) ** 2

    def poly(rings):
        rings = rings[:1] + [h for h in rings[1:] if _area_m2(h) >= min_area]
        return [_simplify_ring(r, tolerance_m, digits) for r in rings]

    feats = []
    for f in fc.get("features", []):
        g = f.get("geometry") or {}
        if g.get("type") == "Polygon":
            g = {"type": "Polygon", "coordinates": poly(g["coordinates"])}
        elif g.get("type") == "MultiPolygon":
            parts = g["coordinates"]
            big = max(range(len(parts)), key=lambda i: _area_m2(parts[i][0])) if parts else 0
            kept = [p for i, p in enumerate(parts) if i == big or _area_m2(p[0]) >= min_area]
            g = {"type": "MultiPolygon", "coordinates": [poly(p) for p in kept]}
        feats.append({"type": "Feature", "properties": f.get("properties", {}), "geometry": g})
    return {"type": "FeatureCollection", "features": feats}


def static_layer(sigungu_cd: str) -> dict | None:
    """정적 경계 파일 → {'sigungu': FC, 'emd': FC}(기존 속성 이름으로). 없으면 None."""
    path = STATIC_DIR / f"{sigungu_cd}.geojson"
    if not path.exists():
        return None
    feats = json.loads(path.read_text(encoding="utf-8")).get("features", [])
    out = {"sigungu": [], "emd": []}
    for f in feats:
        p = f.get("properties", {})
        if p.get("level") == "sigungu":
            props = {"sig_cd": p["code"], "sig_kor_nm": p["name"].split()[-1], "full_nm": p["name"]}
        else:
            props = {"emd_cd": p["code"], "emd_kor_nm": p["name"].split()[-1], "full_nm": p["name"]}
        out[p.get("level", "emd")].append({"type": "Feature", "properties": props, "geometry": f["geometry"]})
    return {k: {"type": "FeatureCollection", "features": v} for k, v in out.items()}


def sigungu_boundary(sigungu_cd: str, **kw) -> dict:
    s = static_layer(sigungu_cd)
    return s["sigungu"] if s and s["sigungu"]["features"] else fetch_layer(SIGUNGU, f"sig_cd:=:{sigungu_cd}", **kw)


def emd_boundaries(sigungu_cd: str, **kw) -> dict:
    """시군구 안의 읍면동 경계 전체(정적 파일이 있으면 그것)."""
    s = static_layer(sigungu_cd)
    return s["emd"] if s and s["emd"]["features"] else fetch_layer(EMD, f"emd_cd:like:{sigungu_cd}", code_prefix=sigungu_cd, **kw)


def ri_boundaries(emd_cd: str, **kw) -> dict:
    """읍·면(8자리) 안의 리 경계."""
    return fetch_layer(RI, f"li_cd:like:{emd_cd}", code_prefix=emd_cd, **kw)


def emd_code(sigungu_cd: str, bjdong_cd: str) -> str:
    """대장 법정동(5자리) → 읍면동 경계 코드(8자리)."""
    return f"{sigungu_cd}{bjdong_cd[:3]}"
