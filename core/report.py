"""상급자 보고용 Word(.docx) 보고서. 메모리에서만 만든다(디스크에 저장하지 않는다).

- build: 틀 없이 기본 보고서. 숫자는 판정 결과와 담당자가 고른 대상에서 그대로 센다. AI는 쓰지 않는다.
- 보고서 틀: facts(LLM에 보내는 집계, 주소·PK 없음) → plan_llm(틀 블록별 내용, 모양 검증) → render_docx(순수, 틀 순서·표 크기 그대로).
"""

from __future__ import annotations

import copy
import io
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from core import doc_parse, letters, targets
from core.conditions import NoticeConditions
from core.evaluator import CANDIDATE, NEEDS_CHECK, REASON_TEXT, basis_for, label_of, status_labels
from core.export import _condition_rows
from core.ordinances import OrdinanceConditions

FONT = "맑은 고딕"
LIST_LIMIT = 200  # 붙임 목록에 싣는 최대 건수(전체 목록은 발송용 CSV)


@dataclass
class ReportInput:
    region: str
    eval_date: date
    all_df: pd.DataFrame  # 조회·판정 전체
    filtered: int  # 좁히기 조건을 통과한 건수
    chosen: pd.DataFrame  # 발송 대상으로 고른 건물(_method 열 없이)
    by_method: dict[str, pd.DataFrame]  # SMS/EMAIL → 건물
    filters: list[str]  # 좁히기 조건 설명
    templates: dict[str, str]  # SMS/EMAIL → 문구 틀
    notice: NoticeConditions | None = None
    ordinance: OrdinanceConditions | None = None
    notice_edited: bool = False
    test_mode: bool = False
    dong_names: dict[str, str] = field(default_factory=dict)
    failed_dongs: list[str] = field(default_factory=list)  # 동 이름
    title: str = "소규모 노후건축물 안전점검 안내 대상 선별 결과 보고"
    author: str = ""
    opinion: str = ""
    include_list: bool = True


def describe_filters(f: targets.Filters, dong_names: dict[str, str], basis: str = "notice") -> list[str]:
    """화면에서 적용한 좁히기 조건을 사람이 읽는 문장으로."""
    labels = status_labels(basis)
    lines = ["판정 상태: " + (", ".join(labels[s] for s in f.statuses) or "선택 없음")]
    for r in f.rules:
        kind = targets.FIELDS[r.name][1]
        if kind == "choice":
            if not r.values:
                continue
            labels = {"읍·면·동": dong_names, "확인필요 사유": REASON_TEXT}.get(r.name, {})
            what = ", ".join(labels.get(v, v) for v in r.values)
        elif kind == "number":
            parts = []
            if r.low is not None:
                parts.append(f"{r.low:g} 이상")
            if r.high is not None:
                parts.append(f"{r.high:g} 이하")
            if not parts:
                continue
            what = " ".join(parts)
        else:
            words = [w.strip() for w in r.text.split(",") if w.strip()]
            if not words:
                continue
            what = "'" + "', '".join(words) + "' 포함"
        lines.append(f"{r.name}: {what} → {'제외' if r.exclude else '해당 건물만'}")
    if f.pins is not None:
        lines.append("지도에서 추가한 건물만")
    return lines


def cautions(s: ReportInput) -> list[str]:
    """보고받는 사람이 알아야 할 한계. 해당하는 것만."""
    out = []
    if s.test_mode:
        out.append("다른 지역 공고를 적용한 시험용 결과입니다. 실제 업무에 사용할 수 없습니다.")
    if s.notice is None:
        out.append("공고 없이 조례 또는 법정 기준으로 판정했습니다.")
    else:
        if not s.notice.reviewed:
            out.append("공고에서 추출한 조건은 검수 전(미검수)입니다.")
        if s.notice_edited:
            out.append("담당자가 공고 조건을 화면에서 수정해 판정했습니다.")
        if letters.closed_line(s.notice, s.eval_date):
            out.append(f"접수가 마감된 공고입니다(마감 {s.notice.apply_end}).")
    if s.failed_dongs:
        out.append("조회에 실패해 집계에서 빠진 동: " + ", ".join(s.failed_dongs))
    check = int((s.chosen["status"] == NEEDS_CHECK).sum())
    if check:
        out.append(f"발송 대상 중 {check:,}건은 '확인필요'로, 자격이 확정되지 않았습니다.")
    dup = int(targets.column(s.chosen, "platPlc").duplicated().sum())
    if dup:
        out.append(f"발송 대상에 지번주소가 겹치는 건물이 {dup:,}건 있습니다.")
    out.append("결과는 건축물대장에 근거한 자격 후보이며, 최종 선정은 담당자·위원회가 합니다.")
    return out


