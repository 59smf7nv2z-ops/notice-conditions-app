# notice-conditions-app 고도화 — 전체 계획 (Phase 1~5)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 로컬에서 계정·영구 저장소·캐시·사용량 추적을 갖추고, 공고 검색·지도·안내문·상급자 보고서를 지시서대로 고도화한다. 국내 클라우드 배포는 다음 단계로 미룬다.

**Architecture:** 저장은 표준 라이브러리 `sqlite3` 위의 얇은 리포지토리 계층(`core/store/`)에 모은다. SQL은 이 패키지 안에만 두어, PostgreSQL로 옮길 때 이 패키지만 바꾼다. 화면은 지금처럼 Streamlit 위젯과 `st.components.v2` 경량 HTML/CSS/JS 컴포넌트로 만든다. 외부 호출(건축물대장·네이버·보조금 포털·LLM)은 한 곳씩 지나가게 해서 캐시·사용량 카운터·한도를 건다.

**Tech Stack:** Python 3.14, Streamlit 1.67(components v2), sqlite3(표준), hashlib.scrypt(표준), python-docx, pymupdf, lxml(설치됨), folium(폴백 지도), NAVER Maps JS v3(`ncpKeyId`), Playwright(개발용, 새로 설치), LibreOffice(Docker 이미지 안).

**Spec:** 사용자가 대화에 붙여 준 「notice-conditions-app 고도화 작업 지시서」(Phase 0~5). Phase별 세부 계획은 그 Phase를 시작할 때 이 문서 옆에 `2026-12-01-phaseN-*.md`로 쓴다. Phase 1 세부 계획: `2026-12-01-phase1-storage-auth.md`.

## Global Constraints

- 바로 코드를 고치지 않는다. Phase마다 계획 → 승인 → 구현 → 검증 순서.
- 기존 자동 테스트(지시서 기준 335개)가 계속 통과해야 한다. 새 기능마다 단위 테스트를 더한다.
- Phase가 끝날 때마다 `pytest`와 Playwright 실제 브라우저 테스트로 UI 상호작용을 검증한다.
- React 전용 라이브러리(`21st.dev`, `Transitions.dev` 등)는 설치하지 않는다. Streamlit 위젯과 경량 HTML/CSS/JS 컴포넌트만 쓴다.
- 외부 LLM 전송 지점마다 실행 버튼 바로 옆에 정확히 이 문구를 표시한다: *"외부 LLM으로 데이터가 전송됩니다. 개인정보·민감정보 포함 여부를 확인하세요."*
- DB 파일 경로와 캐시 경로는 환경변수로 바꿀 수 있어야 한다.
- `GUEST_DAILY_LIMIT=0`이 기본값이다(0 = 무제한). 숫자만 넣으면 바로 제한이 걸린다.
- 비밀번호는 해시로만 저장한다.
- 네이버 지도 스크립트는 `ncpClientId`가 아니라 **`ncpKeyId`** 파라미터를 쓴다. 환경변수는 `NAVER_MAP_KEY_ID`, `NAVER_MAP_KEY_SECRET`이다.
- 지오코딩은 `GET https://maps.apigw.ntruss.com/map-geocode/v2/geocode`로 하고, 헤더는 `x-ncp-apigw-api-key-id`, `x-ncp-apigw-api-key`, `Accept: application/json`을 쓴다. 요청에 `filter=BCODE@{법정동코드10자리}`를 붙이고, 응답의 `addresses[0].x`(경도)와 `addresses[0].y`(위도)를 읽는다. 결과는 DB에 영구 저장하지 않고 세션이나 단기 TTL 캐시에만 둔다.
- 공고 없이 조례 기준으로 판정할 때는 후속 단계에서 `"1차 후보"`라는 말을 쓰지 않고 `"소규모 노후 건축물"`로만 쓴다.
- 원문·출처 URL은 모두 새 탭으로 연다(`target="_blank" rel="noopener noreferrer"`).
- 상급자 보고서 출력은 Word(`.docx`) 한 가지 형식이다. HWP/HWPX 파싱에 `markitdown`을 쓰지 않는다.
- (기존 규칙) API 키는 `.env`에만 두고 코드·로그·화면에 값을 남기지 않는다. 푸시는 사용자가 지정한 원격(`app`)에만 한다.

