"""법정동 경계 경량 GeoJSON 만들기: 브이월드 2D데이터 API → 단순화(약 10m) → data/boundaries/{시군구코드}.geojson.

출처: 국토교통부 브이월드 2D데이터 API(공공데이터포털 '공공저작물 출처표시(공공누리 제1유형)', 2026-12-01 확인).
지도에 '경계: 브이월드' 출처를 표기한다. 파일이 100KB를 넘으면 허용 오차를 1.5배씩 키워(최대 80m) 다시 만든다.

사용:
  .venv/bin/python scripts/build_boundaries.py --sgg 11110 11140 --dry-run   # 크기만 보고(파일을 쓰지 않음)
  .venv/bin/python scripts/build_boundaries.py --sgg 11110 11140
  .venv/bin/python scripts/build_boundaries.py --all-with-data             # 조례·공고가 있는 시·군·구 전부
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import boundaries, ordinances, regions  # noqa: E402
from core.notices import load_notices  # noqa: E402

FILE_BUDGET = 100_000  # 전체 15MB 안에 들게(섬이 많은 군도 허용 오차를 키워 줄인다)


def build(sigungu_cd: str, tolerance_m: float) -> bytes:
    """한 시·군·구 파일 내용. 넘치면 허용 오차를 1.5배씩 키운다(최대 80m)."""
    sig = boundaries.fetch_layer(boundaries.SIGUNGU, f"sig_cd:=:{sigungu_cd}")
    emd = boundaries.fetch_layer(boundaries.EMD, f"emd_cd:like:{sigungu_cd}", code_prefix=sigungu_cd)
    name = regions.name_of(sigungu_cd) or sigungu_cd
    tol = tolerance_m
    while True:
        feats = []
        for level, fc, code_f, name_f in (("sigungu", sig, "sig_cd", None), ("emd", emd, "emd_cd", "emd_kor_nm")):
            for f in boundaries.simplify(fc, tol)["features"]:
                p = f["properties"]
                full = name if level == "sigungu" else f"{name} {p.get(name_f, '')}".strip()
                feats.append({"type": "Feature", "properties": {"level": level, "code": str(p[code_f]), "name": full},
                              "geometry": f["geometry"]})
        body = json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")).encode()
        if len(body) <= FILE_BUDGET or tol >= 80:
            return body
        tol *= 1.5


def codes_with_data() -> list[str]:
    out = {c for n in load_notices() for c in n.sigungu_codes}
    for sido in regions.list_sido():
        out |= {c for c, _ in regions.list_sigungu(sido) if ordinances.get_ordinance(c)}
    return sorted(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sgg", nargs="*", default=[], help="시군구코드(5자리)")
    ap.add_argument("--all-with-data", action="store_true", help="조례·공고가 있는 시·군·구 전부")
    ap.add_argument("--tolerance", type=float, default=10.0, help="단순화 허용 오차(m)")
    ap.add_argument("--dry-run", action="store_true", help="크기만 보고하고 파일은 쓰지 않는다")
    args = ap.parse_args()
    codes = sorted(set(args.sgg) | (set(codes_with_data()) if args.all_with_data else set()))
    total = 0
    for code in codes:
        body = build(code, args.tolerance)
        total += len(body)
        if not args.dry_run:
            boundaries.STATIC_DIR.mkdir(parents=True, exist_ok=True)
            (boundaries.STATIC_DIR / f"{code}.geojson").write_bytes(body)
        print(f"{code} {regions.name_of(code)}: {len(body) / 1024:.0f}KB")
    print(f"합계 {len(codes)}곳 {total / 1024 / 1024:.2f}MB" + (" (dry-run: 파일을 쓰지 않음)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
