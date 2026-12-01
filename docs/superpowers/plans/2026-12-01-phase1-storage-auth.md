# Phase 1 — 영구 저장소·캐시·인증·사용량·세션 연속성 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** SQLite 저장소를 세우고, 그 위에 계정(ID+비밀번호 해시, 약관 동의 기록), 게스트 식별, 사용량 카운터·한도, 대장·공고 검색 캐시, 계정별 저장 리포지토리를 만든다. 로그인 화면에서 관할 지자체 선택을 없애고, 단계를 오가도 작업 상태가 남게 한다.

**Architecture:** `core/store/`만 SQL을 안다(나머지는 함수 호출만). 연결은 호출마다 짧게 열고 닫는다(WAL, `busy_timeout`). 사용량은 `contextvars`로 "지금 누구의 실행인지"를 core까지 흘려, 외부 호출 지점(대장 API, 네이버·보조금 포털, LLM 사용 기록)에서 한 줄로 센다.

**Tech Stack:** sqlite3, hashlib.scrypt, hmac, contextvars(모두 표준), Streamlit `st.context`(헤더·쿠키·IP), components v2(쿠키 쓰기), Playwright(E2E).

**Spec:** 지시서 Phase 0·1. 전체 계획: `docs/superpowers/plans/2026-12-01-app-upgrade-overview.md`. 거기 있는 Global Constraints와 결정 A~G의 승인을 전제로 한다.

## Global Constraints

- 전체 계획의 Global Constraints를 모두 따른다.
- 비밀번호는 `scrypt`(n=2**14, r=8, p=1, dklen=32, salt 16바이트) 해시로만 저장한다. 형식: `scrypt$16384$8$1$<salt b64>$<hash b64>`.
- 로그인 ID 규칙: 소문자로 바꾸고 앞뒤 공백을 없앤 뒤 `^[a-z0-9_.-]{4,32}$`에 맞아야 한다. 비밀번호는 8자 이상.
- 약관 키는 `privacy`, `service`, 버전은 `2026-12-01`. 둘 다 필수다.
- 사용량 종류(`kind`)는 정확히 `building_api`, `search_api`, `llm_call`, `llm_tokens`. 날짜는 Asia/Seoul 기준 `YYYY-MM-DD`.
- 한도 환경변수 `GUEST_DAILY_LIMIT`, `ACCOUNT_DAILY_API_LIMIT`, `ACCOUNT_DAILY_LLM_TOKENS`의 기본값은 0이다(0 = 무제한).
- 게스트 쿠키 이름은 `nca_guest`, 값은 `{uuid4 hex}.{HMAC-SHA256(APP_SECRET, uuid) hex 앞 32자}`, `Max-Age=31536000; Path=/; SameSite=Lax`. IP 원문은 저장하지 않는다.
- LLM 고지 문구(정확히): `외부 LLM으로 데이터가 전송됩니다. 개인정보·민감정보 포함 여부를 확인하세요.`

## Review Focus

(전체 계획의 Review Focus 다섯 가지를 아래 Task에 테스트로 넣었다: 동시 쓰기 → Task 1, ID 중복·약관 버전 → Task 2, 쿠키 없는 게스트 → Task 4, 갱신 실패 시 캐시 보존 → Task 5.)

---

### Task 0: 기준 코드 맞추기 (결정 A 승인 후)

**Files:** 코드 변경 없음. git 작업과 기준선 측정만 한다.

- [ ] **Step 1: 남은 수정 커밋.** 보조금 포털 다시 시도, 검수 공고 조건 표시, 광주 사업 지역을 하나의 커밋으로 만든다.
  ```bash
  git add app/home.py app/tab_hunt.py core/conditions.py core/notice_hunter.py tests/test_app_smoke.py tests/test_bojo.py
  git commit -m "공고 검색: 포털 일시 오류 다시 시도·원인 안내, 검수 공고 조건 표시, 전남광주 본청 사업 지역 구분"
  ```
- [ ] **Step 2: 앱 저장소 main 합치기.**
  ```bash
  git fetch app
  git merge app/main
  ```
  `5dc2dd6`은 이미 `app/main`의 조상이라, 충돌은 Step 1 커밋과 `7c9f4ff`가 함께 고친 파일에서만 날 수 있다(`app/home.py`, `app/tab_hunt.py`, `tests/test_app_smoke.py`). 두 쪽 변경을 모두 살린다.
