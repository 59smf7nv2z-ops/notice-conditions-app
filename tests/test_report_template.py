"""보고서 틀(core/report.py): LLM에 보내는 집계(주소·PK 없음), 틀 모양 검증, 틀 구조를 그대로 따르는 순수 docx."""

import json
from datetime import date

import pandas as pd
import pytest

from core import doc_parse as dp
from core import report, targets
from core.llm import factory
from core.llm.base import Usage
from core.llm.mock import MockProvider
from core.llm.schemas import BlockFill, ReportPlanOut
from tests.test_doc_parse import docx_bytes


def report_input() -> report.ReportInput:
    df = pd.DataFrame([
        {"status": "CANDIDATE", "platPlc": "가상시 가상동 1번지", "mgmBldrgstPk": "PK0001", "bjdongCd": "10100", "check_reasons": []},
        {"status": "NEEDS_CHECK", "platPlc": "가상시 가상동 2번지", "mgmBldrgstPk": "PK0002", "bjdongCd": "10100",
         "check_reasons": ["NO_APPROVAL_DATE"]},
        {"status": "NOT_ELIGIBLE", "platPlc": "가상시 가상동 3번지", "mgmBldrgstPk": "PK0003", "bjdongCd": "10200", "check_reasons": []},
    ])
    chosen = df.iloc[:2]
    return report.ReportInput(
        region="가상시 가상구", eval_date=date(2026, 12, 2), all_df=df, filtered=2, chosen=chosen,
        by_method={targets.SMS: chosen, targets.EMAIL: chosen.iloc[:0]}, filters=["판정 상태: 1차 후보"], templates={},
        dong_names={"10100": "가상동", "10200": "나라동"},
    )


def test_facts_have_no_addresses():
    f = report.facts(report_input())
    raw = json.dumps(f, ensure_ascii=False)
    assert "번지" not in raw and "PK000" not in raw
    assert f["상태별 건수"]["확인필요"] == 1 and f["발송 대상"]["문자"] == 2 and f["읍·면·동별"]["가상동"]["조회"] == 2


class Fake:
    name = "fake"

    def __init__(self, out):
        self.out, self.parts = out, None

    def generate_json(self, system, parts, schema):
        self.parts = parts
        return self.out, Usage("fake", "fake")


def test_plan_llm_validates_shape():
    doc = dp.parse("틀.docx", docx_bytes())  # heading, para, table(3x3), para
    out = ReportPlanOut(blocks=[
        BlockFill(i=1, text="이번 점검 대상은 2건입니다.", rows=[]),
        BlockFill(i=2, text="", rows=[["a", "b"]]),  # 표 크기가 틀과 다르다
        BlockFill(i=99, text="없는 블록", rows=[]),
    ])
    p = Fake(out)
    filled, warnings, used = report.plan_llm(doc, report.facts(report_input()), "짧게", p)
    assert used and filled.blocks[1].text == "이번 점검 대상은 2건입니다."
    assert filled.blocks[2].rows == doc.blocks[2].rows  # 틀 원문 유지
    assert any("3번째" in w for w in warnings) and any("99" in w for w in warnings)
    sent = p.parts[0].text
    assert "짧게" in sent and "번지" not in sent


def test_render_docx_mirrors_structure():
    doc = dp.parse("틀.docx", docx_bytes())
    again = dp.parse("결과.docx", report.render_docx(doc, "보고서"))
    assert [b.kind for b in again.blocks] == ["heading"] + [b.kind for b in doc.blocks]  # 맨 위 제목 + 틀 순서
    t0, t1 = doc.blocks[2], next(b for b in again.blocks if b.kind == "table")
    assert len(t1.rows) == len(t0.rows) and all(len(a) == len(b) for a, b in zip(t0.rows, t1.rows))


def test_render_without_llm(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("보고서 파일 만들기에서 LLM을 불렀습니다")

    monkeypatch.setattr(factory, "get_provider", boom)
    assert report.render_docx(dp.parse("틀.docx", docx_bytes()), "보고서")[:2] == b"PK"


def test_mock_plan_fills_paragraphs_and_keeps_tables():
    doc = dp.parse("틀.docx", docx_bytes())
    filled, warnings, used = report.plan_llm(doc, report.facts(report_input()), "", MockProvider())
    assert not used and not warnings
    assert filled.blocks[1].text.startswith("[샘플]") and filled.blocks[2].rows != doc.blocks[2].rows
    assert len(filled.blocks[2].rows) == len(doc.blocks[2].rows)


@pytest.mark.live
def test_real_llm_fills_template_shape(monkeypatch):
    """실제 LLM으로 보고서 틀 채우기(비용 발생). 실행: pytest -m live tests/test_report_template.py -k real_llm"""
    from dotenv import dotenv_values

    for k, v in dotenv_values().items():  # 이 테스트 안에서만 .env 값을 쓴다(다른 테스트로 새지 않게)
        if k.startswith(("LLM_", "ANTHROPIC_", "GEMINI_")) and v:
            monkeypatch.setenv(k, v)
    provider = factory.get_provider("write")
    if getattr(provider, "name", "") == "mock":
        pytest.skip("LLM 키·모델 설정 없음")
    doc = dp.parse("틀.docx", docx_bytes())
    filled, warnings, used = report.plan_llm(doc, report.facts(report_input()), "한 쪽 분량으로 짧게", provider)
    assert used and not warnings, warnings
    assert [b.kind for b in filled.blocks] == [b.kind for b in doc.blocks]
    assert filled.blocks[1].text != doc.blocks[1].text
