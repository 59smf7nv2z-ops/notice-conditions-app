"""주소 → 건축물대장 조회 단위(시군구·법정동코드 + 대지구분·본번·부번).

- 지번: '서울 종로구 청운동 12-3', '청운동 산 5', '당진시 송악읍 가학리 123번지'. 읍·면·동(리) 이름은 core/regions 검색으로 찾는다.
- 도로명: 지번으로 읽히지 않으면 jibun_of(주소) → 지번 주소 목록(네이버 지오코딩)으로 바꾼 뒤 다시 지번으로 읽는다.
  지오코딩 결과는 저장하지 않는다(지도 API 약관). 화면이 세션 동안만 기억한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from core import regions

NUM_RE = re.compile(r"^(산)?(\d+)(?:-(\d+))?(?:번지)?$")
HELP = "예: 서울 종로구 청운동 12-3 (지번) 또는 서울 종로구 자하문로 1 (도로명)"


class AddressError(ValueError):
    """주소를 하나의 필지로 정하지 못했다(메시지는 화면에 그대로 보인다)."""


@dataclass(frozen=True)
class Lot:
    sigungu_cd: str
    bjdong_cd: str
    plat_gb: str  # 대장 platGbCd: '0' 대지, '1' 산
    bun: int
    ji: int
    region: str  # '서울특별시 종로구 청운동'

    @property
    def address(self) -> str:
        return f"{self.region} {'산 ' if self.plat_gb == '1' else ''}{self.bun}" + (f"-{self.ji}" if self.ji else "")


def _tokens(text: str) -> list[str]:
    text = re.sub(r"\([^)]*\)", " ", text or "")  # '(청운동)' 같은 괄호 덧붙임은 뺀다
    toks = text.replace(",", " ").split()
    out = []
    for i, t in enumerate(toks):  # '산 12' → '산12'
        if t == "산" and i + 1 < len(toks) and toks[i + 1][:1].isdigit():
            continue
        out.append(("산" + t) if i and toks[i - 1] == "산" and t[:1].isdigit() else t)
    return out


def parse_jibun(text: str) -> Lot | None:
    """지번 주소 → Lot. 지번 모양이 아니면 None, 지번인데 동을 하나로 못 정하면 AddressError."""
    toks = _tokens(text)
    i = next((k for k, t in enumerate(toks) if NUM_RE.match(t)), None)
    if not i:  # 번지가 없거나 지역 이름 없이 번지만
        return None
    head, (san, bun, ji) = toks[:i], NUM_RE.match(toks[i]).groups()
    hits = {(h.sigungu_cd, h.bjdong_cd): h for h in regions.search(" ".join(head), limit=200)
            if h.bjdong_cd and h.label.rsplit(" ", 1)[-1] == head[-1]}
    if not hits:
        return None  # 마지막 낱말이 읍·면·동·리가 아님(도로명일 수 있다)
    if len(hits) > 1:
        names = ", ".join(sorted(h.label for h in hits.values())[:5])
        raise AddressError(f"같은 이름의 동이 여러 곳입니다({names}). 시·군·구까지 적어 주세요.")
    h = next(iter(hits.values()))
    return Lot(h.sigungu_cd, h.bjdong_cd, "1" if san else "0", int(bun), int(ji or 0), h.label)


def resolve(text: str, jibun_of: Callable[[str], list[str]] | None = None) -> Lot:
    """지번 또는 도로명 주소 → Lot. jibun_of가 없으면 도로명은 받지 않는다."""
    if not (text or "").strip():
        raise AddressError(f"주소를 입력하세요. {HELP}")
    lot = parse_jibun(text)
    if lot:
        return lot
    if jibun_of is None:
        raise AddressError(f"지번 주소로 읽지 못했습니다. 읍·면·동과 번지를 적어 주세요. {HELP}")
    found = list(dict.fromkeys(a for a in jibun_of(text.strip()) if a))
    if not found:
        raise AddressError(f"주소를 찾지 못했습니다. {HELP}")
    if len(found) > 1:
        raise AddressError(f"주소가 여러 곳으로 찾아집니다({', '.join(found[:3])}). 시·군·구까지 적어 주세요.")
    lot = parse_jibun(found[0])
    if lot is None:
        raise AddressError(f"찾은 주소({found[0]})의 지번을 읽지 못했습니다. 지번으로 입력해 주세요.")
    return lot