- [ ] **Step 3: 중복 폴더 지우기(결정 A).**
  ```bash
  git rm -r notice-conditions-upload
  ```
  그다음 `pytest --collect-only -q | tail -1`로 테스트 수가 몇 개 줄었는지 기록한다.
- [ ] **Step 4: 기준선 재기.**
  ```bash
  .venv/bin/python -m pytest -q --deselect tests/test_stage7.py::test_hunt_without_keys_falls_back
  ```
  Expected: 모두 통과. 통과 수를 이 문서 맨 아래 '기준선'에 적는다(지시서의 335개와 맞는지 확인).
- [ ] **Step 5: 커밋.** 합치기와 폴더 삭제를 커밋한다.

### Task 1: 저장소 경로·연결·마이그레이션, Docker 준비

**Files:**
- Create:
  - `core/store/__init__.py`, `core/store/db.py`, `core/store/migrations/001_init.sql`(전체 계획의 스키마 그대로)
  - `Dockerfile`, `.dockerignore`
- Modify:
  - `tests/conftest.py`:
    - autouse로 `APP_DATA_DIR`·`APP_DB_PATH`·`APP_CACHE_DIR`를 `tmp_path` 아래로 돌린다.
    - 공고 폴더는 git이 추적하는 `data/notices` 파일만 담은 임시 복사본으로 돌린다. 로컬에서 저장한 공고가 테스트 결과를 바꾸지 않게 하기 위해서다(기준선 참고).
  - `.env.example`: 새 환경변수와 설명.
  - `.gitignore`: `data/app.db*`, `data/cache/`, `data/files/`
- Test: `tests/test_store_db.py`

