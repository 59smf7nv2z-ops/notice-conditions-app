# Phase 2 — 공고 검색·업로드·조건 추출 단계(1단계) 고도화 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 1단계가 계정의 저장 내역을 먼저 보여 준다. 지역 선택은 더미 항목 없이 튀지 않게 고른다. 공고 검색은 다음을 갖춘다.
- 출처 표시와 연결 진단
- 동명 지자체 차단, 시·도 확장 검색
- 전년도 배지, 조례 폴백 명칭, 새 탭 링크
- 추출 실패 안내, 근거 하이라이트

**Architecture:** Phase 1의 `core/store/saved.py`에 화면을 붙인다(`app/saved_view.py`). 검색 정확도는 `core/notice_hunter.py` 안에서 고친다. 판정 상태의 표시 이름은 판정 근거(공고·조례)에 따라 정하는 함수 하나로 모은다. 연결 진단은 `core/source_check.py`가 맡고, 외부 의존성은 새로 두지 않는다.

**Tech Stack:** Streamlit 1.67, components v2(휠 선택기 JS), requests/responses, Playwright(E2E).

**Spec:** 지시서 Phase 2(1단계). 전체 계획: `2026-12-01-app-upgrade-overview.md`. 전제: Phase 1 완료(`5c52cde`).

## Global Constraints

- 전체 계획의 Global Constraints를 모두 따른다. 특히 다음 세 가지:
  - 조례 폴백일 때 `"1차 후보"` 대신 `"소규모 노후 건축물"`
  - 원문 링크는 `target="_blank" rel="noopener noreferrer"`
  - LLM 고지 문구
- 피커에 `"고르세요"`, `"골라 주세요"` 같은 선택지 항목을 두지 않는다(목록 항목이든 `<option>`이든).
- 배지 문구는 정확히 `전년도 참고용`이다.
- 동명 지자체(복수 광역시에 있는 구): `동구`, `중구`, `서구`, `남구`, `북구`, `강서구` 등. 현재 데이터 기준 이름 개수는 `regions._name_counts()`로 판단한다.
- 저장 기능은 계정만 쓴다. 게스트는 세션 안에서만 쓰고, 그 사실을 화면에 알린다.

## 결정이 필요한 것 (추천안)

| # | 무엇 | 추천 |
|---|---|---|
| P2-A | 지시서는 출처를 "보조금통합포털/보조금24"로 적었다. 하지만 보조금24(행정안전부 공공서비스 API, `.env`의 `KEY`)는 11월 30일 확인 때 이 사업이 0건이라 연결하지 않았다 | 실제로 쓰는 출처만 적는다(네이버 검색 API, 보조금통합포털 지방보조사업). 보조금24는 연결하지 않는다 |
| P2-B | `"고르세요"`를 빼면, 아직 고르지 않은 휠에는 무엇을 보여 줄지 | 가운데 선택 띠를 비워 두고, 띠 위에 흐린 안내("돌리거나 눌러 고르기")를 겹쳐 보인다. 이 안내는 선택지가 아니다. 첫 항목을 자동으로 고르지는 않는다(고르지 않은 지역이 적용되지 않게) |
| P2-C | '검수 완료로 저장' 위치 | 계정은 `saved_notices`(DB)에, 올린 공고 파일도 함께. 게스트는 세션에만 두고 "저장되지 않음"을 알린다. 지금 `data/notices/`의 공고는 '공용 공고'로 계속 읽기만 한다 |
| P2-D | 시·도 확장 검색은 네이버 호출이 늘어난다 | 시·군·구 검색 후보가 0건일 때만, 네이버 웹문서 1회로 넓힌다. 보조금 포털은 이미 시·도 본청 사업을 포함한다 |
| P2-E | `전남광주통합특별시`라는 이름 | 법정동코드 파일의 이름을 정식 표시 이름으로 둔다. 옛 이름(광주광역시·전라남도·광주·전남)으로 찾아도 나오게 한다. 이름 자체를 바꾸지는 않는다(코드 파일과 어긋나지 않게) |

