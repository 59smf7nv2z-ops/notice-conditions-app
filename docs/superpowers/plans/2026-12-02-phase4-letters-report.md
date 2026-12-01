# Phase 4 — 안내문 개편, 상급자 보고서(별도 보기) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ③ 안내문 단계를 정리한다.
- 필터 창은 고르면 닫힌다.
- '해당 건물 빼기'는 토글로 바꾼다.
- 틀은 `{{…}}` 자리표시자로 쓰고, LLM이 만들고 계정별로 저장한다.
- 실제 안내문은 순수 함수로만 만든다.
- 상급자 보고서는 단계 밖의 별도 보기로 옮긴다. 올린 틀(DOCX·PDF·HWP·HWPX)의 구조에 맞춰 Word로만 만든다.

**Architecture:**
- **LLM과 순수 함수의 경계를 함수 단위로 나눈다.**
  - LLM: `letters.draft_template_llm`, `report.plan_llm`
  - 순수: `letters.fill`/`letters_docx`/`targets.send_csv`, `report.render_docx`
  - 순수 쪽은 `core.llm`을 import하지 않고, 테스트로 지킨다.
- **문서는 `core/doc_parse.py` 한 곳에서 읽는다.**
  - 읽은 결과는 `Doc(blocks=[Heading | Para | Table])`로, 표의 행·열을 보존한다.
  - 기존 `core/llm/preprocess.py`(LLM 입력용 텍스트)의 HWPX XML 순회와 HWP OLE 읽기를 다시 쓴다.
- **보고서는 만든 결과를 저장하지 않는다.**
  - 저장하는 것은 틀(구조 JSON)과 방향 서술뿐이다(`templates`, kind=`report`).
  - 보고서 파일은 버튼을 누를 때 메모리에서 만든다.

**Tech Stack:** python-docx, pymupdf, olefile(기존), LibreOffice `soffice`(로컬 `/opt/homebrew/bin/soffice`, Dockerfile에 이미 있음), Streamlit 1.67, Playwright.

**Spec:** 지시서 Phase 4. 전체 계획은 `docs/superpowers/plans/2026-12-01-app-upgrade-overview.md`이고, 그 Global Constraints를 따른다.

## Global Constraints

- LLM을 부르는 버튼 옆에는 `app/llm_notice.py`의 고지를 둔다. 문구는 정확히 `외부 LLM으로 데이터가 전송됩니다. 개인정보·민감정보 포함 여부를 확인하세요.`이다.
- 실제 안내문과 보고서 파일을 만드는 경로는 LLM을 부르지 않는다. 같은 입력이면 같은 출력이 나온다.
- 상급자 보고서 출력은 `.docx` 하나뿐이다.
- HWP·HWPX 표를 읽을 때 `markitdown`은 쓰지 않는다.
- 원격 푸시는 하지 않는다(국내 서버 이전 전).

## 결정 (승인 요청)