**Interfaces:**
- Produces:
  - `data_dir() -> Path`: `APP_DATA_DIR`, 없으면 `<repo>/data`
  - `db_path() -> Path`: `APP_DB_PATH`, 없으면 `data_dir()/"app.db"`
  - `cache_dir() -> Path`: `APP_CACHE_DIR`, 없으면 `data_dir()/"cache"`
  - `connect(path: Path | None = None) -> sqlite3.Connection`: 컨텍스트 관리자. 커밋하거나 되돌린 뒤 닫는다. `row_factory=sqlite3.Row`, `PRAGMA foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout=5000`
  - `migrate(path: Path | None = None) -> int`: 아직 적용하지 않은 `migrations/NNN_*.sql`을 번호 순서로 한 트랜잭션씩 적용하고, 현재 버전을 돌려준다
  - `now() -> str`: UTC ISO 초 단위
  - `today() -> str`: Asia/Seoul `YYYY-MM-DD`

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_migrate_creates_tables_and_is_idempotent`: `migrate()`가 1을 돌려주고, 두 번째에도 1이다. `accounts`, `consents`, `guests`, `usage_daily`, `api_cache`, `saved_notices`, `saved_building_lists`, `templates` 테이블이 있다.
  - `test_paths_follow_env`: `APP_DB_PATH`를 바꾸면 그 경로에 파일이 생긴다. `APP_DATA_DIR`만 주면 `db_path()`가 그 아래 `app.db`다.
  - `test_concurrent_writes_do_not_lock`: 스레드 두 개가 각각 200번 `INSERT … ON CONFLICT … amount=amount+1`를 실행하면 합이 400이다(`sqlite3.OperationalError` 없음).
- [ ] **Step 2: 실행해 실패 확인.**
  ```bash
  .venv/bin/python -m pytest tests/test_store_db.py -q
  ```
  Expected: `ModuleNotFoundError: core.store`.
- [ ] **Step 3: 구현.** `core/store/db.py`와 `001_init.sql`을 만든다. `Dockerfile`은 `python:3.12-slim` 기반이다.
  - `apt-get install -y --no-install-recommends libreoffice-writer fonts-nanum`
  - `pip install -r requirements.txt`
  - `ENV APP_DATA_DIR=/data`, `VOLUME /data`
  - `EXPOSE 8501`
  - `CMD streamlit run app/main.py --server.port 8501 --server.address 0.0.0.0`

  `.dockerignore`에는 `.env`, `.venv`, `data/app.db*`, `tests`, `docs`를 넣는다.
- [ ] **Step 4: 통과 확인.** 같은 명령으로 PASS를 확인한다. Docker가 없으면 `docker build`는 건너뛰었다고 기록한다(결정 F).
- [ ] **Step 5: 커밋.**

### Task 2: 계정·비밀번호 해시·약관 동의 기록

**Files:**
- Create: `core/store/accounts.py`, `core/store/terms.py`
- Test: `tests/test_accounts.py`

**Interfaces:**
- Consumes: `connect`, `now`(Task 1)
- Produces:
  - `terms.Terms(key: str, version: str, title: str, body: str)`: frozen dataclass
  - `terms.TERMS: dict[str, Terms]`: 키는 `"privacy"`, `"service"`
  - `accounts.Account(id: int, login_id: str, created_at: str)`: frozen
  - `accounts.AccountError(ValueError)`: 화면에 그대로 보여 줄 한국어 메시지를 담는다
  - `hash_password(password: str) -> str`, `verify_password(password: str, stored: str) -> bool`(`hmac.compare_digest`)
  - `normalize_login_id(raw: str) -> str`: 규칙에 안 맞으면 `AccountError`
  - `create_account(login_id: str, password: str, agreed: dict[str, str]) -> Account`: `agreed`는 `{terms_key: version}`. 필수 약관이 현재 버전으로 모두 있어야 한다
  - `authenticate(login_id: str, password: str) -> Account | None`: 성공하면 `last_login_at`을 고친다. 비활성 계정은 None
  - `missing_consents(account_id: int) -> list[str]`: 최신 동의 버전이 현재 버전과 다른 약관 키
  - `record_consents(account_id: int, keys: list[str]) -> None`: 현재 버전으로 행을 더한다(지우지 않는다)
  - `bootstrap_from_env() -> Account | None`: `APP_ID`/`APP_PASSWORD`가 있고 그 ID 계정이 없으면 동의 없이 만든다

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_password_hash_roundtrip_and_format`: `hash_password("pw123456")`가 `scrypt$16384$8$1$`로 시작한다. 맞는 비밀번호는 `verify_password` True, 틀리면 False. 같은 비밀번호도 해시 두 개가 서로 다르다(salt).
  - `test_login_id_is_normalized_and_unique`: `create_account(" Admin ", …)`의 `login_id`가 `"admin"`이다. 이어 `create_account("admin", …)`는 `AccountError("이미 있는 ID입니다")`.
  - `test_invalid_id_or_short_password_rejected`: `"ab"`와 `"한글아이디"`는 ID 규칙 위반, `"short"`는 비밀번호 길이 위반으로 `AccountError`.
  - `test_signup_requires_both_terms_at_current_version`: `agreed={"privacy": "2026-12-01"}`만 주면 `AccountError("필수 약관에 동의해야 합니다")`. 둘 다 주면 `consents` 행이 2개 생긴다.
  - `test_terms_version_bump_asks_again`: 동의한 계정의 `missing_consents`는 `[]`다. `TERMS["service"]`를 버전 `"2027-01-01"`로 monkeypatch하면 `["service"]`가 되고, `record_consents` 뒤에는 다시 `[]`다.
  - `test_authenticate`: 맞으면 `Account`이고 `last_login_at`이 채워진다. 틀린 비밀번호, 없는 ID, `disabled=1`이면 None.
  - `test_bootstrap_from_env_creates_admin_once`: `APP_ID=admin`, `APP_PASSWORD=pw123456`으로 두 번 불러도 계정은 1개다. `missing_consents`는 `["privacy", "service"]`.
- [ ] **Step 2: 실행해 실패 확인.**
  ```bash
  .venv/bin/python -m pytest tests/test_accounts.py -q
  ```
- [ ] **Step 3: 구현.** `terms.py`에 약관 본문(한국어)을 쓴다. 각 본문에 반드시 들어갈 항목은 아래와 같다.
  - **privacy(개인정보 수집·이용 동의):**
    - 수집 항목: 로그인 ID, 비밀번호 해시, 동의 기록, 서비스 사용량, 접속 IP의 일방향 해시
    - 목적: 계정 관리, 사용량 관리
    - 보유 기간: 탈퇴(계정 삭제) 때까지. 사용량은 1년
    - 동의를 거부할 권리와 거부할 때의 불이익(가입 불가)
    - 추후 이메일 인증을 도입하면 다시 동의를 받는다는 안내
  - **service(서비스 이용 수칙):**
    - 결과는 '자격 후보'이며 최종 선정은 담당자가 한다
    - 외부 LLM 전송 고지: 공고 조건 추출, 안내문 틀, 상급자 보고서 틀의 글이 외부 LLM 공급자로 전송된다. 개인정보·민감정보를 넣지 않는다
    - 건축물대장은 공공데이터이며 조회 결과는 서버에 캐시된다
    - 계정 공유 금지