## Review Focus

- **옛 이름으로 지역 찾기:** "광주광역시 서구", "전라남도 목포"로 찾으면 지금은 0건이다. 통합시의 해당 구·시가 나와야 한다. 테스트는 Task 1에 있다.
- **휠을 빨리 굴린 직후 앱이 다시 그려질 때:** 고른 항목이 이전 값으로 튀어 돌아가면 안 된다. 테스트는 Task 2의 E2E에 있다.
- **지자체를 못 읽은 공고:** 동명 구('중구')를 검색했는데 AI가 지자체를 '중구'로만 읽으면 다른 시·도 공고가 통과한다(지금 빈틈). 이런 글은 그 지역 공고로 받지 않아야 한다. 테스트는 Task 4에 있다.
- **조례 폴백 판정:** 목록·지도·안내문·CSV·Excel·보고서 어디에도 "1차 후보"가 남으면 안 된다. 테스트는 Task 3에 있다.
- **다른 계정이 저장 내역 링크를 열 때:** 저장 항목 id만 알아도 다른 계정의 공고·파일을 열거나 지울 수 없어야 한다. 리포지토리는 이미 막는다. 화면 동작 테스트는 Task 7에 있다.

---

### Task 1: 지역 데이터 — 옛 이름 검색, 이상 명칭 점검, 미리 읽기

**Files:**
- Modify:
  - `core/regions.py`:
    - `search()`가 `NOTICE_SIDO_ALIASES`를 쓴다
    - `audit()`, `warm()`을 더한다
  - `app/main.py`: `_boot()`에서 `regions.warm()`
- Test: `tests/test_regions_master.py`

**Interfaces:**
- Produces:
  - `regions.audit() -> list[str]`: 이상한 점을 사람이 읽는 문장으로 돌려준다. 확인하는 것:
    - 앞뒤·연속 공백, 한글·공백 외 문자
    - 같은 시·도 안의 중복 이름
    - 하위 시·군·구가 0개인 시·도
    - `NOTICE_SIDO_ALIASES`의 값 중 `list_sido()`에 없는 것
  - `regions.warm() -> float`: 시·도 목록, 시·도마다 `sigungu_tree`, 검색 색인을 미리 읽고 걸린 초를 돌려준다. 이미 `lru_cache`라 프로세스에 한 번이면 된다. `@st.cache_data`와 효과가 같고, core가 streamlit에 의존하지 않게 하는 기존 규칙도 지킨다.
  - `regions.search(q)`: 검색어의 첫 낱말이 옛 시·도 이름이면 통합 이름으로 바꿔 찾는다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_master_has_no_anomalies`: `regions.audit() == []`
  - `test_search_by_legacy_province_names`:
    - "광주광역시 서구" → 첫 결과 코드 `12240`
    - "광주 동구" → `12210`
    - "전라남도 목포" → `12110`
    - "전남 순천" → `12150`
  - `test_warm_is_fast_second_time`: 두 번째 `warm()` < 0.05초
- [ ] **Step 2: 실행해 실패 확인.**
  ```bash
  .venv/bin/python -m pytest tests/test_regions_master.py -q
  ```
  Expected: 옛 이름 2건이 FAIL.
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인.**
  ```bash
  .venv/bin/python -m pytest tests/test_regions_master.py tests/test_app_smoke.py -q
  ```
- [ ] **Step 5: 커밋.**

### Task 2: 휠 선택기 — 더미 항목 없애기, 튕김 고치기 (결정 P2-B)

**Files:**
- Modify:
  - `app/wheel_picker.py`:
    - `placeholder` 인자를 없애고 `hint: str = "돌리거나 눌러 고르기"`로 바꾼다
    - JS: 값이 없을 때는 빈 띠와 겹친 안내를 보인다
    - 튕김: Python에서 오는 값보다 사용자가 방금 고른 값을 우선한다
    - 터치 기기의 `<select>`: `<option value="" disabled hidden>`
  - `app/region_picker.py`: `placeholder="골라 주세요"` 호출을 정리한다
- Test:
  - `tests/test_wheel_picker.py`(Python 쪽 항목 목록)
  - `tests/e2e/test_phase2_picker.py`

**Interfaces:**
- Produces:
  - `wheel(label, options, value, *, key, format_func=str, disabled=False, hint="돌리거나 눌러 고르기", rows=5, reveal=False, font_size=None, native="auto") -> Any`
  - 돌려주는 값은 지금과 같다: 고르지 않음은 `NOTHING`, 고른 값은 해당 옵션. 더미를 고르는 경우가 없어지므로 `None`은 이제 나오지 않는다.
  - 컴포넌트 `data.items`에는 실제 옵션만 들어간다.
  - **튕김 수정 규칙:** JS가 `pick(i)`를 보낸 뒤에는 `data.value === i`인 다시 그리기가 올 때까지(최대 1.5초) 들어오는 `data.value`로 스크롤하지 않는다. 사용자 조작 뒤 600ms 안에 들어온 값도 무시한다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_items_have_no_dummy`(Python): 컴포넌트 함수를 monkeypatch로 가로채 넘긴 `data["items"]`를 받는다. 모든 `t`가 옵션 이름이고 `"고르세요"`, `"골라 주세요"`가 없다. 값이 없으면 `data["value"] == -1`이다.
  - `test_no_dummy_option_in_any_listbox`(E2E): 처음 화면 지역 휠, 검색 결과 휠, 작업 화면 사이드바 휠의 `role=option` 글자에 더미 문구가 없다.
  - `test_wheel_does_not_bounce`(E2E): 시·도 휠에서 마우스 휠을 3눈금 굴린다. 그 뒤 1.5초 동안 50ms마다 `scrollTop`을 재서, 멈춘 뒤에는 값이 바뀌지 않는지(되돌아가지 않는지) 본다. `aria-selected=true` 항목이 띠의 항목과 같아야 한다.
  - `test_all_dongs_hides_multiselect`(E2E): '읍·면·동 전체'를 켜면 '읍·면·동(여러 개)' 상자가 사라지고, 끄면 다시 나온다. 이미 구현돼 있으니 회귀 확인용이다.