## Review Focus

- **SQLite 동시 쓰기:** 두 브라우저 탭이 같은 계정으로 동시에 저장하면 "database is locked"가 나기 쉽다. WAL과 `busy_timeout`으로 막는다. 테스트는 Phase 1 Task 1에 있다(스레드 두 개가 동시에 `usage.record`).
- **로그인 ID 중복:** "Admin"과 " admin "이 서로 다른 계정이 되면 안 된다. 저장 전에 소문자로 바꾸고 앞뒤 공백을 없앤다. 테스트는 Phase 1 Task 2에 있다.
- **약관 버전 변경:** 약관 버전이 바뀌면 기존 사용자도 다음 로그인 때 다시 동의해야 한다. 테스트는 Phase 1 Task 2에 있다(`missing_consents`).
- **쿠키를 막은 게스트:** 쿠키가 없어도 앱은 동작해야 하고, 카운터는 세션 ID와 IP로 이어서 센다. 테스트는 Phase 1 Task 4에 있다.
- **대장 갱신 실패:** '다시 조회'가 API 오류로 실패해도 예전 캐시를 지우지 않고 오류만 보여야 한다. 테스트는 Phase 1 Task 5에 있다.

---

## 0. 시작 전 정리 (승인 필요)

1. **기준 코드 맞추기.** 지시서가 말하는 로그인(`app/officer.py`), 대장 캐시(`core/building_cache.py`), 저장 건물 화면(`app/cache_view.py`), 상급자 보고서(`core/report.py`), 대상 좁히기(`core/targets.py`)는 앱 저장소 `main`의 `7c9f4ff`("notice-conditions-app(main)와 합치기")에만 있다. 로컬 `streamlit-app`에는 없다. 순서는 이렇다.
   - 아직 커밋하지 않은 세 가지 수정(보조금 포털 다시 시도, 검수 공고 조건 표시, 광주 사업 지역)을 먼저 커밋한다.
   - `app/main`을 로컬로 합친다.
   - 테스트 기준선(지시서의 335개)을 이 상태에서 잰다.
2. **중복 폴더.** `app/main`에는 `notice-conditions-upload/`가 들어 있는데, 저장소 전체를 한 번 더 복사한 것으로 보인다(앱·코어·테스트가 겹침). 지우기를 제안한다. 테스트 335개에 이 폴더의 테스트가 섞여 있는지는 합친 뒤 확인한다.
3. **배포 주의.** Streamlit Cloud는 재시작할 때 디스크를 비운다. 그래서 Phase 1 이후 앱 저장소에 푸시하면 계정과 저장 내역이 재배포 때마다 사라진다. 국내 서버로 옮기기 전까지는 푸시하지 않거나, 이 점을 감수하는지 정해야 한다.

## 결정이 필요한 것 (추천안)

| # | 무엇 | 추천 |
|---|---|---|
| A | 위 0-1, 0-2 진행 | 진행 |
| B | 동 단위 건축물대장 조회 결과를 서버 DB에 영구 캐시. 예전 규칙은 "대장은 세션 메모리에만"이었지만, `app/main`은 이미 단건 조회 결과를 `data/building_cache.db`에 저장하고 있다 | 진행. 소유자 정보 없는 공공데이터만 저장하고, 화면 안내 문구를 바꾼다 |
| C | Playwright와 Chromium 내려받기(약 150MB). `requirements-dev.txt`에 넣고, 기본 `pytest`에서는 `-m "not e2e"`로 빼서 기존 테스트 속도를 지킨다 | 진행 |
| D | 네이버 Maps(Web Dynamic Map + Geocoding) 키. NCP에서 발급하고, 웹 서비스 URL에 `http://localhost:8501`을 등록한 뒤 `.env`에 `NAVER_MAP_KEY_ID`, `NAVER_MAP_KEY_SECRET`을 넣는다 | Phase 3 시작 전에 사용자가 발급. 키가 없으면 브이월드 → OSM 폴백으로 개발 |
| E | 법정동 경계 GeoJSON을 정적 데이터로 넣기. 전국 원본은 수십 MB라 단순화가 필요하다 | **승인.** 저장소를 가볍게 유지하는 방향으로 아래처럼 한다. 출처·라이선스는 Phase 3에서 확인한다 |
| F | LibreOffice와 Docker가 이 컴퓨터에 없다. HWP 변환 테스트와 `docker build` 검증에 필요하다 | Dockerfile은 쓰되, HWP 변환 테스트는 `soffice`가 없으면 건너뛴다(skip). 사용자가 Docker Desktop이나 LibreOffice를 설치하면 실제 검증 |
| G | 게스트 모드. 지금은 로그인해야만 앱을 쓸 수 있다 | 로그인 없이 '게스트로 계속'을 허용한다. 게스트는 저장 기능(공고·건물 목록·틀)만 못 쓰고 나머지는 같다 |