- [ ] **Step 4: 통과 확인.**
- [ ] **Step 5: 커밋.**

### Task 3: 로그인·회원가입·게스트 화면 (관할 선택 삭제)

**Files:**
- Create: `app/account.py`
- Modify:
  - `app/main.py`:
    - 로그인 관문: `account.current()`가 None이면 `account.render_gate()`를 그리고 `st.stop()`
    - 시작할 때 `store.db.migrate()`, `accounts.bootstrap_from_env()`
  - `app/sidebar.py`: `officer.render` 대신 `account.render_status(sb)`(현재 사용자, 로그아웃)
  - 관할 `lawd_cd` 대신 고른 지역 코드를 쓴다:
    - `app/home.py`: `officer.get()` → `account.current()`, `session["lawd_cd"]` → `reg.sigungu_cd`
    - `app/tab_region.py`: → `ctx.sigungu_cd`
- Delete: `app/officer.py`, `tests/test_officer.py`
- Test: `tests/test_account_ui.py`. `tests/test_app_smoke.py`의 로그인 픽스처도 새 세션 키로 바꾼다.

**Interfaces:**
- Consumes: `accounts.*`, `terms.TERMS`(Task 2)
- Produces:
  - `account.SESSION_KEY = "account"`
  - `account.current() -> dict | None`: `{"account_id": int | None, "login_id": str | None, "guest": bool}`
  - `account.is_member() -> bool`: 로그인한 계정이면 True, 게스트면 False
  - `account.render_gate() -> None`: 탭 세 개
    - '로그인': ID, 비밀번호
    - '회원가입': ID, 비밀번호, 비밀번호 확인, 약관 두 개(본문은 `st.expander` 안), 필수 체크박스 두 개
    - '게스트로 계속': 버튼
  - 로그인했는데 `missing_consents`가 있으면 동의 화면을 먼저 보여 주고, 동의해야 들어간다.
  - `account.render_status(container) -> None`

- [ ] **Step 1: 실패하는 테스트 작성** (`streamlit.testing.v1.AppTest`, 임시 DB)
  - `test_login_screen_has_no_jurisdiction_picker`: 관문 화면에 `selectbox` 라벨 "시·도"·"시·군·구"가 없고, 글자 "관할"이 없다.
  - `test_signup_needs_both_checkboxes_then_logs_in`: 체크박스 하나만 켜고 가입하면 오류가 나고 계정이 0개다. 둘 다 켜면 계정이 1개 생기고 처음 화면(단계 표시줄)이 보인다.
  - `test_login_wrong_password_shows_error`
  - `test_guest_enters_without_account`: '게스트로 계속'을 누르면 처음 화면이 보이고 `current()["guest"] is True`다.
  - `test_bootstrap_admin_must_consent_first`: env 관리자로 로그인하면 동의 화면이 먼저 나오고, 동의한 뒤 처음 화면이 보인다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.** 화면 문구는 기존 행정 용어 톤을 따른다. 오류 메시지는 `AccountError` 문구를 그대로 쓴다.
- [ ] **Step 4: 통과 확인**(새 파일과 `tests/test_app_smoke.py`).
- [ ] **Step 5: 커밋.**

### Task 4: 게스트 식별·사용량 카운터·한도

**Files:**
- Create: `core/store/usage.py`, `app/guest.py`
- Modify:
  - `core/building_api.py`: `fetch_page`가 HTTP 요청 한 번마다 `usage.record("building_api")`
  - `core/notice_hunter.py`: 네이버 요청 한 번, `_bojo_post` 한 번마다 `usage.record("search_api")`
  - `core/llm/usage_log.py`: `record()` 안에서 `usage.record("llm_call")`, 그리고 입력+출력 토큰 수만큼 `usage.record("llm_tokens", n)`
  - `app/main.py`: 실행마다 `usage.set_subject(...)`. 계정이면 `account:{id}`, 게스트면 `guest.subject()`
  - 한도 확인 지점에서 `LimitExceeded`를 잡아 `st.error`로 보여 준다: `app/tab_region.py`(조회·판정), `app/tab_hunt.py`(검색·추출), `app/tab_upload.py`(추출), `app/tab_letters.py`(AI 틀)