- [ ] **Step 2: 실행해 실패 확인.**
  ```bash
  .venv/bin/python -m pytest tests/test_wheel_picker.py -q
  .venv/bin/python -m pytest -m e2e tests/e2e/test_phase2_picker.py -q
  ```
  튕김이 재현되지 않으면 그 사실을 기록하고, 테스트는 회귀 방지용으로 남긴다.
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인**(위 두 명령과 `tests/test_app_smoke.py`).
- [ ] **Step 5: 커밋.**

### Task 3: 판정 근거에 따른 상태 이름 (조례 폴백 = "소규모 노후 건축물")

**Files:**
- Modify:
  - `core/evaluator.py`
  - `app/state.py`(`Ctx.basis`)
  - `STATUS_LABEL`을 쓰는 곳: `app/tab_region.py`, `app/map_view.py`, `app/tab_letters.py`, `core/export.py`, `core/letters.py`, `core/report.py`, `core/targets.py`
- Test: `tests/test_status_label.py`

**Interfaces:**
- Produces:
  - `evaluator.status_label(status: str, basis: str) -> str`:
    - `basis`는 `"notice"` 또는 `"ordinance"`(조례·법정 기준 모두 `"ordinance"`)
    - `CANDIDATE`면 `"1차 후보"` 또는 `"소규모 노후 건축물"`
    - 나머지 상태는 기존 `STATUS_LABEL` 그대로
  - `evaluator.status_labels(basis: str) -> dict[str, str]`: `format_func`나 `map`에 바로 쓰는 사전
  - `Ctx.basis -> str`: `"notice" if self.notice is not None else "ordinance"`
  - 내보내기(`export.result_table`, `report`, `letters`)는 `basis` 인자를 받는다(기본값 `"notice"`로 기존 호출 호환).
  - `STATUS_LABEL`은 내부 기본값으로만 남긴다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_status_label_by_basis`:
    - `status_label("CANDIDATE", "notice") == "1차 후보"`
    - `status_label("CANDIDATE", "ordinance") == "소규모 노후 건축물"`
    - `status_label("NEEDS_CHECK", "ordinance") == "확인필요"`
  - `test_ordinance_run_never_says_first_candidate(fakes)`(AppTest, 공고 없이 조례만):
    - 판정 뒤 지역 일괄 대조·지도·안내문 화면의 markdown·caption·metric 라벨·dataframe 값 어디에도 `"1차 후보"`가 없다
    - `"소규모 노후 건축물"`은 있다
  - `test_exports_follow_basis`: `export.to_csv_bytes(..., basis="ordinance")` 결과와 보고서 docx 본문에 `"1차 후보"`가 없다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인**(새 파일, `tests/test_app_smoke.py`, export·report·letters 테스트).
- [ ] **Step 5: 커밋.**

### Task 4: 공고 검색 정확도 — 동명 지자체 차단, 시·도 확장, 전년도 배지, 출처 표시 (결정 P2-A, P2-D)

**Files:**
- Modify:
  - `core/notice_hunter.py`
  - `app/tab_hunt.py`(배지·출처 줄)
  - `app/home.py`(검색 칸 제목의 출처)
  - `app/tab_upload.py`(초안 카드의 전년도 배지)
- Test: `tests/test_stage7.py`에 더하고, 새 파일 `tests/test_hunt_scope.py`

**Interfaces:**
- Produces:
  - `notice_hunter.SOURCES = ("네이버 검색 API(웹문서·뉴스)", "보조금통합포털 지방보조사업")`: 화면 문구는 이것 하나로만 만든다.
  - `Candidate.scope: str = "sigungu"`: 값은 `"sigungu"` 또는 `"sido"`(시·도 확장 검색이나 시·도 본청 사업). 목록에는 `:gray-badge[시·도 단위]`로 보인다.
  - `notice_hunter.prev_year(c: Candidate, today: date) -> bool`: `c.year == today.year - 1`. 목록 배지 `:orange-badge[전년도 참고용]`.
  - `NoticeConditions.year`가 올해보다 작으면 초안 카드에도 같은 배지를 단다.
  - `process_source`의 지역 확인을 고친다. 지금은 AI가 읽은 시군구가 비어 있으면 통과시킨다. 앞으로는 찾는 지역 이름이 동명(`_name_counts() > 1`)일 때, 다음 둘 중 하나가 있어야 `used`로 받는다. 아니면 `region_mismatch`이고, 사유는 `"지자체를 특정할 수 없습니다(같은 이름의 구가 여러 곳)"`.
    - 추출된 `sigungu_codes`에 대상 시군구가 있다.
    - 본문에 시·도 이름(정식 이름이나 `SIDO_SHORT` 약칭)이 있다.
  - `hunt()`: 시·군·구 후보가 0건이면 `queries_for_sido(target, today)`(웹문서 1회, 검색어 `"{시·도 약칭} 소규모 노후건축물 안전점검 {연도}"`)로 한 번 더 찾는다. 이때 시·도 이름이 제목·요약에 있어야 하고, 결과는 `scope="sido"`다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_homonym_without_province_is_rejected`: 부산 중구(`26110`)를 찾는데, 본문이 "중구청 소규모 노후건축물…"이고 AI가 지자체를 '중구'로만 읽은 경우(fetch_page·provider를 가짜로) `status == "region_mismatch"`.
  - `test_homonym_with_province_text_is_accepted`: 같은 상황에서 본문에 "부산광역시 중구"가 있으면 `used`.
  - `test_sido_fallback_only_when_empty`:
    - 시·군·구 후보가 있으면 네이버 호출은 3회 그대로다.
    - 0건이면 4회이고, 받은 후보는 `scope == "sido"`이며 시·도 이름이 없는 글은 빠진다.
  - `test_prev_year_badge`: 올해가 2026이면 `year=2025` 후보는 목록 markdown에 `전년도 참고용`이 붙고, 2026 후보에는 없다.
  - `test_sources_line`: 공고 검색 칸 caption에 `SOURCES` 두 이름이 모두 보이고 `보조금24`는 없다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인**(새 파일, `tests/test_stage7.py`, `tests/test_bojo.py`, `tests/test_api_cache.py`, `tests/test_app_smoke.py`).
