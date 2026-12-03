# 개편 구조(랜딩 → 용도 선택 허브) 와이어프레임 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (Native). Phase마다 세부 작업 계획(테스트·시그니처)을 이 문서 아래에 덧붙이고 승인 후 진행한다.

**Goal:** 랜딩 → 허브(일반인용 / 실무용 / 저장된 작업) 구조로 바꾸고, 일반인용 흐름(내 건물 확인·내 지역 지원 사업)을 기능 수준으로 완성한다.

**Architecture:** 로직은 `core/`(순수 Python), 화면은 `app/`(얇은 바인딩). 새 화면은 Streamlit 기본 위젯만 쓴다. 판정 엔진·대장 캐시·공고 검색은 실무용과 일반인용이 같은 `core/` 함수를 부른다.

**Tech Stack:** Streamlit 1.67, SQLite(기본)/PostgreSQL(`DATABASE_URL`), 기존 `core/` 모듈.

**기준 브랜치:** `final-merged` (8a4f0b7). 이전 계획: `2026-12-01-app-upgrade-overview.md` 외 Phase 1~5(완료).

## Global Constraints

- 새 화면은 기본 위젯만: `st.button`, `st.selectbox`, `st.multiselect`, `st.toggle`, `st.tabs`, `st.expander`, `st.dataframe`, `st.warning`. 인라인 CSS·애니메이션·시각 점검은 하지 않는다.
- 기존 커스텀 UI(`wheel_picker.py`, `close_on_pick.py`, `motion.py`)는 **그대로 둔다**(사용자 결정 2026-12-03). 새 화면에는 쓰지 않는다.
- 지오코딩 결과(네이버·브이월드)는 DB에 저장하지 않는다. 세션 메모리에만 둔다.
- LLM을 부르는 모든 지점은 `app/llm_notice.py`의 공통 경고(외부 전송 고지)와 함께 둔다.
- 공고에서 조례 기준으로 판정한 결과는 "1차 후보"라고 쓰지 않고 "소규모 노후 건축물"로 쓴다(`core/evaluator.ORDINANCE_CANDIDATE`, 이미 적용됨).
- 키는 `.env`에만, 값을 출력하지 않는다. `DATABASE_URL`은 화면·로그·오류에 보이지 않는다.
- 국내 서버 이전 전까지 원격 푸시 금지.
- 테스트: 기존 512개 유지 + 새 로직 단위 테스트. E2E는 기능 흐름(로그인·분기·상태 유지·파일 생성)만.

---

## 1. 모듈 정리

### 이미 있어 그대로 쓰는 것 (작업 없음)

| 지시서 항목 | 있는 곳 |
|---|---|
| ID+비밀번호(scrypt)·동의 이력·관할 선택 없음 | `core/store/accounts.py`, `core/store/terms.py`, `app/account.py` |
| 게스트 서명 쿠키·IP 해시·`GUEST_DAILY_LIMIT=0` | `app/guest.py`, `core/store/usage.py` |
| 대장 캐시(영구+수동 갱신) | `core/store/cache.py` `fetch_dong_cached` (`api_cache` 'bldg_title') |
| 동명 지자체 교차 검증·광역 확장·전년도 참고용·출처 표시 | `core/notice_hunter.py` |
| 네이버 지도 `ncpKeyId`·`BCODE@` 필터·`authFailure` → 브이월드/OSM 폴백·정적 경계 | `app/naver_map.py`, `app/map_view.py`, `core/geocode.py`, `core/boundaries.py` |
| 읍·면·동 자동 전체 선택 없음, 수동 '지도 좌표 불러오기', 실무 단건 조회 없음 | `app/tab_region.py`, `app/region_picker.py` |
| HWPX XML 직접, HWP → LibreOffice 변환(Dockerfile에 libreoffice·나눔 폰트) | `core/doc_parse.py`, `Dockerfile` |
| '해당 건물 빼기' `st.toggle`, 안내문 틀 LLM+계정 저장, 안내문 생성은 순수 함수 | `app/tab_letters.py`, `core/letters.py` |
| 상급자 보고서(틀 업로드·LLM·Word 단일 출력), 단계 밖 별도 버튼 | `app/report_view.py`, `core/report.py` |

### 재사용하되 고치는 것