- Test: `tests/test_usage.py`, `tests/test_guest.py`

**Interfaces:**
- Consumes: `connect`, `today`(Task 1)
- Produces:
  - `usage.KINDS = ("building_api", "search_api", "llm_call", "llm_tokens")`
  - `usage.set_subject(subject: str | None) -> None`, `usage.subject() -> str | None`: `ContextVar` 기반이라 Streamlit 실행 스레드마다 따로 잡힌다
  - `usage.record(kind: str, amount: int = 1) -> None`: subject가 None이면 아무것도 하지 않는다(테스트·CLI). 저장 실패는 삼키고 로그만 남긴다(사용량 때문에 조회가 멈추지 않게)
  - `usage.today_total(subject: str, kinds: tuple[str, ...]) -> int`
  - `usage.LimitExceeded(RuntimeError)`: 화면용 한국어 메시지
  - `usage.guard(kind: str) -> None`: 한도가 0보다 크고 오늘 합계가 한도 이상이면 `LimitExceeded`. 한도 적용 방식은 이렇다.
    - 게스트: `GUEST_DAILY_LIMIT`를 `building_api`+`search_api`+`llm_call` 합계에 건다.
    - 계정: `ACCOUNT_DAILY_API_LIMIT`를 같은 합계에, `ACCOUNT_DAILY_LLM_TOKENS`를 `llm_tokens`에 건다.
  - `guest.COOKIE = "nca_guest"`
  - `guest.sign(uid: str) -> str`, `guest.verify(value: str) -> str | None`
  - `guest.client_ip() -> str`: `X-Forwarded-For`의 첫 값, 없으면 `st.context.ip_address`, 그것도 없으면 `"unknown"`
  - `guest.subject() -> str`: 쿠키가 없거나 서명이 틀리면 새 uid를 `st.session_state`에 두고, 쿠키 쓰기 컴포넌트를 한 번 그린다. `guests` 행을 upsert하고 `guest:{uid}`를 돌려준다

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_record_accumulates_per_day_and_kind`: `set_subject("account:1")` 후 `record("building_api")` 3번, `record("llm_tokens", 120)` 하면 각 합계가 3과 120이다. 날짜를 monkeypatch해 다음 날이 되면 0이다.
  - `test_no_subject_is_noop`
  - `test_guard_unlimited_by_default`: env가 없으면 1000번 기록해도 `guard`가 통과한다.
  - `test_guard_blocks_guest_when_limit_set`: `GUEST_DAILY_LIMIT=2`에서 `guest:x`로 2번 기록하면 `guard("building_api")`가 `LimitExceeded`. 계정 subject는 같은 상황에서 통과한다.
  - `test_account_token_limit`: `ACCOUNT_DAILY_LLM_TOKENS=100`에서 토큰 100을 기록하면 `guard("llm_call")`가 `LimitExceeded`.
  - `test_cookie_sign_verify`: `verify(sign(u)) == u`. 서명 한 글자를 바꾸거나 다른 `APP_SECRET`이면 None.
  - `test_guest_without_cookie_keeps_one_id_per_session`: AppTest로 쿠키 없이 두 번 다시 그려도 subject가 같고, `guests` 행은 1개다. `ip_hash`에는 IP 원문이 없다.
  - `test_registry_fetch_counts_calls`: `responses`로 대장 API 2쪽을 흉내 내면 `building_api` 합계가 2다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.** 쿠키 쓰기는 components v2의 작은 JS 하나다: `document.cookie = data.cookie`. https일 때만 `Secure`를 붙인다. `APP_SECRET`이 없으면 프로세스마다 `secrets.token_hex(32)`를 쓰고, 화면 아래에 "재시작하면 게스트 식별이 초기화됩니다"를 한 번 보여 준다.
- [ ] **Step 4: 통과 확인.**
- [ ] **Step 5: 커밋.**

### Task 5: 건축물대장·공고 검색 캐시 (수동 갱신)

**Files:**
- Create: `core/store/cache.py`
- Modify:
  - `app/tab_region.py`:
    - `run_region`에 `fetch=cache.fetch_dong_cached` 넘기기
    - "대장 다시 조회(API)" 버튼: 고른 동의 `raw_cache`를 비우고 `refresh=True`로 부른다
    - 저장 시각 표시
  - `core/notice_hunter.py`: `hunt(..., refresh: bool = False)` 캐시-어사이드. 검수 공고 확인이 먼저다
  - `app/tab_hunt.py`: '다시 검색' → `refresh=True`, 캐시 결과면 "저장된 검색 결과(YYYY-MM-DD) · 다시 검색으로 갱신"
  - `app/main.py`와 `app/state.py`의 "조회 데이터는 저장되지 않습니다" 문구를 바꾼다(결정 B)
- Test: `tests/test_api_cache.py`

**Interfaces:**
- Consumes: `connect`, `now`(Task 1), `usage.record`(Task 4, 캐시가 맞으면 호출하지 않으니 세지 않는다)
- Produces:
  - `cache.get(namespace: str, key: str) -> tuple[str, str] | None`: `(payload, fetched_at)`
  - `cache.put(namespace: str, key: str, payload: str) -> None`
  - `cache.fetch_dong_cached(sigungu_cd: str, bjdong_cd: str, refresh: bool = False) -> building_api.DongResult`: 캐시가 맞으면 `api_calls=0`. DataFrame은 `to_json(orient="split")`로 넣고 `read_json(…, orient="split", dtype=False)`로 꺼낸다
  - `cache.fetched_at_dong(sigungu_cd: str, bjdong_cd: str) -> str | None`
  - `notice_hunter.hunt(..., refresh: bool = False)`: 캐시에는 후보 목록(`Candidate` 필드들)만 넣는다. LLM 추출 결과는 넣지 않는다

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_dong_cache_roundtrip_keeps_string_codes`: `bjdongCd="01010"`, `platGbCd="0"`, 숫자 `totArea=123.4`인 DataFrame을 넣었다 꺼내면 `df.equals`다(코드가 정수로 바뀌지 않는다).
  - `test_second_fetch_uses_cache_no_api_call`: `responses`에 대장 API를 1번만 등록한다. 두 번 부르면 두 번째 `api_calls == 0`이고 HTTP 호출은 1번이다.
  - `test_refresh_failure_keeps_old_cache`: 캐시가 있는 상태에서 `refresh=True`로 부르고 API가 500(재시도 후)으로 실패하면 예외가 난다. 이어 `refresh=False`로 부르면 예전 데이터가 그대로 나온다.
  - `test_hunt_cached_until_refresh`: 첫 `hunt`는 `search_candidates` 1회, 두 번째는 0회, `refresh=True`면 다시 1회.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인**(새 파일, `tests/test_stage7.py`, `tests/test_bojo.py`, `tests/test_app_smoke.py`).