def _font(style) -> None:
    style.font.name = FONT
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)


def _table(doc, header: list[str], rows: list[list[object]], widths: list[int]) -> None:
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.autofit = False
    head = t.rows[0]
    repeat = OxmlElement("w:tblHeader")  # 쪽이 넘어가면 머리행 반복
    head._tr.get_or_add_trPr().append(repeat)
    for i, values in enumerate([header, *rows]):
        cells = head.cells if i == 0 else t.add_row().cells
        for cell, value, w in zip(cells, values, widths):
            cell.width = Mm(w)
            cell.text = str(value)
            if i == 0:
                cell.paragraphs[0].runs[0].bold = True
                shade = OxmlElement("w:shd")
                shade.set(qn("w:val"), "clear")
                shade.set(qn("w:fill"), "D9E2F3")
                cell._tc.get_or_add_tcPr().append(shade)
    for col, w in zip(t.columns, widths):
        col.width = Mm(w)


def _clean(text: str) -> str:
    """Word 파일에 넣을 수 없는 제어문자를 뺀다."""
    return "".join(c for c in text if c in "\n\t" or ord(c) >= 32)


def _new_doc():
    """A4, 여백, 한글 글꼴을 맞춘 빈 문서."""
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(20)
    sec.top_margin = sec.bottom_margin = Mm(18)
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3", "Heading 4", "List Bullet"):
        _font(doc.styles[name])
    doc.styles["Normal"].font.size = Pt(10)
    return doc


