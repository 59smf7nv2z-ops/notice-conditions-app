# Phase 5 — 전 구간 E2E와 로컬 완료 점검 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 지시서의 전 구간을 실제 브라우저에서 한 흐름으로 검증하고, 로컬 완료 상태(테스트·고지·비밀값·문서)를 점검한다. 흐름은 다음과 같다:
1. 회원가입·동의 → 로그인(관할 없음)
2. 게스트 카운터
3. 휠 선택기
4. 동명 지자체·조례 폴백
5. 후보 목록·지도(좌표 불러오기, 네이버 지도, BCODE, 경계)
6. 안내문 출력
7. 상급자 보고서(HWP·HWPX → Word)

**Architecture:**
- **흐름 테스트:** `tests/e2e/test_journey.py` 한 모듈에 단계별 테스트 함수를 순서대로 둔다. 서버 하나와 브라우저 페이지 하나를 모듈 범위로 같이 쓴다. 실패하면 어느 단계에서 끊겼는지 바로 보인다.
- **서버:** `E2E_PORT`(8765, NCP 등록됨)에 띄운다. 네이버 지도가 실제로 인증되는 앱 화면을 검증하기 위해서다.
- **외부 호출:**
  - 대장은 서버 DB 캐시를 미리 채워 API를 부르지 않는다.
  - LLM은 샘플(mock)을 쓴다.
  - 네이버 지오코딩·지도는 실제로 부른다. 키가 없으면 그 단계만 건너뛴다.
- 기존 Phase별 E2E는 그대로 두고, 흐름 테스트에서 쓰는 도우미는 `tests/e2e/helpers.py`로 모은다. 지금은 `test_phase1`·`test_phase3`에 흩어져 있다.

**Tech Stack:** Playwright(sync), pytest, Streamlit 1.67, 네이버 Maps(Geocoding·JS v3).

**Spec:** 지시서 Phase 5와 '0. 작업 진행 규칙'(335개 테스트 유지, Phase마다 pytest+Playwright, LLM 고지 의무). 전체 계획은 `docs/superpowers/plans/2026-12-01-app-upgrade-overview.md`이다.

## Global Constraints

- 원격 푸시는 하지 않는다.
- 테스트는 실제 `data/app.db`·`data/notices`·`data/logs`를 건드리지 않는다(임시 폴더).
- 키 값은 테스트 출력·로그·스크린샷에 남기지 않는다.
- 끝 기준: 단위 테스트 전부 통과, E2E 전부(흐름 포함) **세 번 연속** 통과.

## 결정 (승인 요청)

| # | 질문 | 추천 |
|---|---|---|
| P5-A | 흐름에서 지오코딩을 진짜로 부를지 | 진짜 네이버 Geocoding을 부른다(BCODE 필터 확인이 목적). 대장 캐시는 종로구 청운동의 실제 형식 지번 4~5건(공개된 토지 지번, 개인정보 없음)으로 채운다. 실행마다 호출은 필지 수만큼(약 5회)이다. 키가 없으면 그 단계는 skip한다 |
| P5-B | 포트 | 흐름 서버는 `E2E_PORT`(8765)를 쓴다. 네이버 시험 페이지(`naver_harness`)도 같은 포트를 쓰지만, 모듈 범위라 차례로 켜고 끈다. 병렬 실행(`-n`)은 지원하지 않는다고 README에 적는다 |
| P5-C | 실제 HWP 견본 | 저장소에 HWP가 없고 LibreOffice는 HWP를 만들지 못한다. **개인정보 없는 보고서 틀 HWP 1개**를 주시면 `tests/fixtures/report_template.hwp`로 넣는다. 받기 전에는 HWP 단계를 '견본 없음'으로 skip하고, HWPX(테스트가 만든 파일)만 검증한다 |
| P5-D | LLM | 자동 흐름은 샘플(mock)로 돈다(비용·변동 없음). 실제 LLM으로 보고서 틀 채우기를 한 번 확인하는 `live` 테스트를 따로 둔다. 이 테스트는 `-m live`로만 돌고, 돌리기 전에 여쭙는다 |
| P5-E | Docker | 이 맥에 Docker가 없다. 이미지 빌드 검증은 국내 서버 이전 단계로 미룬다. 이번에는 Dockerfile이 `libreoffice-writer`·`fonts-nanum`·`/data` 볼륨을 갖췄는지 정적 테스트로만 확인한다 |

## Review Focus