- [ ] **Step 5: 커밋.**

### Task 6: 계정별 저장 리포지토리 (화면은 Phase 2·4)

**Files:**
- Create: `core/store/saved.py`
- Test: `tests/test_saved_repo.py`

**Interfaces:**
- Consumes: `connect`, `now`, `data_dir`(Task 1)
- Produces(모든 함수의 첫 인자는 `account_id: int`이고, 다른 계정의 행은 읽거나 지울 수 없다):
  - 공고:
    - `save_notice(account_id, notice: NoticeConditions, file: tuple[str, bytes] | None = None) -> int`: 파일은 `data_dir()/"files"/str(account_id)/f"{sha256}{ext}"`에 쓴다
    - `list_notices(account_id) -> list[SavedNotice]`: `SavedNotice(id, sigungu_cd, title, notice: NoticeConditions, file_name, created_at, updated_at)`
    - `update_notice(account_id, id, notice) -> None`
    - `delete_notice(account_id, id) -> None`: 파일도 지운다. 같은 파일을 다른 행이 쓰면 남긴다
    - `notice_file(account_id, id) -> tuple[str, bytes] | None`
  - 건물 목록:
    - `save_building_list(account_id, sigungu_cd, label, basis, notice_id, bjdong_cds, pks) -> int`
    - `list_building_lists(account_id) -> list[SavedList]`
    - `delete_building_list(account_id, id) -> None`
  - 틀:
    - `save_template(account_id, kind: Literal["letter", "report"], name: str, body: str, meta: dict | None = None) -> int`: 같은 이름이면 덮어쓴다
    - `list_templates(account_id, kind) -> list[SavedTemplate]`
    - `delete_template(account_id, id) -> None`

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_notice_save_list_update_delete_with_file`
  - `test_other_account_cannot_read_or_delete`: 계정 B로 A의 행을 `delete_notice`하면 아무 변화가 없고, `list_notices(B)`는 `[]`다.
  - `test_template_same_name_overwrites`
  - `test_account_delete_cascades`: 계정 행을 지우면 저장 행이 모두 사라진다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인.**
- [ ] **Step 5: 커밋.**

### Task 7: 외부 LLM 전송 고지

**Files:**
- Create: `app/llm_notice.py`
- Modify(합친 뒤 `app/main` 기준 key):
  - `app/tab_upload.py`: '공고문에서 조건 추출'(`home-upload-run`)
  - `app/home.py`, `app/tab_hunt.py`:
    - '공고·조례 검색'(`home-search`): 찾으면 바로 추출한다
    - '고른 글 N건에서 조건 뽑아 합치기'(`home-extract`)
  - `app/tab_letters.py`: 'AI로 만들기'(`ai-sms`, `ai-email`)
  - 합친 코드에서 버튼 없이 LLM을 부르는 곳이 있으면 버튼을 눌렀을 때만 부르게 바꾼다. 찾는 법: `grep -rn "get_provider(" app/`로 호출 지점을 모두 확인한다
- Test: `tests/test_llm_notice.py`

**Interfaces:**
- Produces:
  - `llm_notice.TEXT = "외부 LLM으로 데이터가 전송됩니다. 개인정보·민감정보 포함 여부를 확인하세요."`
  - `llm_notice.button(label: str, *, key: str, mock: bool = False, **kwargs) -> bool`: `st.columns([auto, 1])`에 버튼과 고지(`st.caption`)를 나란히 그린다. 샘플 모드(`mock=True`)에서는 고지 대신 "샘플 모드: 외부 전송 없음"

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_every_llm_button_has_notice`: AppTest로 업로드·검색·안내문 화면을 연다. 각 LLM 버튼 key(`home-upload-run`, `home-search`, `home-extract`, `ai-sms`, `ai-email`)에 대해 같은 열 묶음 안에 `TEXT` caption이 있는지 확인한다.
  - `test_screens_do_not_call_llm_until_button`: 처음 화면·작업 화면·안내문 화면을 열기만 하면 provider 호출이 0회다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인.**