## DB 스키마 (`core/store/migrations/001_init.sql`)

SQLite 기준으로 쓰되 PostgreSQL에서도 통하는 타입만 쓴다(TEXT·INTEGER·REAL, 시각은 ISO-8601 UTC 문자열). PG로 옮길 때 바꿀 곳은 두 가지다: `INTEGER PRIMARY KEY` → `GENERATED ALWAYS AS IDENTITY`, `?` 자리표시자 → `%s`.

```sql
CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);

CREATE TABLE accounts (
  id INTEGER PRIMARY KEY,
  login_id TEXT NOT NULL UNIQUE,          -- 소문자·공백 제거 후 저장
  password_hash TEXT NOT NULL,            -- scrypt$n$r$p$salt$hash
  created_at TEXT NOT NULL,
  last_login_at TEXT,
  disabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE consents (                   -- 동의 이력(지우지 않고 쌓는다)
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  terms_key TEXT NOT NULL,                -- 'privacy' | 'service'
  terms_version TEXT NOT NULL,
  agreed_at TEXT NOT NULL
);
CREATE TABLE guests (
  guest_id TEXT PRIMARY KEY,              -- 서명 쿠키의 무작위 ID
  ip_hash TEXT NOT NULL,                  -- HMAC(APP_SECRET, IP) 앞 16자. IP 원문은 저장하지 않는다
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL
);
CREATE TABLE usage_daily (                -- 하루 카운터
  subject TEXT NOT NULL,                  -- 'account:{id}' | 'guest:{guest_id}'
  day TEXT NOT NULL,                      -- YYYY-MM-DD (Asia/Seoul)
  kind TEXT NOT NULL,                     -- building_api | search_api | llm_call | llm_tokens
  amount INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (subject, day, kind)
);
CREATE TABLE api_cache (                  -- 대장·공고 검색 결과(지오코딩은 넣지 않는다)
  namespace TEXT NOT NULL,                -- 'bldg_title' | 'hunt'
  cache_key TEXT NOT NULL,                -- 'bldg_title': '{sigungu}:{bjdong}', 'hunt': '{sigungu}:{year}'
  payload TEXT NOT NULL,                  -- JSON
  fetched_at TEXT NOT NULL,
  PRIMARY KEY (namespace, cache_key)
);
CREATE TABLE saved_notices (
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  sigungu_cd TEXT NOT NULL,               -- 대표 시군구(목록 묶음용). 적용 지역 전체는 notice_json 안
  title TEXT NOT NULL,
  notice_json TEXT NOT NULL,              -- NoticeConditions.model_dump_json()
  file_name TEXT, file_path TEXT, file_sha256 TEXT,  -- 올린 공고 파일(APP_DATA_DIR/files/{account}/{sha}{ext})
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE saved_building_lists (
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  sigungu_cd TEXT NOT NULL,
  label TEXT NOT NULL,
  basis TEXT NOT NULL,                    -- 'notice' | 'ordinance'
  notice_id TEXT,
  bjdong_cds_json TEXT NOT NULL,
  pks_json TEXT NOT NULL,                 -- 고른 건물 대장PK
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE templates (                  -- 안내문 틀·상급자 보고서 틀
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,                     -- 'letter' | 'report'
  name TEXT NOT NULL,
  body TEXT NOT NULL,                     -- 자리표시자 본문(보고서는 구조 JSON + 방향 서술)
  meta_json TEXT NOT NULL DEFAULT '{}',   -- 원본 파일명, 형식 등
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE (account_id, kind, name)
);
CREATE INDEX idx_saved_notices_account ON saved_notices(account_id, sigungu_cd);
CREATE INDEX idx_lists_account ON saved_building_lists(account_id, sigungu_cd);
```