- **재실행 사이 상태 누수:** 같은 ID로 회원가입하는 단계가 두 번째 실행에서 'ID 중복'으로 깨지면 안 된다. 서버마다 임시 DB를 새로 만들고, ID에는 실행마다 다른 꼬리를 붙인다(Task 1).
- **다시 그리는 중 클릭:** Streamlit이 다시 그리는 사이에 누른 클릭이 사라지는 것이 지금까지 E2E가 흔들린 주원인이다. 모든 클릭 앞에 `settle()`을 거치게 도우미를 통일한다(Task 1). Phase 3 이후 한 번 났던 원인 불명 실패도 세 번 연속 실행에서 다시 잡는다(Task 4).
- **네이버 인증이 늦게 실패하는 경우:** 지도는 그려진 뒤 인증 실패가 비동기로 온다. 흐름 테스트는 핀을 누르기 전에 인증 실패 신호(`window.__ncaNaverAuthFailed`)가 없는지 확인한다. 실패하면 Leaflet 경로로 같은 검증을 한다(Task 2).
- **안내문 파일이 화면과 다른 경우:** 내려받은 CSV가 같은 틀·같은 건물로 순수 함수(`targets.send_csv`)를 직접 부른 결과와 바이트 단위로 같아야 한다(Task 2).
- **LLM 고지 누락:** 나중에 LLM 버튼을 추가하면서 고지를 빼먹는 것을 막는다. `get_provider`를 부르는 화면 파일은 모두 `llm_notice`를 써야 한다는 정적 테스트를 둔다(Task 3).

---

### Task 1: E2E 도우미 모으기, 흐름 서버·페이지 준비 (결정 P5-B)

**Files:**
- Create: `tests/e2e/helpers.py`
  - 옮길 것: `settle`, `step`, `start_guest`, `pick_region`, `server_db`, `WAIT`, `to_candidates`
  - 새로: `click(locator)`(settle 뒤 클릭), `seed_ledger(data, sgg, bjdong, items)`
- Modify: `tests/e2e/test_phase*.py`(import만 바꿈), `tests/e2e/conftest.py`
  - `journey_server`(module 범위): `E2E_PORT`로 띄우고, 데이터 폴더와 `.env`의 네이버 키를 넘긴다. 키 값은 출력하지 않는다.
  - `journey_page`(module 범위): 뷰포트 1280×900, 다운로드 허용.
- Test: 기존 E2E 전부 통과(동작 변화 없음)

**Steps:**
- [ ] 도우미를 옮기고 기존 E2E를 돌려 그대로 통과하는지 확인한다.
- [ ] 흐름 서버·페이지 fixture를 만든다. 포트가 이미 쓰이고 있으면 "8765 사용 중: 시험 페이지나 앱을 끄세요"로 실패한다.
- [ ] 커밋한다.

### Task 2: 전 구간 흐름 `tests/e2e/test_journey.py` (결정 P5-A, P5-C, P5-D)

**Files:**
- Create: `tests/e2e/test_journey.py`, `tests/fixtures/README.md`(HWP 견본 자리와 조건)
- Modify: 필요하면 앱 쪽 `aria-label`·`key`만 보탠다. 동작은 바꾸지 않는다.

단계별 테스트(이름 순서대로 실행, 앞 단계가 실패하면 뒤는 skip):

- `test_j1_signup_consent_login`
  - 회원가입 화면에 '관할' 글자가 없다.
  - 약관 하나만 체크하면 막힌다.
  - 둘 다 체크하면 가입된다.
  - 로그아웃 → 로그인한다.
  - DB의 `consents`에 두 약관과 버전 `2026-12-01`이 있다.
- `test_j2_guest_counter`: 새 브라우저 컨텍스트에서 게스트로 시작해 공고 검색을 한 번 한다(실제 검색 1회). `usage_daily`에 `guest:` subject의 `search_api`가 1 이상이고, `guests.ip_hash`에 IP 원문이 없다.
- `test_j3_wheel_and_same_name_search`
  - 회원 페이지에서 '지역 이름으로 찾기'에 '중구'를 치면 여러 시·도의 중구가 후보로 나온다.
  - '대전 중구'를 고르면 휠이 대전광역시 → 중구에 맞춰진다.
  - 이어서 휠로 서울특별시 → 종로구를 고른다.