| # | 질문 | 추천 |
|---|---|---|
| P4-A | 필터 창이 고르면 닫히게 하는 방법 | 항목 수가 적은 '판정 상태'(3개)와 '필터할 항목 추가'(11개)는 `st.pills`로 바꿔 펼침 창 자체를 없앤다. 값이 많은 목록(읍·면·동·주용도 등)은 `st.multiselect`를 그대로 쓴다. 다만 항목을 고르면 펼친 목록이 닫히게 하는 짧은 JS(components v2, 화면에 보이지 않음)를 붙인다 |
| P4-B | 자리표시자 이름 | 새 틀은 `{{지번주소}}` 꼴로 쓴다. `{{주소}}`는 `{{지번주소}}`의 다른 이름으로 받는다. 옛 `{지번주소}` 틀은 읽을 때 `{{…}}`로 바꿔 준다(저장된 .txt·세션 틀). 이름 목록은 지금 것을 그대로 쓴다 |
| P4-C | LLM에 보내는 것 | 안내문 틀: 올린 기존 안내문의 글, 방향 서술, 공고 조건(접수기간·신청방법 등)만 보낸다. 건물 데이터는 보내지 않는다. 보고서: 올린 보고서 틀의 구조와 글, 방향 서술, 집계만 보낸다(상태별·동별 건수, 공고 조건, 필터 설명, 발송 수). 주소·대장PK·개별 건물은 보내지 않는다 |
| P4-D | 보고서를 틀에 '맞춰' 만드는 방식 | 올린 틀의 구조(제목·문단·표의 행·열)를 그대로 따라 새 .docx를 만든다. 원본 서식(글꼴·여백·로고)은 옮기지 않는다. DOCX 원본을 열어 그 자리에 채우는 방식은 서식은 살지만 HWP·PDF와 동작이 달라져서 이번에는 하지 않는다 |
| P4-E | `soffice`가 없는 환경의 HWP | 텍스트만 읽고(`preprocess.read_hwp`, 표 구조 없음) "표 구조를 읽지 못했습니다. HWPX나 DOCX로 저장해 올려 주세요"라고 안내한다 |
| P4-F | 지금의 '5. 상급자 보고서'(LLM 없는 정형 보고서) | 지우지 않고 보고서 보기의 '틀 없이 기본 보고서'로 옮긴다(LLM 없음). 안내문 단계에서는 5번을 없앤다 |
| P4-G | 게스트의 틀 저장 | 로그인한 계정만 DB에 저장한다. 게스트는 지금처럼 세션과 .txt 내려받기만 쓰고, "로그인하면 틀을 저장할 수 있습니다"라고 안내한다 |

## Review Focus

- **옛 틀 호환:** `{지번주소}`로 쓴 저장 틀이나 .txt를 불러와도 깨지지 않아야 한다. 섞어 쓴 틀(`{지번주소}`와 `{{주소}}`)도 마찬가지다(Task 2).
- **순수 경로에 LLM이 끼는 것:** 내려받기 버튼을 눌렀을 때 공급자 함수가 한 번도 불리지 않아야 한다(Task 3·5, `factory.get_provider`를 막은 테스트).
- **표가 합쳐진 HWPX·DOCX:** 병합 셀(`rowSpan`/`colSpan`, `gridSpan`/`vMerge`)이 있는 표도 행·열 수가 맞아야 한다. 병합된 자리는 빈 칸으로 둔다(Task 4).
- **LLM이 틀에 없는 칸을 지어내거나 칸을 빼먹을 때:** 보고서 구조는 틀 블록 수와 같아야 하고, 표의 행·열 수도 같아야 한다. 맞지 않으면 그 블록은 틀 원문을 그대로 두고 경고한다(Task 5).
- **큰 파일·암호 HWP:** 8MB를 넘는 파일, 압축 폭탄, 암호 걸린 HWP는 친절한 오류로 끝나야 한다. `soffice`는 시간 제한 60초 안에 끝나야 한다(Task 4).

---

### Task 1: 필터 창 닫힘, '해당 건물 빼기' 토글 (결정 P4-A)

**Files:**
- Create: `app/close_on_pick.py`(보이지 않는 components v2: 이 페이지의 `stMultiSelect` 목록에서 항목을 누르면 입력칸 blur)
- Modify: `app/tab_letters.py`
  - `_filters`: '판정 상태'와 '필터할 항목 추가'를 `st.pills(selection_mode="multi")`로 바꾼다.
  - `_rule`: `st.checkbox("해당 건물 빼기")`를 `st.toggle`로 바꾼다.
  - `_kept`는 그대로 쓴다.
- Test: `tests/test_letters_ui.py`

**Steps:**
- [ ] 실패하는 테스트를 쓴다(AppTest).
  - `test_filters_are_pills`: ③에서 `at.pills`에 '판정 상태'와 '필터할 항목 추가'가 있다. 다른 화면에 다녀와도 값이 남는다.
  - `test_exclude_is_toggle`: 항목을 추가하면 `at.toggle`에 '해당 건물 빼기'가 있다. 켜면 그 조건의 건물이 빠진다.