| 모듈 | 바꿀 점 |
|---|---|
| `core/building_api.py` | `fetch_lot(sigungu_cd, bjdong_cd, plat_gb, bun, ji)` 추가: 대장 API의 `platGbCd`·`bun`·`ji` 파라미터로 한 필지만 조회. `fetch_page`에 추가 파라미터만 넘기게 한다. |
| `core/store/cache.py` | `get(..., max_age_days=None)`로 만료 판단. `lot_cached()`: 그 동의 'bldg_title' 캐시가 있으면 거기서 필지를 고르고, 없으면 `fetch_lot` 결과를 'bldg_lot'에 저장. |
| `core/notice_hunter.py` | 'hunt' 캐시에 TTL 7일. 글별 LLM 추출 결과(지금은 세션 dict)를 `api_cache` 'notice_extract'(키 `시군구:연도:URL`)에 저장해 일반인·실무·다른 계정이 공유. |
| `core/geocode.py` | `naver_jibun(road_address) -> str | None`: 네이버 지오코딩 응답의 `jibunAddress`만 돌려준다(저장 안 함). |
| `core/store/saved.py` | 내부 저장소를 `saved_works` 한 표로 바꾸고, 지금 함수 이름·시그니처(`save_notice`, `list_notices`, `save_building_list`, `save_template` …)는 그대로 둔다. `save_general`, `list_works` 추가. |
| `app/region_picker.py` | `render(box, prefix, level="dong" | "sigungu")`. 일반인용은 `level="sigungu"`(읍·면·동 칸 없음). |
| `app/home.py` | 지금의 처음 화면(지역 선택 | 공고문 올리기)을 '실무용' 시작 화면으로 쓴다. 저장 내역 바로가기는 허브로 옮긴다. |
| `app/llm_notice.py` | 이미 공통 함수(`note`, `button`) 하나로 통일돼 있고 LLM 호출 6곳 모두 붙어 있음(Phase 1 점검). 새 화면도 이것을 쓴다. |
| `app/state.py` | 세션 키 계약(아래 2절)을 상수로 둔다. |

### 새로 만드는 것

| 모듈 | 책임 |
|---|---|
| `core/address.py` | `parse_jibun(text) -> Lot | None`(시·도 시·군·구 읍·면·동 [산] 번-지 → 법정동코드·번·지), `resolve(text)`(지번이 아니면 `naver_jibun`을 거쳐 `parse_jibun`). |
| `core/general.py` | `check_building(lot, notice|None, ordinance, eval_date) -> GeneralResult`: 대장 1건 조회 → `evaluator.evaluate`(같은 판정 엔진) → 일반인용 라벨(해당 가능 / 확인 필요 / 해당 없음)과 근거. |
| (보류) `core/offices.py` + `data/local_offices.csv` | 정적 지자체 대표 주소·연락처. **사용자 결정(12-03): 연락처·출처는 우선 비워 둔다.** 화면에는 공고 원문 연락처·신청방법·원문 링크만. |
| `app/landing.py` | 기능·필요성 안내 글 + 로그인 / 회원가입 / 게스트 시작(지금 `account.render_gate` 사용). |
| `app/hub.py` | 일반인용 / 실무용 / 저장된 작업 불러오기, 위쪽 상시 전환(`st.segmented_control` 대신 기본 `st.radio` 가로). 저장된 작업은 회원만, 게스트는 비활성+로그인 안내. |
| `app/shared/conditions_panel.py` | `render(draft, allow_direct_edit: bool)`: 원문 근거·새 탭 링크·조건 편집. `home.review_editor`, `saved_view`의 편집, 일반인용 '고급 옵션: 조건 수정'이 같이 쓴다. |
| `app/general/` (`my_building.py`, `support.py`, `result.py`) | 일반인 경로 1, 경로 2, 예비 확인 결과 화면. 기본 위젯만. |

### 없애는 중복

- `home.review_editor`와 `saved_view`의 조건 편집 호출 → `shared/conditions_panel.render` 하나로.
- `tab_hunt._cache()`(세션 안 LLM 추출 결과) → DB 공용 캐시로(같은 공고를 계정마다 다시 추출하지 않게).
- `saved_view.py`(공고·목록 저장 목록) → `hub.py`의 '저장된 작업'으로 합친다.
- `saved_notices`·`saved_building_lists`·`templates` 세 표 → `saved_works` 한 표(기존 행 이관 후 옛 표 삭제).

---

## 2. 스키마와 세션 상태

### 마이그레이션 `003_saved_works.sql` (SQLite·PostgreSQL 공통 SQL, `db.pg_ddl`이 바꿈)