def build(s: ReportInput) -> bytes:
    doc = _new_doc()

    doc.styles["Title"].font.size = Pt(18)
    title = doc.add_heading(_clean(s.title), 0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta = f"판정 기준일 {s.eval_date.isoformat()}"
    if s.author.strip():
        meta += f"   |   작성 {_clean(s.author.strip())}"
    doc.add_paragraph(meta).alignment = WD_ALIGN_PARAGRAPH.RIGHT

    n, o = s.notice, s.ordinance
    cand = status_labels(basis_for(n))[CANDIDATE]  # 공고 기준 '1차 후보', 조례 기준 '소규모 노후 건축물'
    total = len(s.all_df)
    status = s.all_df["status"].value_counts().to_dict()
    sms, email = len(s.by_method.get(targets.SMS, [])), len(s.by_method.get(targets.EMAIL, []))

    doc.add_heading("1. 요약", 1)
    for line in (
        f"{s.region} 건축물 {total:,}건을 대조해 {cand} {status.get(CANDIDATE, 0):,}건, "
        f"확인필요 {status.get(NEEDS_CHECK, 0):,}건을 선별했습니다.",
        f"안내 발송 대상은 {len(s.chosen):,}건(문자 {sms:,}건, 이메일 {email:,}건)입니다. 아직 발송하지 않았습니다.",
    ):
        doc.add_paragraph(line, style="List Bullet")

    doc.add_heading("2. 사업 개요", 1)
    period = f"{n.apply_start or '?'} ~ {n.apply_end or '?'}" if n else "-"
    _table(doc, ["항목", "내용"], [
        ["대상 지역", s.region],
        ["공고", (n.program_name or n.notice_id) if n else "없음"],
        ["접수기간", period],
        ["조례", o.ordinance_name if o else "없음"],
    ], [35, 135])

    doc.add_heading("3. 판정 기준", 1)
    conds = [
        [r["조건"], r["공고 기준"] or "-", r["조례 기준"] or "-"]
        for r in _condition_rows(n, o)
        if r["조건"] != "조례 조문" and (r["공고 기준"] or r["조례 기준"])
    ]
    _table(doc, ["조건", "공고 기준", "조례 기준"], conds, [32, 69, 69])

    doc.add_heading("4. 판정 결과", 1)
    _table(doc, ["상태", "건수", "비율"], [
        [label, f"{status.get(code, 0):,}", f"{status.get(code, 0) / total:.1%}" if total else "-"]
        for code, label in status_labels(basis_for(s.notice)).items()
    ] + [["합계", f"{total:,}", "100.0%" if total else "-"]], [70, 50, 50])
    reasons = Counter(
        c for row in s.all_df.loc[s.all_df["status"] == NEEDS_CHECK, "check_reasons"] for c in (row or [])
    )
    if reasons:
        doc.add_paragraph("확인필요 사유(건물 하나에 여러 사유가 있을 수 있음)").paragraph_format.space_before = Pt(10)
        _table(doc, ["사유", "건수"], [[REASON_TEXT.get(c, c), f"{v:,}"] for c, v in reasons.most_common()], [135, 35])

    doc.add_heading("5. 안내 대상 선정", 1)
    sendable = int(s.all_df["status"].isin(targets.SENDABLE).sum())
    _table(doc, ["단계", "건수"], [
        ["조회", f"{total:,}"],
        [f"안내 가능({cand} + 확인필요)", f"{sendable:,}"],
        ["좁히기 조건 적용", f"{s.filtered:,}"],
        ["담당자 선택(발송 대상)", f"{len(s.chosen):,}"],
    ], [135, 35])
    doc.add_paragraph("적용한 조건").paragraph_format.space_before = Pt(10)
    for line in s.filters:
        doc.add_paragraph(_clean(line), style="List Bullet")

    if "bjdongCd" in s.all_df.columns:
        doc.add_heading("6. 읍·면·동별 현황", 1)
        dong_all = targets.column(s.all_df, "bjdongCd")
        dong_chosen = targets.column(s.chosen, "bjdongCd").value_counts().to_dict()
        rows = []
        for code in sorted(dong_all.unique()):
            st_ = s.all_df.loc[dong_all == code, "status"]
            rows.append([
                s.dong_names.get(code, code), f"{len(st_):,}", f"{int((st_ == CANDIDATE).sum()):,}",
                f"{int((st_ == NEEDS_CHECK).sum()):,}", f"{dong_chosen.get(code, 0):,}",
            ])
        _table(doc, ["읍·면·동", "조회", cand, "확인필요", "발송 대상"], rows, [50, 30, 30, 30, 30])

    doc.add_heading("7. 유의사항", 1)
    for line in cautions(s):
        doc.add_paragraph(line, style="List Bullet")

    if s.opinion.strip():
        doc.add_heading("8. 담당자 의견", 1)
        doc.add_paragraph(_clean(s.opinion.strip()))

    doc.add_page_break()
    doc.add_heading("붙임 1. 안내문 문구(틀)", 1)
    doc.add_paragraph("{{ }} 부분은 발송 파일에서 건물·공고 값으로 바뀝니다.")
    for method, text in s.templates.items():
        p = doc.add_paragraph()
        p.add_run(targets.METHOD_LABEL[method]).bold = True
        _table(doc, ["문구"], [[_clean(text)]], [170])

    if s.include_list:
        doc.add_heading("붙임 2. 발송 대상 목록", 1)
        shown = s.chosen.head(LIST_LIMIT)
        if len(s.chosen) > LIST_LIMIT:
            doc.add_paragraph(
                f"전체 {len(s.chosen):,}건 중 지번주소 순 {LIST_LIMIT}건만 실었습니다. 전체 목록은 발송용 CSV를 확인하세요."
            )
        method_of = {
            pk: targets.METHOD_LABEL[m] for m, g in s.by_method.items() for pk in targets.column(g, targets.PK)
        }
        rows = [
            [i, _clean(str(r.get("platPlc") or "")), label_of(r),
             method_of.get(str(r.get(targets.PK) or "").strip(), "")]
            for i, r in enumerate(shown.to_dict("records"), 1)
        ]
        _table(doc, ["번호", "지번주소", "판정상태", "방법"], rows, [14, 106, 28, 22])

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- 보고서 틀(LLM 작성 → 순수 docx)


def facts(s: ReportInput) -> dict:
    """LLM에 보내는 집계. 개별 건물(주소·대장PK)은 넣지 않는다."""
    labels = status_labels(basis_for(s.notice))
    counts = s.all_df["status"].value_counts().to_dict()
    n, o = s.notice, s.ordinance
    dong: dict[str, dict] = {}
    if "bjdongCd" in s.all_df.columns:
        codes = targets.column(s.all_df, "bjdongCd")
        chosen = targets.column(s.chosen, "bjdongCd").value_counts().to_dict()
        for code in sorted(codes.unique()):
            st_ = s.all_df.loc[codes == code, "status"]
            dong[s.dong_names.get(code, code)] = {"조회": len(st_), labels[CANDIDATE]: int((st_ == CANDIDATE).sum()),
                                                  "확인필요": int((st_ == NEEDS_CHECK).sum()), "발송 대상": chosen.get(code, 0)}
    reasons = Counter(c for row in s.all_df.loc[s.all_df["status"] == NEEDS_CHECK, "check_reasons"] for c in (row or []))
    return {
        "지역": s.region,
        "판정 기준일": s.eval_date.isoformat(),
        "판정 근거": "공고" if n else ("조례" if o else "법정 기준(사용승인 후 30년)"),
        "공고": {"사업명": n.program_name or n.notice_id, "접수기간": f"{n.apply_start or '?'} ~ {n.apply_end or '?'}",
                "검수": "검수 완료" if n.reviewed else "미검수"} if n else None,
        "조례": o.ordinance_name if o else None,
        "합계": len(s.all_df),
        "상태별 건수": {label: int(counts.get(code, 0)) for code, label in labels.items()},
        "확인필요 사유": {REASON_TEXT.get(c, c): v for c, v in reasons.most_common()},
        "좁히기 조건": s.filters,
        "조건 적용 건수": s.filtered,
        "발송 대상": {"합계": len(s.chosen), "문자": len(s.by_method.get(targets.SMS, [])),
                   "이메일": len(s.by_method.get(targets.EMAIL, []))},
        "읍·면·동별": dong,
        "유의사항": cautions(s),
    }


def plan_llm(doc: doc_parse.Doc, facts_: dict, direction: str, provider) -> tuple[doc_parse.Doc, list[str], bool]:
    """틀 블록마다 채울 내용을 LLM에 받는다. 반환: (채운 문서, 경고, 실제 LLM 사용 여부).

    틀에 없는 블록은 버리고, 표는 행·열 수가 틀과 같을 때만 쓴다(아니면 틀 원문). 실패하면 틀 그대로.
    """
    from core.llm import prompts, usage_log
    from core.llm.base import LLMError, Part, doc_hash
    from core.llm.schemas import ReportPlanOut

    blocks = [{"i": i, "kind": b.kind, **({"rows": b.rows} if b.kind == "table" else {"text": b.text})}
              for i, b in enumerate(doc.blocks)]
    prompt = "\n".join([
        "집계(JSON):", json.dumps(facts_, ensure_ascii=False),
        "담당자가 적은 작성 방향:", direction.strip() or "(없음)",
        prompts.REPORT_BLOCKS_MARK + json.dumps(blocks, ensure_ascii=False),
    ])
    part = Part.of_text(prompt)
    try:
        out, usage = provider.generate_json(prompts.REPORT_SYSTEM, [part], ReportPlanOut)
    except LLMError as e:
        return doc, [f"AI 작성 실패({e}). 틀 원문을 그대로 둡니다."], False
    used = getattr(provider, "name", "") != "mock"
    if used:
        usage_log.record(usage, "report", doc_hash([part]))
    new, warnings = copy.deepcopy(doc.blocks), []
    for f in out.blocks:
        if not 0 <= f.i < len(new):
            warnings.append(f"AI가 틀에 없는 블록({f.i})을 썼습니다. 버립니다.")
            continue
        b = new[f.i]
        if b.kind == "table":
            if len(f.rows) == len(b.rows) and all(len(x) == len(y) for x, y in zip(f.rows, b.rows)):
                b.rows = [[str(c) for c in r] for r in f.rows]
            else:
                warnings.append(f"{f.i + 1}번째 블록(표): 행·열 수가 틀과 달라 틀 원문을 둡니다.")
        elif f.text.strip():
            b.text = f.text.strip()
    return doc_parse.Doc(new, list(doc.warnings)), warnings, used


def render_docx(doc: doc_parse.Doc, title: str) -> bytes:
    """틀 순서대로 제목·문단·표(같은 행·열)를 그린다. LLM을 부르지 않는다."""
    d = _new_doc()
    d.styles["Title"].font.size = Pt(18)
    d.add_heading(_clean(title), 0).alignment = WD_ALIGN_PARAGRAPH.CENTER
    for b in doc.blocks:
        if b.kind == "heading":
            d.add_heading(_clean(b.text), min(max(b.level, 1), 4))
        elif b.kind == "para":
            d.add_paragraph(_clean(b.text))
        elif b.rows:
            cols = max(len(r) for r in b.rows)
            t = d.add_table(rows=len(b.rows), cols=cols)
            t.style = "Table Grid"
            for r, values in zip(t.rows, b.rows):
                for cell, v in zip(r.cells, values + [""] * (cols - len(values))):
                    cell.text = _clean(str(v))
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