- [ ] **Step 5: 커밋.**

### Task 5: 출처 연결 진단과 로그 (해외 IP 차단 판별)

**Files:**
- Create: `core/source_check.py`
- Modify:
  - `core/notice_hunter.py`: `_bojo_post`와 네이버 요청의 실패를 `source_check.classify`로 분류해 로그(`logging`)에 남기고, `HuntResult.diagnostics`에 담는다
  - `app/tab_hunt.py`: '검색 출처 연결 상태' 접이식 칸
- Test: `tests/test_source_check.py`

**Interfaces:**
- Produces:
  - `source_check.Diagnosis(source: str, ok: bool, kind: str, detail: str, ms: int)`:
    - `kind`는 `ok`, `dns`, `timeout`, `refused`, `tls`, `http_403`, `http_4xx`, `http_5xx`, `error_page` 중 하나
    - `detail`은 화면용 한국어이며 키·쿼리 문자열은 넣지 않는다
  - `source_check.classify(source: str, exc: Exception | None, response: requests.Response | None, ms: int) -> Diagnosis`
  - `source_check.overseas_block_likely(diags: list[Diagnosis]) -> bool`: 보조금 포털이 `timeout`·`refused`·`http_403`인데 같은 검색의 네이버는 `ok`면 True. 화면에는 "국내 사이트가 해외 접속을 막는 것으로 보입니다(서버가 해외에 있을 때 흔함)"라고 보인다.
  - `HuntResult.diagnostics: list[Diagnosis]`: 성공도 담는다(소스당 마지막 결과 하나).
  - 로그: `logger.warning("source=%s kind=%s ms=%d", ...)`. 실패 때만, URL 쿼리는 넣지 않는다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_classify_kinds`: `responses`로 다음 경우를 만들고 각 `kind`를 확인한다.
    - `requests.ConnectTimeout` → `timeout`
    - `requests.ConnectionError("Name or service not known")` → `dns`
    - `ConnectionError("Connection refused")` → `refused`
    - `SSLError` → `tls`
    - 403 → `http_403`
    - 502 → `http_5xx`
    - 200 + "시스템오류" → `error_page`
  - `test_overseas_block_heuristic`: (bojo timeout, naver ok)이면 True, (둘 다 timeout)이면 False(인터넷 자체 문제), (bojo ok)면 False.
  - `test_hunt_carries_diagnostics_and_logs(caplog)`: 포털 실패 때 `res.diagnostics`에 `bojo` 실패가 있고, 로그에 `kind=`가 있으며 `serviceKey`·`query=`는 없다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인.**
- [ ] **Step 5: 커밋.**

### Task 6: 추출 실패 안내, 근거 하이라이트, 새 탭 링크

**Files:**
- Modify:
  - `app/tab_hunt.py`(`_status_lines`, `summary`)
  - `app/tab_upload.py`(조건 편집기: 근거가 있는 칸 하이라이트)
  - `app/home.py`(업로드로 바로 가기)
- Test:
  - `tests/test_app_smoke.py`에 더한다
  - `tests/e2e/test_phase2_links.py`

**Interfaces:**
- Produces:
  - 실패한 글(`skipped`, `error`, `other_type`) 줄 아래에 안내 한 줄과 행동 두 가지를 붙인다:
    - 안내: "원문 사이트에서 직접 확인하거나, 공고 파일을 내려받아 올려 주세요"
    - '원문 열기'(링크)
    - '공고 파일 올리기로 가기' 버튼(`home_mode="upload"`로 바꿈)
  - 첨부파일만 있는 글이면 첨부 링크 목록을 같은 자리에 보인다.
  - 조건 편집기: `n.evidence`에 키가 있는 칸은 `st.container(key=f"ev-{field}")`로 감싸고, CSS `.st-key-ev-*`로 연한 강조 배경과 왼쪽 막대를 준다. 라벨 끝에는 `· 원문 근거 있음`을 붙인다. 근거 없이 비어 있는 칸은 그대로 둔다.
  - 링크: 앱이 만드는 원문·출처 링크는 마크다운 링크, `LinkColumn`, `st.link_button` 셋만 쓴다. 날 HTML `<a>`를 쓰는 곳이 있으면 `target="_blank" rel="noopener noreferrer"`를 붙인다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_failed_source_shows_guidance(fakes)`: `extract_sources`가 `skipped` 1건을 돌려주면 안내 문구와 '공고 파일 올리기로 가기' 버튼이 보인다. 누르면 `home_mode == "upload"`.
  - `test_evidence_fields_highlighted`: 초안 `evidence={"min_years": "30년 이상"}`이면 `ev-min_years` 컨테이너가 있고 `ev-max_area`는 없다.
  - `test_all_external_links_open_new_tab`(E2E): 처음 화면에서 검색 결과(캐시를 미리 채움)와 초안 카드를 띄운 뒤, `main a[href^="http"]` 전부가 `target=_blank`이고 `rel`에 `noopener`가 있다.