## 환경변수 (새로 생기는 것)

| 이름 | 기본값 | 쓰임 |
|---|---|---|
| `APP_DATA_DIR` | `data` | 데이터 루트 |
| `APP_DB_PATH` | `$APP_DATA_DIR/app.db` | SQLite 파일 |
| `APP_CACHE_DIR` | `$APP_DATA_DIR/cache` | 파일 캐시(경계 GeoJSON 등) |
| `APP_SECRET` | (없으면 실행 중에만 쓰는 임시값 + 화면 경고) | 게스트 쿠키 서명, IP 해시 |
| `GUEST_DAILY_LIMIT` | `0` | 게스트 하루 호출 한도(0 = 무제한) |
| `ACCOUNT_DAILY_API_LIMIT` | `0` | 계정 하루 외부 API 호출 한도 |
| `ACCOUNT_DAILY_LLM_TOKENS` | `0` | 계정 하루 LLM 토큰 한도 |
| `NAVER_MAP_KEY_ID` / `NAVER_MAP_KEY_SECRET` | 없음 | 네이버 지도·지오코딩(Phase 3) |
| `APP_ID` / `APP_PASSWORD` | (기존) | 첫 실행 때 관리자 계정 하나를 만든다. 동의는 첫 로그인 때 받는다 |

## 데이터 옮기기 계획

1. **새 DB 만들기:** `data/app.db`는 앱이 켜질 때 `store.db.migrate()`가 만든다. 마이그레이션은 번호 순서로 적용하고 `schema_version`에 기록한다.
2. **기존 관리자 계정:** 기존 `APP_ID`/`APP_PASSWORD` 로그인은 첫 실행 때 계정 하나로 옮긴다(`accounts.bootstrap_from_env`). 동의 기록이 없으니 첫 로그인 때 동의 화면이 먼저 나온다.
3. **단건 조회 캐시:** `data/building_cache.db`는 단건 조회용이다. 단건 조회는 Phase 3에서 기능째 지우므로 옮기지 않는다. 지운 뒤 파일 삭제를 확인받는다.
4. **검수 공고 JSON:** `data/notices/*.json`은 모두가 함께 쓰는 읽기 전용 공고 모음으로 그대로 둔다. 계정별 저장 공고는 `saved_notices`에 따로 쌓는다.
5. **PostgreSQL로 옮길 때:** `core/store/`만 바꾼다. 연결은 `psycopg`로, SQL 자리표시자와 IDENTITY만 고친다. 데이터는 표마다 `SELECT` → `COPY`로 옮긴다.

## 화면·모듈 구조 (Phase별 바뀌는 파일)

### Phase 1 — 저장소·캐시·인증·사용량·세션 연속성 (세부 계획 있음)
- 새로 만듦:
  - `core/store/__init__.py`, `core/store/db.py`, `core/store/migrations/001_init.sql`
  - `core/store/accounts.py`, `core/store/terms.py`, `core/store/usage.py`, `core/store/cache.py`, `core/store/saved.py`
  - `app/account.py`(로그인·회원가입·게스트, `app/officer.py`를 대신함), `app/guest.py`, `app/llm_notice.py`
  - `Dockerfile`, `.dockerignore`, `requirements-dev.txt`, `tests/e2e/`
- 고침:
  - `app/main.py`(로그인 관문 → 계정·게스트, 사용 주체 설정)
  - `app/home.py`, `app/tab_region.py`, `app/cache_view.py`(관할 `lawd_cd` 대신 고른 지역)
  - `core/pipeline.py`, `core/building_api.py`(대장 캐시·카운터)
  - `core/notice_hunter.py`(공고 검색 캐시·카운터)
  - `core/llm/usage_log.py`(LLM 카운터)
  - `app/tab_hunt.py`, `app/tab_upload.py`, `app/tab_letters.py`(LLM 고지, 한도 안내)
  - `app/state.py`(단계 이동 때 상태 유지), `tests/conftest.py`, `README.md`, `.env.example`
- 지움: `app/officer.py`(관할 선택 포함), `tests/test_officer.py`(새 테스트로 바뀜)