- [ ] **Step 5: 커밋.**

### Task 8: 단계 이동 시 작업 상태 유지

**Files:**
- Modify:
  - `app/state.py`: `KEEP_WIDGETS: tuple[str, ...]`와 `keep_widgets() -> None`
  - `app/main.py`: 실행 맨 앞에서 `state.keep_widgets()`
  - 원인으로 밝혀진 위젯 key를 쓰는 화면들
- Test: `tests/test_session_continuity.py`

**배경:** Streamlit은 이번 실행에서 그리지 않은 위젯의 상태를 지운다. 그래서 1단계로 갔다 돌아오면 2·3단계의 필터·선택이 초기값으로 돌아간다. 공식 해결책은 실행마다 맨 앞에서 `st.session_state[k] = st.session_state[k]`로 다시 넣는 것이다. `data_editor`는 이 방법이 안 되므로 고른 대장PK를 일반 key(`letters-picked-pks`)에 따로 두고, 다시 그릴 때 기본 체크로 쓴다.

**Interfaces:**
- Produces: `state.keep_widgets()`. `KEEP_WIDGETS`에 있는 key 중 지금 session_state에 있는 것만 다시 넣는다. 위젯을 그리기 전에 불러야 한다.

- [ ] **Step 1: 실패하는 테스트 작성.** AppTest와 가짜 대장으로 진행한다.
  - 2단계에서 조회·판정한다. 상태 필터를 '확인 필요'만 남기고, 경과연수 범위를 바꾼다.
  - 3단계에서 '번호로 고르기'에 `2-3`을 넣는다.
  - 1단계로 갔다가 다시 2단계, 3단계로 간다.
  - 확인할 것:
    - 판정 결과 행 수가 같다(대장 API를 다시 부르지 않는다. 가짜 fetch 호출 수가 그대로)
    - 필터 값이 남아 있다
    - '선택 2건 / 보이는 …'이 그대로다
    - 검수한 공고 초안(`draft`)이 남아 있다
