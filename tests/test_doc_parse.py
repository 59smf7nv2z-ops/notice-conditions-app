"""문서 구조 읽기(core/doc_parse.py): 제목·문단·표 순서, 병합 칸을 지킨 표 격자, HWP는 soffice 변환, 한도."""

import io
import zipfile

import pytest
from docx import Document

from core import doc_parse as dp

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def docx_bytes() -> bytes:
    d = Document()
    d.add_heading("1. 추진 개요", level=1)
    d.add_paragraph("소규모 노후 건축물 안전점검 결과를 보고합니다.")
    t = d.add_table(rows=3, cols=3)
    for r in range(3):
        for c in range(3):
            t.cell(r, c).text = f"r{r}c{c}"
    t.cell(0, 0).merge(t.cell(0, 1))  # 가로 병합
    t.cell(1, 2).merge(t.cell(2, 2))  # 세로 병합
    d.add_paragraph("끝.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def hwpx_bytes() -> bytes:
    def tc(text, row, col, rs=1, cs=1):
        return (f'<hp:tc><hp:subList><hp:p><hp:run><hp:t>{text}</hp:t></hp:run></hp:p></hp:subList>'
                f'<hp:cellAddr colAddr="{col}" rowAddr="{row}"/><hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/></hp:tc>')
    tbl = ('<hp:tbl rowCnt="2" colCnt="3">'
           f'<hp:tr>{tc("구분", 0, 0, rs=2)}{tc("건수", 0, 1, cs=2)}</hp:tr>'
           f'<hp:tr>{tc("후보", 1, 1)}{tc("확인", 1, 2)}</hp:tr></hp:tbl>')
    xml = (f'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="{HP}">'
           '<hp:p><hp:run><hp:t>보고 제목</hp:t></hp:run></hp:p>'
           f'<hp:p><hp:run>{tbl}</hp:run></hp:p>'
           '<hp:p><hp:run><hp:t>맺음말</hp:t></hp:run></hp:p></hs:sec>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("Contents/section0.xml", xml)
    return buf.getvalue()


def kinds(doc):
    return [b.kind for b in doc.blocks]


def test_docx_headings_paragraphs_tables_in_order():
    doc = dp.parse("틀.docx", docx_bytes())
    assert kinds(doc) == ["heading", "para", "table", "para"]
    assert doc.blocks[0].text == "1. 추진 개요" and doc.blocks[0].level == 1


def test_docx_merged_cells_keep_grid():
    rows = dp.parse("틀.docx", docx_bytes()).blocks[2].rows
    assert [len(r) for r in rows] == [3, 3, 3]
    assert rows[0][0] and rows[0][1] == ""  # 병합된 자리는 빈 칸
    assert rows[1][2] and rows[2][2] == ""


def test_hwpx_table_grid_with_spans():
    doc = dp.parse("틀.hwpx", hwpx_bytes())
    assert kinds(doc) == ["para", "table", "para"]
    assert doc.blocks[1].rows == [["구분", "건수", ""], ["", "후보", "확인"]]


def test_pdf_table():
    import pymupdf

    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 60), "Report title", fontsize=14)
    x0, y0, w, h = 72, 100, 120, 24
    for i in range(3):
        page.draw_line((x0, y0 + i * h), (x0 + 2 * w, y0 + i * h))
    for j in range(3):
        page.draw_line((x0 + j * w, y0), (x0 + j * w, y0 + 2 * h))
    for r in range(2):
        for c in range(2):
            page.insert_text((x0 + c * w + 6, y0 + r * h + 16), f"r{r}c{c}", fontsize=10)
    doc = dp.parse("틀.pdf", pdf.tobytes())
    tables = [b for b in doc.blocks if b.kind == "table"]
    assert tables and tables[0].rows == [["r0c0", "r0c1"], ["r1c0", "r1c1"]]
    assert any(b.kind == "para" and "Report title" in b.text for b in doc.blocks)


@pytest.mark.skipif(not dp.soffice_path(), reason="LibreOffice(soffice) 없음")
def test_soffice_conversion_keeps_table():
    rtf = rb"{\rtf1\ansi {\fonttbl{\f0 Arial;}}\f0 Title\par \trowd\cellx2000\cellx4000 A1\cell B1\cell\row \trowd\cellx2000\cellx4000 A2\cell B2\cell\row}"
    doc = dp.parse("docx", dp.soffice_to_docx("틀.rtf", rtf))
    assert [b.rows for b in doc.blocks if b.kind == "table"] == [[["A1", "B1"], ["A2", "B2"]]]


def test_hwp_goes_through_soffice(monkeypatch):
    seen = {}
    monkeypatch.setattr(dp, "soffice_path", lambda: "/usr/bin/soffice")
    monkeypatch.setattr(dp, "soffice_to_docx", lambda name, data: seen.setdefault("name", name) and docx_bytes())
    doc = dp.parse("보고서.hwp", b"HWP")
    assert seen["name"] == "보고서.hwp" and kinds(doc) == ["heading", "para", "table", "para"] and not doc.warnings


def test_hwp_without_soffice_falls_back_with_warning(monkeypatch):
    monkeypatch.setattr(dp, "soffice_path", lambda: None)
    monkeypatch.setattr(dp.preprocess, "read_hwp", lambda data: "첫 줄\n둘째 줄")
    doc = dp.parse("보고서.hwp", b"HWP")
    assert [b.text for b in doc.blocks] == ["첫 줄", "둘째 줄"]
    assert any("표 구조" in w for w in doc.warnings)


def test_rejects_oversize_and_bad_zip():
    with pytest.raises(dp.DocError, match="8MB"):
        dp.parse("큰.docx", b"0" * (dp.MAX_FILE_BYTES + 1))
    with pytest.raises(dp.DocError):
        dp.parse("깨진.hwpx", b"not a zip")
    with pytest.raises(dp.DocError, match="형식"):
        dp.parse("그림.png", b"x")


def test_text_and_json_roundtrip():
    doc = dp.parse("틀.docx", docx_bytes())
    assert "# 1. 추진 개요" in dp.text(doc) and "|---|---|---|" in dp.text(doc)
    assert dp.from_json(dp.to_json(doc)).blocks == doc.blocks
