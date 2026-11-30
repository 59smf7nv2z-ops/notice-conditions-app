"""건축물대장 단건 조회 캐시 (SQLite, cache-aside).

- 경로: data/building_cache.db (BUILDING_CACHE_DB로 바꿀 수 있음)
- 저장 단위: 건물 하나(대장PK). 한 지번에 여러 동이 있으면 모두 남는다.
- 조회: 법정동 + 산 여부 + 본번 + 부번이 정확히 같은 건물만. 저장돼 있으면 API를 부르지 않는다.
- 대장에 없거나 API가 실패하면 아무것도 만들거나 저장하지 않고 알린다.
- 저장 내용을 자동으로 갱신하지는 않는다(동 단위 조회를 다시 하면 그 동은 새 값으로 바뀐다).
"""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Iterator, Literal

import pandas as pd

from core import building_api, regions
from core.evaluator import age_years

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "building_cache.db"

# 예전 표(building_cache)는 지어낸 값이 섞였을 수 있어 지운다
SCHEMA = """
drop table if exists building_cache;
create table if not exists building (
  lawd_cd text not null,
  pk text not null,
  bjdong_cd text not null,
  plat_gb text not null,
  bun integer not null,
  ji integer not null,
  address text not null,
  dong_name text,
  use_apr_day text,
  total_floors integer,
  total_area real,
  main_purpose text,
  structure text,
  created_at text not null,
  primary key (lawd_cd, pk)
);
create index if not exists building_lot on building (lawd_cd, bjdong_cd, plat_gb, bun, ji);
"""

COLUMNS = (
    "lawd_cd", "pk", "bjdong_cd", "plat_gb", "bun", "ji", "address", "dong_name",
    "use_apr_day", "total_floors", "total_area", "main_purpose", "structure", "created_at",
)
LOT = re.compile(r"^(.*?(?:동|리|가|로|읍|면|\)))\s*(산\s*)?(\d+)(?:\s*-\s*(\d+))?\s*(?:번지)?$")
HELP = "읍·면·동 이름과 지번을 입력해 주세요. 예: 청운동 12-3, 읍·면 지역은 읍·면부터 (도로명주소는 아직 지원하지 않습니다)"

Source = Literal["cache", "live"]


class BuildingNotFound(LookupError):
    pass


@dataclass(frozen=True)
class CacheRow:
    lawd_cd: str
    pk: str
    bjdong_cd: str
    plat_gb: str
    bun: int
    ji: int
    address: str
    dong_name: str | None
    use_apr_day: str | None
    total_floors: int | None
    total_area: float | None
    main_purpose: str | None
    structure: str | None
    created_at: str

    @property
    def building_age(self) -> int | None:
        """저장해 두지 않고 볼 때마다 오늘 기준으로 계산한다."""
        return age_years(self.use_apr_day, date.today())


@dataclass(frozen=True)
class BuildingSearchResult:
    source: Source
    api_calls: int
    rows: list[CacheRow]

    def as_dict(self) -> dict:
        rows = [{**asdict(r), "building_age": r.building_age} for r in self.rows]
        return {"source": self.source, "api_calls": self.api_calls, "rows": rows}


def db_path(path: Path | str | None = None) -> Path:
    if path is not None:
        return Path(path)
    env = (os.environ.get("BUILDING_CACHE_DB") or "").strip()
    return Path(env) if env else DEFAULT_DB