- [ ] **Step 2: 실행해 실패 확인.** Streamlit이 이미 새 탭 속성을 붙이면 링크 테스트는 처음부터 통과한다. 그대로 회귀 방지용으로 둔다.
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인.**
- [ ] **Step 5: 커밋.**

### Task 7: 계정별 저장 내역 — 1단계에서 먼저, 지역별 목록과 관리 (결정 P2-C)

**Files:**
- Create: `app/saved_view.py`
- Modify:
  - `app/home.py`:
    - 계정이면 `saved_view.render()`를 맨 위에 그린다
    - '새로 검색하기'·'공고문 올리기'는 그 아래에 둔다
    - `cache_view` 호출을 없앤다
  - `app/tab_upload.py`:
    - '검수 완료로 저장' → 계정은 `saved.save_notice`, 게스트는 세션
    - 업로드 원본 바이트를 초안에 보관(`draft["file"] = (name, bytes)`, 첫 파일)
  - `app/sidebar.py`: 공고 목록 = 계정 저장 공고 + 공용 공고(`data/notices`) + 세션 공고
  - `app/tab_letters.py`: 계정이면 '이 건물 목록 저장' 버튼
- Delete: `app/cache_view.py` 쓰임 중 처음 화면 것. `tab_region`의 단건 조회는 Phase 3에서 기능째 지운다.
- Test: `tests/test_saved_view.py`