### Phase 2 — 공고 검색·업로드·조건 추출(1단계)
- `app/home.py`: 로그인하면 저장된 내역을 먼저 보여 준다. '새로 검색' 또는 '불러오기'.
- `app/saved_view.py`(새로 만듦, `app/cache_view.py`를 대신함): 시·도 › 시·군·구로 묶은 목록. 항목마다 불러오기, 다시 검색, 공고 파일 보기·삭제, 조건 편집.
- `app/wheel_picker.py`, `app/region_picker.py`:
  - `"고르세요"` 더미 항목을 없앤다.
  - 튕김 버그를 고친다.
  - '읍·면·동 전체'를 켜면 개별 선택 창을 숨기고, 끄면 다시 보인다.
- `core/regions.py`: 행정구역 마스터를 정규화한다(`전남광주통합특별시` 같은 이상 명칭 점검). `@st.cache_data`로 미리 읽는다.
- `core/notice_hunter.py`:
  - 쓰는 출처(네이버 검색 API, 보조금통합포털, 보조금24)를 화면에 적는다.
  - 연결 진단을 로그로 남긴다(해외 IP 차단 판별: 연결 거부, 시간 초과, HTTP 403/5xx, 응답 본문 표지).
  - 동명 구(`동구`, `중구`, `서구`, `남구`, `북구`, `강서구` 등)는 시·도명과 교차 검증한다.
  - 시·군·구 공고가 없으면 시·도 단위로 넓혀 검색한다.
  - 직전년도 공고에는 '전년도 참고용' 배지를 붙인다.
- `core/evaluator.py`, `core/letters.py`, `app/*`: 조례 기준 판정일 때 상태 이름을 `"소규모 노후 건축물"`로 바꾼다(`STATUS_LABEL`을 판정 근거에 따라 고르는 함수 하나로).
- `app/tab_hunt.py`, `app/home.py`(검수 편집기):
  - 모든 원문 링크를 새 탭으로 연다.
  - 추출 실패와 연결 실패 때 '원문 사이트 방문 / 공고 파일 내려받아 올리기' 안내를 보여 준다.
  - 원문 근거에서 뽑힌 조건 칸은 하이라이트 색으로 구분한다.

### Phase 3 — 후보 목록과 지도 통합, 네이버 지도(2단계)
- `app/tab_region.py`:
  - 단건 조회와 하단 안내를 지운다(`core/building_cache.py`, `app/cache_view.py`, 관련 테스트도 정리).
  - 동 자동 선택을 없앤다.
- `app/main.py`, `app/tab_region.py`, `app/map_view.py`: '지역 일괄 대조'와 '지도'를 한 화면으로 합친다. 좌표는 `[지도 좌표 불러오기]` 버튼을 눌렀을 때만 불러온다.
- `app/naver_map.py`(새로 만듦):
  - components v2로 NAVER Maps JS v3를 띄운다(`ncpKeyId`).
  - 핀을 누르면 `setStateValue`로 '선택한 건물' 패널과 동기화한다.
  - 법정동 경계를 `map.data.addGeoJson`으로 그리고, 미조회 동을 누르면 조회한다.
  - 구역 경계 상자로 자동 줌한다.
  - SVG 상태 핀을 쓴다.
- `core/geocode.py`:
  - 네이버 지오코딩(`filter=BCODE@`)을 먼저 쓰고, 안 되면 브이월드 → OSM 순으로 폴백한다.
  - 결과는 세션이나 TTL 캐시에만 둔다.
- `app/map_view.py`(folium 폴백):
  - 줌을 `zoomSnap: 0.25`, `zoomDelta: 0.5`로 바꾼다.
  - 범례와 축척이 겹치는 문제를 고친다.
  - '조건별 비교' 표의 왼쪽 글자 잘림을 고친다.
- `data/boundaries/{시군구코드}.geojson`: 결정 E(승인)에 따라 경량 파일로 관리한다.
  - **만드는 법:** `scripts/build_boundaries.py`가 기존 `core/boundaries.py`(브이월드)로 시·군·구별 법정동 경계를 받는다. 그다음 더글라스-포이커로 단순화(허용 오차 약 10m)하고, 좌표를 소수 5자리(약 1m)로 줄인다. 속성은 `emd_cd`, `name` 두 개만 남긴다.
  - **크기 한도:** 파일당 300KB 이하, 전체 15MB 이하. 넘으면 허용 오차를 키운다. 스크립트가 크기를 보고하고, 테스트(`test_boundary_files_within_budget`)로 한도를 지킨다.
  - **처음 넣는 범위:** 전국을 한꺼번에 넣지 않는다. 쓰는 지역(조례·공고가 있는 시·군·구)부터 넣는다. 파일이 없는 지역은 지금처럼 실행 중에 받아 `APP_CACHE_DIR`에 캐시한다(정적 파일 → 캐시 → 실행 중 받기 순서).
  - **도구:** 새 의존성(shapely 등) 없이 단순화 함수 하나로 처리한다(테스트 포함).