- `test_j4_ordinance_fallback`: 종로구는 공고 없이 조례 기준이다. 화면 이름이 '소규모 노후 건축물'이다(공고 검색 캐시는 비어 있음).
- `test_j5_candidates_and_map`(지오코딩 키가 없으면 지도 부분 skip)
  - 청운동을 고르고 '조회·판정'을 누른다(저장된 대장이라 API 0회).
  - '지도 좌표 불러오기'를 누르면 캡션에 '네이버 N회'가 나오고, 찾은 좌표가 1개 이상이다.
  - 네이버 지도:
    - 인증 실패 신호가 없다.
    - 경계 수는 정적 파일의 법정동 수와 같다(`map.data` 개수).
    - 줌 16 이상에서 핀을 누르면 '선택한 건물'이 나온다.
    - 동 경계를 누르면 '선택한 법정동'이 나온다.
  - 인증이 실패하면 같은 검증을 Leaflet 경로로 한다.
- `test_j6_letters_output_matches_pure_function`
  - ③에서 판정 상태를 고르고 문자 틀을 둔다.
  - '확인했습니다'를 체크하고 문자용 CSV를 내려받는다.
  - 같은 건물·틀·기준일로 `targets.send_csv`를 직접 부른 결과와 바이트 단위로 같다.
- `test_j7_report_hwpx_and_hwp`
  - '상급자 보고서' → '보고서 틀로 만들기'로 간다.
  - HWPX(테스트가 만든 표 병합 견본)를 올리면 구조 미리보기의 표 크기가 맞다.
  - 'AI로 보고서 쓰기'(mock)를 누르고 Word를 내려받으면 표 크기가 틀과 같다.
  - `tests/fixtures/report_template.hwp`가 있으면 같은 흐름을 한 번 더 한다(없으면 skip, 사유 표시).
- `test_j8_step_roundtrip_keeps_state`: 1 ↔ 2 ↔ 3 ↔ 보고서를 오가도 조회 결과·필터·고른 건물·불러온 좌표가 남는다.

`live` 표시(기본 실행 제외, 결정 P5-D):
- `tests/live/test_report_live.py::test_real_llm_fills_template_shape`
  - 실제 LLM으로 `plan_llm`을 부르고, 경고 없이 표 행·열이 맞는지 확인한다.
  - 돌리기 전에 사용자에게 묻는다.

**Steps:**
- [ ] 단계 테스트를 하나씩 쓰고 그 단계까지 통과시킨다(j1 → j8).
- [ ] HWP 견본이 없으면 j7의 HWP 부분이 skip되는지 확인한다.
- [ ] 커밋한다.

### Task 3: 로컬 완료 정적 점검 `tests/test_local_ready.py` (결정 P5-E)

- `test_llm_call_sites_show_notice`: `app/*.py` 중 `get_provider(`를 쓰는 파일은 모두 `llm_notice.button` 또는 `llm_notice.note`를 쓴다.
- `test_no_secrets_tracked`
  - `git ls-files`에 `.env`가 없다.
  - `.env`가 있으면 그 안의 값(8자 이상)이 추적 파일 어디에도 없다. 값은 출력하지 않고 파일 이름만 보고한다.
- `test_env_example_lists_all_env_reads`: 코드에서 읽는 환경변수 이름(`os.environ.get("…")`, `getenv`)이 모두 `.env.example`에 있다. `PATH` 같은 시스템 변수는 제외한다.
- `test_dockerfile_has_office_and_volume`: Dockerfile에 `libreoffice-writer`, `fonts-nanum`, `VOLUME /data`, `EXPOSE 8501`이 있다.
- `test_baseline_test_count`: 수집된 테스트 수가 지시서의 기준선 335개 이상이다(지금 490개).

**Steps:**
- [ ] 테스트를 쓰고 실패하는 항목을 고친다(빠진 환경변수 설명 등).
- [ ] 커밋한다.

### Task 4: 안정성·문서 마무리

**Files:** `README.md`(E2E 실행법: 흐름 테스트·포트·HWP 견본·live), `docs/superpowers/plans/2026-12-01-app-upgrade-overview.md`(Phase별 완료 표시와 남은 일: 국내 서버 이전, Docker 빌드, 실제 HWP·LLM 확인)

**Steps:**
- [ ] `.venv/bin/python -m pytest -q --deselect tests/test_stage7.py::test_hunt_without_keys_falls_back`를 돌려 전부 통과하는지 확인한다.
- [ ] `.venv/bin/python -m pytest -m e2e tests/e2e -q`를 **세 번 연속** 돌린다. 한 번이라도 실패하면 원인을 고치고 처음부터 다시 세 번 돌린다.
- [ ] `impeccable detect app/`를 돌린다.
- [ ] 흐름의 주요 화면(지도, 안내문, 보고서)을 0.5배 크기로 캡처해 한 장으로 보고한다.
- [ ] 커밋한다(푸시하지 않음).