- [ ] 구현하고 통과를 확인한다.
- [ ] `tests/e2e/test_phase4.py::test_multiselect_closes_after_pick`를 쓴다. 읍·면·동 목록에서 하나를 누른 뒤 `[role=listbox]`가 사라진다.
- [ ] 커밋한다.

### Task 2: `{{…}}` 자리표시자, 옛 틀 읽기 (결정 P4-B)

**Files:** `core/letters.py`, `app/template_editor.py`(블록이 `{{이름}}`을 넣게), `app/tab_letters.py`(`_insert`), `core/targets.py`(필요하면). Test: `tests/test_letters.py`에 추가한다.

**Interfaces:**
- `letters.normalize(text: str) -> str`
  - 옛 `{이름}`을 `{{이름}}`로 바꾼다. 이미 `{{이름}}`인 것은 그대로 둔다.
  - `{{주소}}`는 `{{지번주소}}`로 바꾼다.
- `fill`, `template_errors`, `validate_template`, `check_edited`는 `normalize`를 먼저 거친다.
- `ALIASES = {"주소": "지번주소"}`

**Steps:**
- [ ] 실패하는 테스트를 쓴다.
  - `test_double_brace_placeholders_fill`
  - `test_legacy_single_brace_still_fills`
  - `test_mixed_and_alias`: `"{지번주소} {{주소}} {{경과연수}}"`
  - `test_builtin_templates_use_double_braces`: 내장 틀에 `{이름}` 꼴이 남아 있지 않다.
  - `test_unknown_double_brace_rejected`
- [ ] 구현한다. 내장 틀(`BUILTIN`)과 LLM 프롬프트 예시를 `{{…}}`로 바꾼다.
- [ ] 통과를 확인한다. 기존 안내문 테스트도 모두 통과해야 한다.
- [ ] 커밋한다.

### Task 3: 안내문 틀 — LLM으로 만들기, 계정별 저장, 순수 생성 보장 (결정 P4-C, P4-G)

**Files:**
- Modify:
  - `core/letters.py`: `draft_template_llm(..., example: str = "")`. `example`은 올린 기존 안내문의 글이다.
  - `core/llm/prompts.py`: 틀 프롬프트에 기존 안내문 예시를 넣는다. 개인정보는 `{{…}}`로 바꾸라고 지시한다.
  - `app/tab_letters.py`: '내 틀 저장·불러오기' 칸
    - 회원이면 `saved.save_template/list_templates/delete_template(kind="letter")`로 저장(이름)·불러오기·덮어쓰기·지우기를 한다. 게스트면 지금의 .txt를 쓴다.
    - 'AI로 문구 만들기'에 '기존 안내문 올리기'(TXT·DOCX·HWP·HWPX·PDF)를 더한다. 글은 Task 4의 `doc_parse.text`로 뽑는다.
- Test: `tests/test_letter_templates.py`

**Steps:**
- [ ] 실패하는 테스트를 쓴다.
  - `test_template_crud_per_account`: 저장 → 목록 → 덮어쓰기 → 지우기. 다른 계정에는 보이지 않는다.
  - `test_llm_input_has_no_building_data`: 가짜 공급자가 받은 프롬프트에 대장 값(주소·PK)이 없다. 예시 글과 방향은 있다.
  - `test_letters_render_without_llm`
    - `factory.get_provider`와 공급자의 `generate_*`가 부르면 실패하게 막는다.
    - 그 상태로 `letters.fill`, `letters_docx`, `targets.send_csv`가 정상 결과를 낸다.
    - `core/letters.py`에서 위 함수들의 모듈 맨 위 import에 `core.llm`이 없다(`ast` 검사).
  - AppTest `test_member_saves_and_loads_letter_template`
- [ ] 구현하고 통과를 확인한다. LLM 버튼에 고지가 붙었는지 확인한다(`llm_notice.button`).
- [ ] 커밋한다.

### Task 4: 문서 구조 읽기 `core/doc_parse.py` (결정 P4-E)