@contextmanager
def connect(path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    p = db_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _code(lawd_cd: str) -> str:
    return "".join(c for c in (lawd_cd or "") if c.isdigit())


def _to_row(r: sqlite3.Row) -> CacheRow:
    return CacheRow(**{c: r[c] for c in COLUMNS})


def count(lawd_cd: str, *, path: Path | str | None = None) -> int:
    with connect(path) as conn:
        return conn.execute("select count(*) from building where lawd_cd = ?", (_code(lawd_cd),)).fetchone()[0]


def list_by_lawd(lawd_cd: str, *, path: Path | str | None = None, limit: int = 500) -> list[CacheRow]:
    """관할(LAWD_CD)로 저장된 건물. 최근 저장순."""
    with connect(path) as conn:
        cur = conn.execute(
            "select * from building where lawd_cd = ? order by rowid desc limit ?", (_code(lawd_cd), limit)
        )
        return [_to_row(r) for r in cur.fetchall()]


def get_lot(lawd_cd: str, bjdong_cd: str, plat_gb: str, bun: int, ji: int, *, path: Path | str | None = None) -> list[CacheRow]:
    with connect(path) as conn:
        cur = conn.execute(
            "select * from building where lawd_cd=? and bjdong_cd=? and plat_gb=? and bun=? and ji=? order by dong_name, pk",
            (lawd_cd, bjdong_cd, plat_gb, bun, ji),
        )
        return [_to_row(r) for r in cur.fetchall()]


def _text(v: object) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    s = str(v).strip()
    return s or None


def _float(v: object) -> float | None:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(n) else n


def _int(v: object) -> int | None:
    n = _float(v)
    return None if n is None else int(n)


def from_title_row(lawd_cd: str, rec: dict) -> CacheRow | None:
    pk, bjd, address = _text(rec.get("mgmBldrgstPk")), _text(rec.get("bjdongCd")), _text(rec.get("platPlc"))
    bun = _int(_text(rec.get("bun")))
    ji = _int(_text(rec.get("ji")) or "0")
    if not (pk and bjd and address) or bun is None or ji is None:
        return None
    return CacheRow(
        lawd_cd=lawd_cd,
        pk=pk,
        bjdong_cd=bjd,
        plat_gb=_text(rec.get("platGbCd")) or "0",
        bun=bun,
        ji=ji,
        address=address,
        dong_name=_text(rec.get("dongNm")) or _text(rec.get("bldNm")),
        use_apr_day=_text(rec.get("useAprDay")),
        total_floors=_int(rec.get("grndFlrCnt")),
        total_area=_float(rec.get("totArea")),
        main_purpose=_text(rec.get("mainPurpsCdNm")) or _text(rec.get("etcPurps")),
        structure=_text(rec.get("strctCdNm")) or _text(rec.get("etcStrct")),
        created_at=datetime.now().isoformat(timespec="seconds"),
    )


def upsert_from_title_df(lawd_cd: str, df: pd.DataFrame, *, path: Path | str | None = None) -> int:
    """동 단위 조회 결과를 저장한다(그 동의 예전 저장분은 바꾼다). 저장한 건물 수."""
    rows = [r for r in (from_title_row(lawd_cd, rec) for rec in df.to_dict(orient="records")) if r]
    if not rows:
        return 0
    with connect(path) as conn:  # 한 번에 묶어 저장
        conn.executemany(
            "delete from building where lawd_cd = ? and bjdong_cd = ?",
            sorted({(r.lawd_cd, r.bjdong_cd) for r in rows}),
        )
        conn.executemany(
            f"insert or replace into building ({', '.join(COLUMNS)}) values ({', '.join('?' * len(COLUMNS))})",
            [tuple(getattr(r, c) for c in COLUMNS) for r in rows],
        )
    return len(rows)


def parse_lot(lawd_cd: str, address: str) -> tuple[str, str, int, int]:
    """주소 → (법정동코드, 대지구분, 본번, 부번). 관할 밖이거나 읽을 수 없으면 ValueError."""
    m = LOT.match(" ".join((address or "").split()))
    if not m:
        raise ValueError(HELP)
    head, san, bun, ji = m.groups()
    district = "".join(x for x in (regions.locate(lawd_cd) or ()) if x)
    found = []
    words = head.split()
    for bjd, name in regions.list_bjdong(lawd_cd):
        parts = name.split()
        if not parts or words[-len(parts):] != parts:  # 띄어쓰기 단위로 정확히 같아야 한다
            continue
        # 동 이름 앞에는 아무것도 없거나 관할 이름만 올 수 있다
        if all(w in district or w.rstrip("특별광역자치시도") in district for w in words[: -len(parts)]):
            found.append((len(parts), bjd))
    if not found:
        raise ValueError(f"로그인한 관할에서 읍·면·동을 찾지 못했습니다. {HELP}")
    return max(found)[1], "1" if san else "0", int(bun), int(ji or 0)


def search_building(
    lawd_cd: str,
    address: str,
    *,
    path: Path | str | None = None,
    fetch_dong: Callable[..., building_api.DongResult] | None = None,
) -> BuildingSearchResult:
    lawd = _code(lawd_cd)
    if len(lawd) != 5:
        raise ValueError("법정동코드(LAWD_CD)는 숫자 5자리여야 합니다.")
    if not (address or "").strip():
        raise ValueError("조회할 주소를 입력해 주세요.")
    lot = parse_lot(lawd, address)
    cached = get_lot(lawd, *lot, path=path)
    if cached:
        return BuildingSearchResult("cache", 0, cached)
    result = (fetch_dong or building_api.fetch_dong)(lawd, lot[0])  # 실패하면 예외를 그대로 올린다
    upsert_from_title_df(lawd, result.df, path=path)
    rows = get_lot(lawd, *lot, path=path)
    if not rows:
        raise BuildingNotFound("건축물대장에서 이 지번의 건물을 찾지 못했습니다.")
    return BuildingSearchResult("live", result.api_calls, rows)
