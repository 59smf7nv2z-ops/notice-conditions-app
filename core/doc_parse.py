"""문서 구조 읽기: 제목·문단·표를 문서 순서대로, 표는 행·열 격자를 지킨다(병합된 자리는 빈 칸).

상급자 보고서 틀과 안내문 예시 글에 쓴다. 공고 추출(LLM 입력용 글)은 core/llm/preprocess.py가 맡고, 한도는 같은 값을 쓴다.
- DOCX: python-docx. HWPX: Contents/section*.xml 직접 파싱(cellAddr·cellSpan으로 격자).
- HWP: LibreOffice(soffice --headless --convert-to docx)로 바꾼 뒤 DOCX처럼. soffice가 없거나 실패하면 글만 읽고 경고.
- PDF: pymupdf find_tables + 나머지 글 블록.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from core.llm import preprocess

MAX_FILE_BYTES = preprocess.MAX_FILE_BYTES
SOFFICE_TIMEOUT = 60
ACCEPTED = (".docx", ".hwpx", ".hwp", ".pdf")


class DocError(ValueError):
    """화면에 그대로 보여 줄 한국어 메시지."""


@dataclass
class Heading:
    text: str
    level: int = 1
    kind: str = "heading"


@dataclass
class Para:
    text: str
    kind: str = "para"


@dataclass
class Table:
    rows: list[list[str]]
    kind: str = "table"


Block = Heading | Para | Table


@dataclass
class Doc:
    blocks: list[Block] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse(name: str, data: bytes) -> Doc:
    if len(data) > MAX_FILE_BYTES:
        raise DocError("파일이 너무 큽니다(8MB 초과).")
    ext = Path(name).suffix.lower() or f".{name.lower()}"
    if ext not in ACCEPTED:
        raise DocError(f"읽을 수 없는 형식입니다({ext or '확장자 없음'}). DOCX·HWPX·HWP·PDF를 올려 주세요.")
    try:
        if ext == ".docx":
            return _docx(data)
        if ext == ".hwpx":
            return _hwpx(data)
        if ext == ".hwp":
            return _hwp(name, data)
        return _pdf(data)
    except DocError:
        raise
    except Exception as e:  # 깨진 파일·암호 문서 등
        raise DocError(f"문서를 읽지 못했습니다: {e}") from e


# ---------------------------------------------------------------- DOCX


def _check_zip(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > preprocess.MAX_UNCOMPRESSED:
                raise DocError("압축을 풀면 용량이 너무 큽니다.")
    except zipfile.BadZipFile as e:
        raise DocError("문서 파일이 깨졌거나 형식이 다릅니다.") from e


def _docx(data: bytes) -> Doc:
    import docx
    from docx.table import Table as DocxTable
    from docx.text.paragraph import Paragraph

    _check_zip(data)
    d = docx.Document(io.BytesIO(data))
    doc = Doc()
    for el in d.element.body.iterchildren():
        name = preprocess._local(el.tag)
        if name == "p":
            p = Paragraph(el, d)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name if p.style is not None else "") or ""
            m = re.match(r"(?:Heading|제목)\s*(\d)", style)
            level = int(m.group(1)) if m else (1 if style in ("Title", "제목") else 0)
            doc.blocks.append(Heading(text, level) if level else Para(text))
        elif name == "tbl":
            seen: set[int] = set()  # 병합 칸은 python-docx가 같은 셀을 되풀이해 준다 → 처음 한 번만 쓴다
            rows = []
            for r in DocxTable(el, d).rows:
                row = []
                for c in r.cells:
                    row.append("" if id(c._tc) in seen else c.text.strip())
                    seen.add(id(c._tc))
                rows.append(row)
            doc.blocks.append(Table(rows))
    return doc


# ---------------------------------------------------------------- HWPX


def _top_tables(elem: ET.Element) -> list[ET.Element]:
    """이 요소 아래의 표(표 안의 표는 바깥 표 칸의 글로 들어가므로 내려가지 않는다)."""
    out = []
    for child in elem:
        if preprocess._local(child.tag) == "tbl":
            out.append(child)
        else:
            out.extend(_top_tables(child))
    return out


def _hwpx_table(tbl: ET.Element) -> Table:
    cells = []  # (행, 열, 행 병합, 열 병합, 글)
    seq_r = -1
    for tr in (e for e in tbl if preprocess._local(e.tag) == "tr"):
        seq_r += 1
        seq_c = 0
        for tc in (e for e in tr if preprocess._local(e.tag) == "tc"):
            addr = next((e for e in tc if preprocess._local(e.tag) == "cellAddr"), None)
            span = next((e for e in tc if preprocess._local(e.tag) == "cellSpan"), None)
            r = int(addr.get("rowAddr")) if addr is not None else seq_r
            c = int(addr.get("colAddr")) if addr is not None else seq_c
            rs = int(span.get("rowSpan", 1)) if span is not None else 1
            cs = int(span.get("colSpan", 1)) if span is not None else 1
            text = " ".join(t.text.strip() for t in tc.iter() if preprocess._local(t.tag) == "t" and t.text and t.text.strip())
            cells.append((r, c, rs, cs, text))
            seq_c = c + cs
    if not cells:
        return Table([])
    n_rows = max(r + rs for r, _, rs, _, _ in cells)
    n_cols = max(c + cs for _, c, _, cs, _ in cells)
    grid = [[""] * n_cols for _ in range(n_rows)]
    for r, c, _, _, text in cells:
        grid[r][c] = text
    return Table(grid)


def _hwpx(data: bytes) -> Doc:
    _check_zip(data)
    doc = Doc()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)),
                       key=lambda n: int(re.search(r"\d+", n.split("/")[-1]).group()))
        if not names:
            raise DocError("HWPX 본문(Contents/section*.xml)을 찾지 못했습니다.")
        for n in names:
            _hwpx_walk(ET.fromstring(z.read(n)), doc)
    return doc


def _hwpx_walk(elem: ET.Element, doc: Doc) -> None:
    for child in elem:
        name = preprocess._local(child.tag)
        if name == "p":
            text = preprocess._texts(child).strip()
            if text:
                doc.blocks.append(Para(text))
            doc.blocks.extend(_hwpx_table(t) for t in _top_tables(child))
        elif name == "tbl":
            doc.blocks.append(_hwpx_table(child))
        else:
            _hwpx_walk(child, doc)


# ---------------------------------------------------------------- HWP (LibreOffice)


def soffice_path() -> str | None:
    return shutil.which("soffice") or next(
        (p for p in ("/Applications/LibreOffice.app/Contents/MacOS/soffice",) if Path(p).exists()), None)


def soffice_to_docx(name: str, data: bytes) -> bytes:
    """LibreOffice로 DOCX 변환. 사용자 프로필을 임시 폴더에 둬서 열려 있는 LibreOffice와 부딪히지 않게 한다."""
    exe = soffice_path()
    if not exe:
        raise DocError("LibreOffice(soffice)가 없습니다.")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / ("input" + (Path(name).suffix.lower() or ".bin"))
        src.write_bytes(data)
        try:
            subprocess.run(
                [exe, f"-env:UserInstallation=file://{tmp}/profile", "--headless", "--convert-to", "docx", "--outdir", tmp, str(src)],
                check=True, capture_output=True, timeout=SOFFICE_TIMEOUT,
            )
        except subprocess.TimeoutExpired as e:
            raise DocError(f"문서 변환이 {SOFFICE_TIMEOUT}초 안에 끝나지 않았습니다.") from e
        except subprocess.CalledProcessError as e:
            raise DocError("LibreOffice가 문서를 바꾸지 못했습니다.") from e
        out = src.with_suffix(".docx")
        if not out.exists():
            raise DocError("LibreOffice가 문서를 바꾸지 못했습니다(암호 문서이거나 형식이 다릅니다).")
        return out.read_bytes()


def _hwp(name: str, data: bytes) -> Doc:
    if soffice_path():
        try:
            return _docx(soffice_to_docx(name, data))
        except DocError as e:
            reason = str(e)
    else:
        reason = "LibreOffice(soffice)가 없습니다."
    try:
        text = preprocess.read_hwp(data)
    except Exception as e:
        raise DocError(f"HWP를 읽지 못했습니다: {e}") from e
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return Doc([Para(l) for l in lines], [f"{reason} 표 구조를 읽지 못했습니다. HWPX나 DOCX로 저장해 올려 주세요."])


# ---------------------------------------------------------------- PDF


def _pdf(data: bytes) -> Doc:
    import pymupdf

    doc = Doc()
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if pdf.needs_pass:
            raise DocError("암호가 걸린 PDF입니다.")
        for page in list(pdf)[: preprocess.PDF_MAX_PAGES]:
            items = []  # (y, x, 블록)
            boxes = []
            for t in page.find_tables().tables:
                boxes.append(pymupdf.Rect(t.bbox))
                rows = [[(c or "").strip() for c in r] for r in t.extract()]
                rows = [r for r in rows if any(r)]  # PDF 표 인식이 만드는 빈 행·열은 버린다
                keep = [j for j in range(max(map(len, rows), default=0)) if any(j < len(r) and r[j] for r in rows)]
                items.append((t.bbox[1], t.bbox[0], Table([[r[j] if j < len(r) else "" for j in keep] for r in rows])))
            for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
                r = pymupdf.Rect(x0, y0, x1, y1)
                if text.strip() and not any(b.intersects(r) for b in boxes):
                    items.append((y0, x0, Para(" ".join(text.split()))))
            doc.blocks.extend(b for _, _, b in sorted(items, key=lambda i: (i[0], i[1])))
        if not doc.blocks:
            doc.warnings.append("PDF에서 글을 찾지 못했습니다(스캔 문서일 수 있습니다). DOCX·HWPX로 올려 주세요.")
    return doc


# ---------------------------------------------------------------- 글·저장


def text(doc: Doc) -> str:
    """LLM 입력용 글(표는 마크다운)."""
    lines: list[str] = []
    for b in doc.blocks:
        if b.kind == "heading":
            lines.append("#" * min(b.level, 4) + " " + b.text)
        elif b.kind == "para":
            lines.append(b.text)
        else:
            lines += preprocess.md_table(b.rows) + [""]
    return "\n".join(lines).strip()


def to_json(doc: Doc) -> str:
    return json.dumps(asdict(doc), ensure_ascii=False)


def from_json(raw: str) -> Doc:
    d = json.loads(raw)
    make = {"heading": lambda b: Heading(b["text"], b.get("level", 1)), "para": lambda b: Para(b["text"]),
            "table": lambda b: Table(b["rows"])}
    return Doc([make[b["kind"]](b) for b in d.get("blocks", [])], d.get("warnings", []))