**Files:**
- Create: `core/doc_parse.py`
- Test: `tests/test_doc_parse.py`. 픽스처는 테스트 안에서 만든다: python-docx로 DOCX, zip+XML로 HWPX, pymupdf로 PDF. HWP는 `soffice`가 있을 때만 DOCX→HWP 변환으로 만든다.

**Interfaces:**
- 블록 타입: `Heading(text, level)`, `Para(text)`, `Table(rows: list[list[str]])`
- `Doc(blocks: list[Heading | Para | Table], warnings: list[str])`
- `parse(name: str, data: bytes) -> Doc`: 확장자로 고른다.
  - `.docx`: python-docx. 본문 순서대로 문단과 표를 읽고, 'Heading N'·'제목 N' 스타일이면 Heading이다. 병합 칸은 한 번만 쓰고 나머지는 빈 칸으로 둔다.
  - `.hwpx`: `Contents/section*.xml`에서 `hp:p`와 `hp:tbl`을 읽는다. `cellAddr`·`cellSpan`으로 행·열 격자를 만든다. 압축 폭탄 한도는 preprocess 값을 쓴다.
  - `.hwp`: `soffice --headless --convert-to docx --outdir <tmp>`(timeout 60초, 임시 폴더는 지움)로 바꾼 뒤 `.docx` 경로로 읽는다. 실패하거나 `soffice`가 없으면 `preprocess.read_hwp` 텍스트를 Para로 넣고 경고한다.
  - `.pdf`: pymupdf `page.find_tables()`로 표를, 나머지 글 블록은 Para로 읽는다.
- `text(doc: Doc) -> str`: LLM 입력용 글(표는 마크다운). Task 3의 기존 안내문에서도 쓴다.
- `soffice_path() -> str | None`

**Steps:**
- [ ] 실패하는 테스트를 쓴다.
  - `test_docx_headings_paragraphs_tables_in_order`
  - `test_docx_merged_cells_keep_grid`
  - `test_hwpx_table_grid_with_spans`
  - `test_pdf_table`
  - `test_hwp_via_soffice`(`soffice` 없으면 skip)
  - `test_hwp_without_soffice_falls_back_with_warning`(`soffice_path`를 None으로 막음)
  - `test_rejects_oversize_and_bad_zip`
- [ ] 구현하고 통과를 확인한다.
- [ ] 커밋한다.

### Task 5: 보고서 — LLM 구조 분석·작성, 순수 docx 출력 (결정 P4-C, P4-D)

**Files:**
- Modify: `core/report.py`. 지금의 `ReportInput`/`build`는 '기본 보고서'로 그대로 둔다.
- Modify: `core/llm/schemas.py`, `core/llm/prompts.py`
- Test: `tests/test_report_template.py`

**Interfaces:**
- `report.facts(s: ReportInput) -> dict`: LLM에 보내는 집계(결정 P4-C).
  - 지역, 판정일, 상태별·동별 건수, 공고 조건 요약, 필터 설명, 발송 방법별 건수, 조회 실패 동, 주의 사항
  - 주소·PK는 넣지 않는다.
- `report.plan_llm(doc: doc_parse.Doc, facts: dict, direction: str, provider) -> tuple[list[dict], list[str], bool]`
  - LLM은 틀의 블록 순서대로 각 블록의 채울 내용을 JSON으로 준다.
  - 형식: `{"i": 블록 번호, "text": ...}`, 표는 `{"i", "rows": [[...]]}`
  - 반환: (블록별 내용, 경고, LLM 사용 여부)
  - 검증: 블록 번호가 틀의 범위이고, 표의 행·열 수가 같다. 틀린 블록은 버리고 원문을 쓴다고 경고한다.
- `report.render_docx(doc: doc_parse.Doc, filled: list[dict], title: str) -> bytes`: 순수 함수다. 틀 순서대로 Heading·문단·표(같은 행·열)를 그린다. 나눔고딕 글꼴은 지금 `_font`를 쓴다.

