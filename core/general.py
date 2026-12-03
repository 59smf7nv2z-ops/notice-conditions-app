"""일반인용 예비 확인: 건물 한 필지의 대장 행 → 실무용과 같은 판정 엔진(core.evaluator.evaluate) → 일반인용 라벨.

화면(app/general/)은 이 결과만 그린다. 저장(saved_works kind='general_check')할 때는 to_payload()를 쓴다.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date

import pandas as pd

from core import evaluator
from core.address import Lot
from core.conditions import NoticeConditions
from core.ordinances import LEGAL_MIN_YEARS, OrdinanceConditions

LABEL = {  # 판정 상태 → 일반인에게 보이는 말(실무용 '1차 후보'·'소규모 노후 건축물'과 같은 판정)
    evaluator.CANDIDATE: "해당 가능",
    evaluator.NEEDS_CHECK: "확인 필요",
    evaluator.ORDINANCE_ONLY: "조례 기준만 해당",
    evaluator.NOT_ELIGIBLE: "해당 없음",
}
ORDER = (evaluator.CANDIDATE, evaluator.NEEDS_CHECK, evaluator.ORDINANCE_ONLY, evaluator.NOT_ELIGIBLE)
NOTICE_ONLY = "최종 선정은 지자체 심사로 정해집니다. 이 결과는 건축물대장 값으로 본 예비 확인입니다."


@dataclass
class BuildingCheck:
    name: str
    use: str
    structure: str
    approval: str  # 사용승인일 원문
    age: int | None
    floors: str
    area: str
    status: str
    label: str
    reason: str
    checks: list[dict] = field(default_factory=list)  # {조건, 기준, 대장값, 결과, 사유}


@dataclass
class GeneralResult:
    address: str
    sigungu_cd: str
    basis: str  # 'notice' | 'ordinance'
    basis_name: str  # 공고 이름 / 조례 이름 / 법정 기준
    eval_date: str
    buildings: list[BuildingCheck]

    @property
    def status(self) -> str | None:
        """여러 동 중 가장 앞선 상태(해당 가능 > 확인 필요 > …). 건물이 없으면 None."""
        got = {b.status for b in self.buildings}
        return next((s for s in ORDER if s in got), None)

    @property
    def label(self) -> str:
        return LABEL.get(self.status, "건물 없음")

    def to_payload(self) -> dict:
        return asdict(self)

    @classmethod
    def from_payload(cls, d: dict) -> GeneralResult:
        return cls(**{**d, "buildings": [BuildingCheck(**b) for b in d["buildings"]]})


def _text(v: object) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def _num(v: object, unit: str) -> str:
    return "" if v is None or pd.isna(v) else f"{float(v):,.0f}{unit}" if unit == "층" else f"{float(v):,.2f}{unit}"


def basis_name(notice: NoticeConditions | None, ordinance: OrdinanceConditions | None) -> str:
    if notice is not None:
        return f"공고 · {notice.program_name or notice.notice_id}"
    if ordinance is not None:
        return f"조례 · {ordinance.ordinance_name}"
    return f"법정 기준 · 사용승인 후 {LEGAL_MIN_YEARS}년 이상(이 지역 조례 자료 없음)"


def check_building(lot: Lot, df: pd.DataFrame, notice: NoticeConditions | None, ordinance: OrdinanceConditions | None,
                   eval_date: date) -> GeneralResult:
    """df: 그 필지의 대장 표제부(core.store.cache.lot_cached). 공고가 있으면 공고 기준, 없으면 조례(없으면 법정) 기준."""
    out = []
    if not df.empty:
        res = evaluator.evaluate(df, notice, ordinance, eval_date)
        detail = "notice_detail" if notice is not None else "ordinance_detail"
        for _, r in res.iterrows():
            name = " ".join(x for x in (_text(r.get("bldNm")), _text(r.get("dongNm"))) if x) or "(건물명 없음)"
            out.append(BuildingCheck(
                name=name + (" · 부속" if "부속" in _text(r.get("mainAtchGbCdNm")) else ""),
                use=_text(r.get("mainPurpsCdNm")) or _text(r.get("etcPurps")),
                structure=_text(r.get("strctCdNm")) or _text(r.get("etcStrct")),
                approval=_text(r.get("useAprDay")),
                age=None if pd.isna(r.get("age_years")) else int(r.get("age_years")),
                floors=_num(r.get("grndFlrCnt"), "층"), area=_num(r.get("totArea"), "㎡"),
                status=r["status"], label=LABEL[r["status"]], reason=_text(r.get("reason_text")),
                checks=list(r.get(detail) or []),
            ))
    out.sort(key=lambda b: ORDER.index(b.status))
    return GeneralResult(lot.address, lot.sigungu_cd, evaluator.basis_for(notice), basis_name(notice, ordinance),
                         eval_date.isoformat(), out)