- [ ] **Step 2: 실행해 실패 확인.** 실패한 항목이 곧 `KEEP_WIDGETS` 후보다.
- [ ] **Step 3: 구현.** 실패한 위젯 key만 목록에 넣는다(전부 넣지 않는다).
- [ ] **Step 4: 통과 확인**(새 파일과 `tests/test_app_smoke.py`).
- [ ] **Step 5: 커밋.**

### Task 9: Phase 1 검증 — 전체 테스트, Playwright, UI 점검 (결정 C 승인 후)

**Files:**
- Create:
  - `requirements-dev.txt`: `playwright`, `pytest-playwright`
  - `tests/e2e/conftest.py`
  - `tests/e2e/test_phase1.py`
- Modify:
  - `pytest.ini`: 마커 `e2e`, `addopts = -m "not live and not e2e"`
  - `README.md`: 계정·게스트·환경변수·DB 경로·E2E 실행법

**Interfaces:**
- Produces: 픽스처 `app_url`(세션 범위)
  - 빈 포트로 `.venv/bin/python -m streamlit run app/main.py --server.headless true --server.port {port}`를 띄운다.
  - env: `APP_DATA_DIR`=임시 폴더, `LLM_PROVIDER=mock`, `APP_SECRET=e2e`
  - 대장 캐시는 픽스처 DataFrame으로 `cache.put`해서 미리 채운다(API를 부르지 않는다).
  - 헬스체크는 페이지 로드로 확인하고, 끝나면 프로세스를 끈다.

- [ ] **Step 1: 설치(결정 C).**
  ```bash
  .venv/bin/pip install -r requirements-dev.txt
  .venv/bin/python -m playwright install chromium
  ```
- [ ] **Step 2: E2E 작성**
  - `test_signup_consent_login`: 회원가입(체크박스 둘) → 로그아웃 → 로그인. 화면에 '관할'이 없다.
  - `test_guest_counter_recorded`: 게스트로 들어가 공고·조례 검색을 1회 하면(`hunt`는 mock) DB `usage_daily`에 `guest:` 행의 `search_api`가 1 이상이다.
  - `test_wheel_picker_and_step_roundtrip`:
    - 휠 선택기로 시·도 › 시·군·구 › 동을 고른다.
    - 후보 건물 찾기(캐시 대장)로 간다.
    - 3단계 → 1단계 → 2단계로 돈다.
    - 결과 행 수와 선택이 그대로다.
- [ ] **Step 3: 실행.**
  ```bash
  .venv/bin/python -m pytest -m e2e tests/e2e -q
  ```
  Expected: 3 passed.
- [ ] **Step 4: 전체 테스트.**
  ```bash
  .venv/bin/python -m pytest -q --deselect tests/test_stage7.py::test_hunt_without_keys_falls_back
  ```
  Expected: 기준선(Task 0) + 이번에 더한 테스트가 모두 통과.
- [ ] **Step 5: UI 점검.** `impeccable detect app/`. 새 로그인·회원가입 화면의 간격·대비·반응성 지적만 고친다.
- [ ] **Step 6: 커밋.** 이 단계에서는 푸시하지 않는다(전체 계획 0-3).

---

## 기준선

- 앱 저장소 `main`(`7c9f4ff`)만 따로 실행: 334 passed, 1 skipped(= 지시서의 335).
- 합친 뒤(`e6f1f20`, 중복 폴더 삭제 `99e6752`): **339 passed, 1 skipped, 3 deselected(live)**. 단, 로컬에만 있는 공고 JSON 8개를 치운 상태 기준이다.
- 그 JSON이 `data/notices`에 있으면 `test_letters_pick_range_and_block_editor`가 실패한다. 서울 전체 공고가 종로구 테스트에 잡혀 사이드바 편집 칸이 생기기 때문이다. Task 1에서 테스트가 실제 `data/notices` 대신 저장소에 있는 공고만 읽게 격리한다.
- 백업: `backup/before-upgrade` = `cffc62c`(합치기 직전, 미커밋 3건 포함).