**Steps:**
- [ ] 실패하는 테스트를 쓴다.
  - `test_facts_have_no_addresses`
  - `test_plan_llm_validates_shape`: 가짜 공급자가 행 수를 틀리게 주면 경고하고 원문을 쓴다.
  - `test_render_docx_mirrors_structure`: 다시 `doc_parse.parse`로 읽으면 블록 종류·순서·표 크기가 같다.
  - `test_render_without_llm`(공급자 막음)
- [ ] 구현하고 통과를 확인한다.
- [ ] 커밋한다.

### Task 6: 상급자 보고서 보기 `app/report_view.py`, 안내문 5단계 제거 (결정 P4-F)

**Files:**
- Create: `app/report_view.py`
- Modify:
  - `app/main.py`: 사이드바(또는 단계 표시줄 오른쪽)에 '상급자 보고서' 버튼을 둔다. 누르면 `ss["screen"]="report"`가 된다.
    - 단계 표시줄은 그대로 두고, 이 보기에서는 지금 단계를 강조하지 않는다.
    - '← 돌아가기'로 이전 화면에 돌아온다.
  - `app/tab_letters.py`: `_report`를 지운다. 대신 지금 선택·문구로 만든 `ReportInput`(제목·의견 빼고)을 `ss["report_basis"]`에 둔다.
  - `app/motion.py`: `STEP_OF`/`ORDER`에 `report`를 넣는다.

**Interfaces:**
- `report_view.render(ctx) -> None`. 위에서 아래로:
  1. 자료
     - `report_basis`가 있으면 '안내문 단계에서 고른 대상 기준'으로 쓴다.
     - 없고 `tab_region.current_view`가 있으면 조회 결과만 쓴다(발송 대상 없음).
     - 둘 다 없으면 "먼저 조회·판정을 하세요"라고 안내한다.
  2. '틀 없이 기본 보고서'(LLM 없음): 지금의 제목·작성자·의견 입력과 Word 내려받기.
  3. '보고서 틀로 만들기'
     - 틀을 올린다(DOCX·PDF·HWP·HWPX). 회원이면 저장한 틀을 고를 수 있다(`templates` kind=`report`, body는 `Doc` JSON, meta에 원본 이름).
     - 구조 미리보기(블록 목록과 표 크기)를 보여 준다.
     - 방향을 서술한다.
     - LLM 버튼(고지): `plan_llm`을 부르고, 결과 블록을 화면에서 고칠 수 있다(`st.text_area`, 표는 `st.data_editor`).
     - Word 내려받기는 `render_docx`(순수)다.
- Test: `tests/test_report_view.py`(AppTest)
  - `test_report_view_is_outside_steps`: ③에 '5. 상급자 보고서'가 없다. 버튼으로 보기에 들어가고 돌아온다.
  - `test_basic_report_downloads_without_llm`
  - `test_template_report_flow_with_mock_llm`: 틀 올리기 → mock LLM → 고침 → 내려받기 버튼이 열린다. 회원은 틀을 저장하고 다시 불러온다.

**Steps:**
- [ ] 실패하는 테스트를 쓴다.
- [ ] 구현하고 통과를 확인한다.
- [ ] E2E `tests/e2e/test_phase4.py::test_report_from_uploaded_docx`(LLM mock)를 쓴다. 내려받은 파일을 python-docx로 열면 표 크기가 틀과 같다.
- [ ] 커밋한다.

### Task 7: Phase 4 검증

**Files:** `README.md`(③ 안내문·틀 저장·보고서 보기·LibreOffice 설치)

- [ ] 전체 테스트: `.venv/bin/python -m pytest -q --deselect tests/test_stage7.py::test_hunt_without_keys_falls_back`
- [ ] E2E: `.venv/bin/python -m pytest -m e2e tests/e2e -q`
- [ ] UI 점검: `impeccable detect app/`를 돌리고, ③ 화면과 보고서 보기를 데스크톱 한 장씩 캡처한다.
- [ ] 커밋한다(푸시하지 않음).