```sql
CREATE TABLE IF NOT EXISTS saved_works (
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  mode TEXT NOT NULL,          -- 'general' | 'work'  (불러올 때 어느 화면으로 갈지)
  kind TEXT NOT NULL,          -- 'notice' | 'list' | 'letter_template' | 'report_template' | 'general_check'
  sigungu_cd TEXT,             -- 지역 묶음. 틀(template)은 NULL
  title TEXT NOT NULL,
  payload_json TEXT NOT NULL,  -- kind별 JSON(아래)
  file_path TEXT,              -- 올린 공고 원본: saved_files.path
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_works_account ON saved_works (account_id, mode, sigungu_cd);
CREATE UNIQUE INDEX IF NOT EXISTS uq_works_template ON saved_works (account_id, kind, title)
  WHERE kind IN ('letter_template', 'report_template');
-- 이관: saved_notices → kind='notice', saved_building_lists → 'list', templates → '{kind}_template' (mode='work')
-- 이관 뒤 옛 세 표 DROP
```

| kind | payload_json | 불러오면 |
|---|---|---|
| `notice` | `NoticeConditions` JSON + 파일 이름·sha256 | 실무용 ② 목록·지도(그 공고 적용) |
| `list` | basis, notice_id, 읍·면·동 코드들, 대장PK들 | 실무용 ② 목록·지도 |
| `letter_template` / `report_template` | 틀 본문 + meta | 실무용 ③ 안내문 / 상급자 보고서 |
| `general_check` | 주소(지번), 공고 출처 URL·조건 스냅숏, 판정 결과·근거 | 일반인용 예비 확인 결과 |

**공고 공용 캐시:** 기존 `api_cache` 표를 그대로 쓴다(새 표 없음).

| namespace | cache_key | 만료 |
|---|---|---|
| `hunt` | `{시군구코드}:{연도}` | 7일(수동 '다시 검색' 가능) |
| `notice_extract` | `{시군구코드}:{연도}:{글 URL}` | 7일 |
| `bldg_title` | `{시군구}:{법정동}` | 없음(수동 '대장 다시 조회') |
| `bldg_lot` | `{시군구}:{법정동}:{대지구분}:{번}:{지}` | 없음(수동 갱신) |

지오코딩은 표에 넣지 않는다(`st.session_state["shared.geo"]`, 세션 동안만).

**정적 연락처:** DB 표가 아니라 `data/local_offices.csv`를 `@st.cache_data`로 읽는다(배포 때 함께 가는 정적 자료, 쓰기 없음).

### `st.session_state` 네임스페이스

위젯 키는 평평한 문자열이어야 해서 점 접두어로 나눈다. 화면을 갈아엎어도 바뀌지 않는 것은 아래 "데이터 키"이고, 위젯 키는 화면 코드 안에서만 쓴다.

| 접두어 | 데이터 키 | 내용 |
|---|---|---|
| `shared.` | `shared.mode` | `'general'` \| `'work'` \| `None`(허브) |
| | `shared.region` | `{sido, sigungu_cd}`: 두 흐름이 서로 넘겨받는 지역 |
| | `shared.address` | 마지막으로 확인한 지번 주소(`Lot`), 경로 1 → 경로 2 자동 채움 |
| | `shared.geo` | 지오코딩 결과(세션만) |
| `general.` | `general.step` | `'my_building'` \| `'search'` \| `'pick'` \| `'address'` \| `'result'` |
| | `general.hunt` / `general.picked` / `general.notice` | 검색 결과, 고른 글, 추출·편집한 조건 |
| | `general.check` | `GeneralResult`(예비 확인 결과) |
| `work.` | (기존 키) | 기존 실무 키(`stage`, `screen`, `map_*`, `letter_*`, `rp_*` …)는 이름을 바꾸지 않고 `state.WORK_KEYS` 목록에 계약으로 적어 둔다. 기존 화면은 손대지 않기로 했으므로 이름 바꾸기로 생기는 회귀를 피한다. |

`일반인용 ↔ 실무용` 전환은 `shared.mode`만 바꾸고, 다른 네임스페이스 값은 지우지 않는다(돌아오면 이어서).

---

## 3. Phase 순서 (기능 완성 최단 경로)

각 Phase 끝에 해당 테스트 + 전체 `pytest` 통과 후 로컬 커밋. Phase마다 세부 작업은 시작할 때 이 문서에 덧붙인다.