**Interfaces:**
- Consumes: Phase 1 `saved.*`, `account.is_member()`, `account.current()`, `tab_hunt.search(..., refresh=True)`
- Produces:
  - `saved_view.render() -> None`: 시·도 › 시·군·구로 묶은 `st.expander` 목록(`regions.locate`). 항목마다 보이는 것:
    - 사업명 · 연도 · 조건 요약(`NoticeConditions.summary()`) · 저장 시각
    - 버튼:
      - **불러오기**: `region_picker.select(sgg, all_dongs=True)`, `session_state["reviewed"]`, `pending_notice` → 작업 화면으로 간다
      - **다시 검색**: 그 지역 `tab_hunt.search(..., refresh=True)`
      - **파일**: `st.download_button`, 파일이 있을 때만
      - **조건 편집**: 그 공고를 초안 편집기로 연다. 저장하면 `saved.update_notice`
      - **삭제**: 확인 토글 뒤 `saved.delete_notice`
    - 건물 목록 항목: 이름 · 건수 · 근거 배지, 그리고 '불러오기'(지역·동 선택 + 안내문 선택 대장PK 복원)와 '삭제'
  - 저장 내역이 없으면 칸 대신 한 줄 안내만 보인다. 게스트는 "게스트는 저장 기능을 쓸 수 없습니다(로그인·회원가입)"와 버튼.
  - 버튼 key에 저장 행 id를 쓰고, 동작은 모두 `saved.*`의 `account_id` 조건을 거친다(다른 계정 id면 아무 일도 하지 않음).
  - `notice_hunter.hunt(..., known: list[NoticeConditions] | None = None)`: '검수된 공고가 있으면 검색하지 않음' 확인에 계정 저장 공고와 세션 공고도 넣는다. `tab_hunt.search`가 계정·세션 공고를 넘긴다.
  - 테스트 `test_saved_notice_skips_search`: 계정에 종로구 검수 공고가 있으면 공고·조례 검색이 `reviewed` 단계로 끝나고 `search_candidates` 호출이 0회다.

