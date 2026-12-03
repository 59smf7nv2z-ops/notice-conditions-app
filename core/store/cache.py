"""외부 API 결과 캐시(api_cache 표). 다시 조회(refresh)할 때까지 쓰고, 갱신이 실패하면 예전 값을 지우지 않는다.

- 'bldg_title': 건축물대장 표제부, 법정동 하나 단위('{시군구}:{법정동}'). 소유자 정보는 원래 조회하지 않는다.
- 'bldg_lot': 필지 하나 단위('{시군구}:{법정동}:{대지구분}:{본번4}:{부번4}'). 그 동 전체가 저장돼 있으면 거기서 고른다.
- 'hunt': 공고 검색 후보 목록('{시군구}:{연도}'), notice_hunter.hunt가 쓴다. notice_hunter.CACHE_DAYS(7일)가 지나면 다시 찾는다.
- 'notice_extract': 글별 LLM 추출 결과('{시군구}:{연도}:{글 주소}'), notice_hunter.ExtractCache. 계정·게스트가 함께 쓴다.
- 지오코딩 결과는 여기에 넣지 않는다(지도 API 약관 → 세션·단기 캐시만).
"""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone

import pandas as pd

from core import building_api
from core.store import db


def get(namespace: str, key: str, max_age_days: float | None = None) -> tuple[str, str] | None:
    """(payload, fetched_at) 또는 None. max_age_days보다 오래된 값은 없는 것으로 본다(행은 다음 put이 덮는다)."""
    with db.connect() as conn:
        r = conn.execute("SELECT payload, fetched_at FROM api_cache WHERE namespace = ? AND cache_key = ?", (namespace, key)).fetchone()
    if r and max_age_days is not None:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(r["fetched_at"])
        if age.total_seconds() > max_age_days * 86400:
            return None
    return (r["payload"], r["fetched_at"]) if r else None


def put(namespace: str, key: str, payload: str) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO api_cache (namespace, cache_key, payload, fetched_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (namespace, cache_key) DO UPDATE SET payload = excluded.payload, fetched_at = excluded.fetched_at",
            (namespace, key, payload, db.now()),
        )


def fetched_at_dong(sigungu_cd: str, bjdong_cd: str) -> str | None:
    with db.connect() as conn:
        r = conn.execute(
            "SELECT fetched_at FROM api_cache WHERE namespace = 'bldg_title' AND cache_key = ?", (f"{sigungu_cd}:{bjdong_cd}",)
        ).fetchone()
    return r["fetched_at"] if r else None


def _ledger(hit: tuple[str, str]) -> building_api.DongResult:
    d = json.loads(hit[0])
    df = pd.read_json(io.StringIO(d["df"]), orient="split", dtype=False)  # dtype=False: '01010' 같은 코드를 숫자로 바꾸지 않는다
    return building_api.DongResult(df=df, total_count=len(df), api_calls=0, seconds=0.0,
                                   missing_fields=d["missing_fields"], warnings=d["warnings"])


def _put_ledger(namespace: str, key: str, r: building_api.DongResult) -> None:
    put(namespace, key, json.dumps(
        {"df": r.df.to_json(orient="split", force_ascii=False), "missing_fields": r.missing_fields, "warnings": r.warnings},
        ensure_ascii=False,
    ))


def fetch_dong_cached(sigungu_cd: str, bjdong_cd: str, refresh: bool = False, **kwargs) -> building_api.DongResult:
    """저장된 대장이 있으면 API를 부르지 않는다(api_calls=0). refresh면 새로 받아 덮어쓴다(실패하면 예외, 예전 값은 그대로)."""
    key = f"{sigungu_cd}:{bjdong_cd}"
    hit = None if refresh else get("bldg_title", key)
    if hit:
        return _ledger(hit)
    r = building_api.fetch_dong(sigungu_cd, bjdong_cd, **kwargs)
    _put_ledger("bldg_title", key, r)
    return r


def lot_cached(sigungu_cd: str, bjdong_cd: str, plat_gb: str, bun: int, ji: int, refresh: bool = False) -> building_api.DongResult:
    """필지 하나의 대장. 저장 순서: 이 필지('bldg_lot') → 그 동 전체('bldg_title')에서 고르기 → API(필지 조건) 후 'bldg_lot'에 저장."""
    p = building_api.lot_params(plat_gb, bun, ji)
    key = f"{sigungu_cd}:{bjdong_cd}:{p['platGbCd']}:{p['bun']}:{p['ji']}"
    hit = None if refresh else get("bldg_lot", key)
    if hit:
        return _ledger(hit)
    dong = None if refresh else get("bldg_title", f"{sigungu_cd}:{bjdong_cd}")
    if dong:
        r = _ledger(dong)
        df = r.df
        same = (df["platGbCd"].astype(str) == p["platGbCd"]) & (df["bun"].astype(str).str.zfill(4) == p["bun"]) \
            & (df["ji"].astype(str).str.zfill(4) == p["ji"])
        return building_api.DongResult(df=df[same].reset_index(drop=True), total_count=int(same.sum()), api_calls=0, seconds=0.0,
                                       missing_fields=r.missing_fields, warnings=r.warnings)
    r = building_api.fetch_lot(sigungu_cd, bjdong_cd, plat_gb, bun, ji)
    _put_ledger("bldg_lot", key, r)
    return r