1. **저장·캐시 바탕 (완료 12-03)**: `003_saved_works.py`(데이터 이관 마이그레이션, `db.migrate`가 `.py`도 실행) + `saved.py` 내부 교체(시그니처 유지, `list_works`·`delete_work` 추가), `cache.get(max_age_days)`, 'hunt' 7일, `notice_hunter.ExtractCache`('notice_extract' 공용, 샘플 모드 결과는 넣지 않음). *테스트: 이관, 종류별 삭제 보호, TTL 만료, 세션 간 추출 공유 — SQLite 515 통과, PostgreSQL 514 통과.*
2. **랜딩·허브·전환·저장된 작업 (완료 12-03)**: `state.py` 세션 키 계약(Phase 1에서 옮김), `landing.py`, `hub.py`, `main.py` 라우팅(로그인 전 랜딩 → 허브 → 일반인용/실무용), 위쪽 상시 전환, 저장된 작업 목록(불러오기·갱신·삭제)과 kind별 라우팅, 게스트 비활성. 실무용은 지금 처음 화면(경로 1 업로드 / 경로 2 조례 검색)을 그대로 연결. *테스트(AppTest): 게스트는 불러오기 비활성, 모드 전환 후 값 유지, kind별 이동.* 구현 메모: 위쪽 전환은 `st.radio`(처음 | 일반인용 | 실무용 | 저장된 작업, 게스트는 마지막 없음), 일반인용은 경로 고르기 화면까지(`app/general/view.py`). 틀 불러오기는 실무 ③ 안내문/보고서 화면으로(지역 미선택이면 그 화면이 처음 화면으로 안내). 기존 화면 테스트·E2E는 허브를 거치도록 고침.
3. **일반인 경로 1 '내 건물 확인하기' (완료 12-03)**: `core/address.py`, `building_api.fetch_lot`, `cache.lot_cached`, `geocode.naver_jibun`, `core/general.check_building`(조례 기준), 결과 화면 + '[이 지역 지원 사업 바로 보기]'(지역·주소 넘김). *테스트: 지번 파싱(산·부번·동명 중복), 도로명 → 지번(네이버 응답 가짜), 같은 동 캐시 재사용, 판정 라벨.* 구현 메모: `building_api.fetch_lot`은 `fetch_dong(extra=lot_params(...))`(페이지 나눔 그대로), 캐시 순서 'bldg_lot' → 'bldg_title'에서 고르기 → API. 실제 API 확인(12-03): 경복궁 1-1 필지 조회 140동 정상, 정부서울청사(세종대로 209 → 네이버 지번 '세종로 77-6')는 대장 없음 → '찾지 못함' 안내. 한 필지 건물이 많으면 30동까지만 펼쳐 보임. '조례 기준만 해당'은 조례에 규모 수치가 있을 때만(엔진 그대로).
4. **일반인 경로 2 '내 지역 지원 사업 보기' (완료 12-03)**: 시·도/시·군·구 선택 → 공고 검색(`notice_hunter` 그대로) → 글 선택·조건 추출(공용 캐시, 원문 근거·새 탭 링크, '고급 옵션: 조건 수정' 접힘) → 주소 입력(자동 채움) → 예비 확인 결과(최종 선정은 지자체 심사 고지, 공고 원문 연락처·신청방법·원문 링크, 정적 연락처) → 저장(`general_check`). 결과 없음: 다시 검색 / 다른 지역 / 정적 연락처 / '[조례 기준 확인하기]'. *테스트: 결과 있음·없음 두 갈래, 공고 기준 판정, 저장 후 불러오기 복원.* 구현 메모: `app/general/support.py`(실무 draft·region은 건드리지 않음, 검색 결과 행은 `tab_hunt.cand_row` 재사용), `app/general/result.py`(경로 1·2·불러오기 공용 결과·저장), `app/shared/conditions_panel.py`(보기 + 접힌 경과연수·층수·연면적 수정; 실무 검수 편집기는 기존 화면 유지 결정에 따라 아직 이것을 쓰지 않음). 주소가 공고 지역 밖이거나 신청형이 아닌 공고면 조례 기준으로 보고 알린다. 정적 연락처는 비워 두고 '준비 중' 문구만.
5. **E2E 정리 (완료 12-03)**(연락처 자료는 보류): E2E 최소 흐름(가입 → 허브 → 일반인 경로 1→2 → 저장 → 불러오기, 실무 경로 2 → 목록 → 안내문 파일 생성). 기존 E2E 중 모양·위치를 보는 단언(핀 크기·체크 좌표 등)은 기능 단언으로 바꾸거나 뺀다.