### Phase 4 — 안내문 개편, 상급자 보고서(3단계)
- `app/tab_letters.py`:
  - 필터 창은 항목을 고르면 닫히게 한다(`st.popover` 안의 선택 위젯이 바뀌면 닫는 경량 JS, 또는 `st.pills`).
  - '해당 건물 빼기'를 `st.toggle`로 바꾼다.
- `core/letters.py`:
  - 틀 만들기(LLM, 고지 표시)와 실제 안내문 만들기(순수 함수, LLM 없음)를 함수 단위로 나눈다.
  - 자리표시자를 `{{주소}}` 형식으로 바꾸고, 기존 `{지번주소}` 틀도 읽게 한다.
  - 틀을 계정별로 저장·불러오기·고치기·지우기 할 수 있게 한다(`templates`, kind=`letter`).
- `app/report_view.py`(새로 만듦): 단계와 따로 여는 상급자 보고서 보기.
  - 틀 올리기(DOCX/PDF/HWP/HWPX), LLM 구조 분석, 방향 서술로 작성(고지 표시).
  - `.docx`로만 출력한다.
- `core/doc_parse.py`(새로 만듦):
  - HWPX: `Contents/section*.xml`을 직접 파싱해 표 구조를 지킨다.
  - HWP: `soffice --headless --convert-to docx`로 바꾼 뒤 python-docx로 읽는다.
  - DOCX: python-docx. PDF: pymupdf.
- `core/report.py`: 틀 구조에 맞춰 채운다.
- `Dockerfile`: `libreoffice`, `fonts-nanum`(Phase 1에서 이미 넣음).

### Phase 5 — E2E와 로컬 완료 점검
`tests/e2e/test_full_flow.py`가 Playwright로 지시서의 전 구간을 실제 브라우저에서 확인한다. 외부 API는 캐시를 미리 채워 두거나 mock LLM으로 비용 없이 돌린다. 네이버 지도·지오코딩은 키가 있을 때만 실제로 부르고, 없으면 폴백 경로를 확인한다.

## 검증 방식(모든 Phase 공통)

- 반복 중에는 고친 테스트 파일만 돌린다. Phase가 끝나면 전체를 돌린다:
  ```bash
  .venv/bin/python -m pytest -q --deselect tests/test_stage7.py::test_hunt_without_keys_falls_back
  ```
- E2E: `.venv/bin/python -m pytest -m e2e tests/e2e -q`(Chromium headless, 임시 `APP_DATA_DIR`).
- UI 점검: `impeccable detect app/`. 화면 확인은 짧게 하고, 최종 확인은 사용자가 한다.

## 진행 상황 (2026-12-02, 로컬만·푸시 없음)

| Phase | 상태 | 세부 계획 |
|---|---|---|
| 1 저장소·인증·사용량 | 완료 | `2026-12-01-phase1-storage-auth.md` |
| 2 공고 검색·저장 내역 | 완료 | `2026-12-01-phase2-search-saved.md` |
| 3 후보 목록·지도 | 완료(경계 파일 241곳 14.5MiB) | `2026-12-01-phase3-candidates-map.md` |
| 4 안내문·상급자 보고서 | 완료 | `2026-12-02-phase4-letters-report.md` |
| 5 전 구간 E2E·로컬 점검 | 완료 | `2026-12-02-phase5-e2e-journey.md` |

남은 일(다음 단계):
- 국내 서버 이전과 배포: Docker 이미지 빌드(이 맥에는 Docker 없음), 배포 도메인을 NCP 웹 서비스 URL에 등록, 원격 푸시.
- 실제 HWP 보고서 틀 견본으로 확인(`tests/fixtures/report_template.hwp`), 실제 LLM으로 보고서 틀 채우기 확인(`-m live`).