- [ ] **Step 1: 실패하는 테스트 작성**(AppTest, 임시 DB)
  - `test_member_sees_saved_first_grouped_by_region`: 계정에 서울 종로구 1건, 대구 동구 1건을 저장해 두고 처음 화면을 열면, '서울특별시 › 종로구', '대구광역시 › 동구' 묶음이 지역 선택 카드보다 위에 있다.
  - `test_load_saved_notice_goes_to_buildings`: '불러오기'를 누르면 `stage == "work"`이고, 사이드바 공고가 그 공고이며, 지역 동이 전체다.
  - `test_edit_and_delete_saved_notice`: '조건 편집'에서 경과연수 40으로 저장하면 `list_notices`에 반영된다. 삭제 확인 후 0건이고 파일도 없다.
  - `test_upload_save_goes_to_account_db`: 샘플 LLM으로 공고문을 추출하고 검수 완료로 저장하면, `saved_notices` 1건과 파일 1개가 생기고 `data/notices` 임시 폴더에는 아무것도 없다.
  - `test_guest_save_is_session_only`: 게스트가 저장하면 DB는 0건이고 "저장되지 않습니다" 안내가 보인다. 작업 화면 사이드바에는 그 공고가 있다.
  - `test_other_account_row_id_does_nothing`: 계정 B 세션에서 A의 행 id로 삭제 동작을 강제로 불러도 A의 행이 남는다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인**(새 파일, `tests/test_app_smoke.py`, `tests/test_account_ui.py`).
- [ ] **Step 5: 커밋.**

### Task 8: Phase 2 검증 — 전체 테스트, E2E, UI 점검

**Files:**
- Create: `tests/e2e/test_phase2.py`
- Modify: `README.md`(1단계 동선, 출처, 진단, 저장 내역)

- [ ] **Step 1: E2E 작성**
  - `test_saved_first_flow`: 가입 → 공고문 올리기(샘플 LLM) → 검수 완료로 저장
    - 처음 화면에서 지역 묶음으로 보인다
    - 불러오기 → 작업 화면
    - 1단계로 돌아와 조건 편집 → 저장 → 삭제
  - `test_ordinance_fallback_naming`: 공고 없는 지역(캐시로 빈 검색 결과)을 조회·판정하면 화면에 '1차 후보'가 없고 '소규모 노후 건축물'이 있다.
  - 그리고 Task 2·6의 E2E.
- [ ] **Step 2: 실행.**
  ```bash
  .venv/bin/python -m pytest -m e2e tests/e2e -q
  ```
  Expected: Phase 1의 3개를 포함해 모두 통과(게스트 카운터 테스트는 네트워크가 필요).
- [ ] **Step 3: 전체 테스트.**
  ```bash
  .venv/bin/python -m pytest -q
  ```
  Expected: 386개 + 이번에 더한 테스트가 모두 통과.
- [ ] **Step 4: UI 점검.** `impeccable detect app/`를 돌리고, 저장 내역 목록·출처 줄·배지·하이라이트 화면을 데스크톱과 390px 폭으로 한 장씩 캡처해 간격·대비를 확인한다.
- [ ] **Step 5: 커밋**(푸시하지 않는다).