---

## 결정 기록 (2026-12-03)

- 주소 입력: 지번 + 도로명(네이버 지오코딩으로 지번 얻기, 저장 안 함).
- 기존 커스텀 UI(휠 피커·자동 닫힘·전환 애니메이션)는 그대로 둔다. 새 화면만 기본 위젯.
- `saved_works`: 올린 공고(파일·추출 내용), 건물 목록, 안내문·보고서 틀, 일반인 확인 결과를 한 표에 계정별로 저장하고 '저장된 작업'에서 모아 보인다.
- 정적 연락처: 우선 비워 둔다. 확인한 후보(code.go.kr 기관코드 전체자료는 시·군·구 행의 주소·전화가 대부분 비어 있음, 행정안전부 「지방자치단체 주소록」은 2016년 말 HWP, 시·도별 자료는 경남·경기·충북만)는 나중에 다시 본다.

## Phase 5 결과 (2026-12-03)

- 새 E2E `tests/e2e/test_flows.py`(일반인 흐름·저장·불러오기·용도 전환 왕복, 게스트 저장 없음), 실무 안내문 CSV 파일 생성 E2E(`test_phase4`).
- 모양 단언 정리: Leaflet 범례·축척 겹침과 줌 0.25 단계, 휠 튕김 시험(삭제), 목록·지도 화면의 라디오 개수·좌표 클릭·글자 잘림, 안내문 펼침 목록 닫힘, 네이버 거품 개수.
- E2E가 찾은 버그 2건 수정: 주소 '확인' 버튼이 입력 확정 전 비활성이라 첫 클릭이 무시됨, 실무용에 다녀오면 일반인용 지역·주소 위젯 값이 지워짐(`state.KEEP_WIDGETS`).
- 결과: 단위 535 통과(PostgreSQL 534), E2E 25 통과·1 건너뜀(HWP 견본 없음).

## Mermaid 구조 반영 (2026-12-03)

사용자 Mermaid 흐름도와 대조. 맞던 것: C1·C2, S1·S2(일반인 기록 → 결과, 공고·목록 → W3), G0·G1-1·G1-2, G2-1·G2-3·G2-4·G2-5·G2-X, W1-1·W1-2, W3·W4·W5.

| 어긋난 곳 | 결정 | 반영 |
|---|---|---|
| G1-2 → G2-2 | 다이어그램대로 | '이 지역 지원 사업 바로 보기'가 `general.autosearch`로 시군구를 넘기고, 경로 2는 열자마자 그 지역을 검색해 결과를 보인다(같은 지역 결과가 세션에 있으면 다시 찾지 않음) |
| W2에 웹 공고 검색·추출·검수 | 조례 기준만 | 처음 화면 지역 칸은 지역 → 조례 카드 → '③ 후보 건물 찾기'만. 작업 화면 '공고' 휠은 '공고 없이 조례 기준'으로 연다. 저장된 작업의 공고 '다시 검색'·처음 화면 '저장된 공고로 건물 조회' 바로가기 삭제 |
| W1-3 없음 | 추가 | 업로드 칸에 '대상 시·군·구 확인 · 읍·면·동 선택'(같은 지역 선택 위젯). 검수 저장이 고른 읍·면·동을 지우지 않게(공고 지역 안이면 유지) |
| W0 이름 | 다이어그램대로 | '소규모 노후건축물 검색' / '사업 공고문 업로드' |
| 틀 → W4·W5 | 지금처럼 | 변경 없음 |
| 정적 연락처 | 비워 둠 | 변경 없음 |
| 원문 하이라이트 | 기본 위젯 원칙 | 원문 근거 칸 표시·근거 인용 유지(별도 스타일 없음) |

`app/tab_hunt.py`는 경로 2가 쓰는 `cand_row`·`diagnostics`(검색 출처 연결 상태, 해외 차단 안내)만 남겼다. 실무용 웹 검색 테스트는 경로 2로 옮기거나(목록·배지, 검수된 공고, 연결 상태, LLM 고지, 새 탭 링크, 게스트 검색 횟수) 지웠다(실패 글 '공고 파일 올리기로 가기', 저장 공고로 검색 건너뛰기, 업로드 초안 보호).
