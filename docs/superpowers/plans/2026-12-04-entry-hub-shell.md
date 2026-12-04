# 진입·허브 셸(C1·C2·S1·G0·W0) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 랜딩(C1)·용도 허브(C2)·저장 작업 시트(S1)·일반인/실무 시작 모달(G0/W0)을 고정 key 하나의 양방향 커스텀 컴포넌트로 바꾸고, 본 작업 화면 위에는 같은 컴포넌트가 헤더로 남게 한다.

**Architecture:** `st.components.v2.component`(이미 `wheel_picker`·`naver_map`이 쓰는 방식, 빌드 없음)에 `app/components/entry_hub_shell/`의 `shell.html·shell.css·shell.js`를 문자열로 읽어 넘긴다. 화면 단계(`C1`/`C2`/`header`)는 Python이 `data.stage`로 정하고, 모달·시트 열고 닫기는 JS 안에서만(재실행 없음). JS → Python은 `setTriggerValue("event", {...})` 한 통로(1회성, 세션에 남지 않음), Python은 `app/entry_shell.py`의 `handle(event)`에서 기존 `core/` 함수를 불러 상태를 바꾸고 결과를 다음 `data`로 돌려준다.

**Tech Stack:** Streamlit 1.67 `components.v2`, 순수 HTML/CSS/Vanilla JS(FLIP, `cubic-bezier(0.22,1,0.36,1)`, `backdrop-filter`), pytest, Playwright.

**Spec:** 사용자 지시서 「UI/UX 개편 지시서: 진입·허브 구간 (C1, C2, S1, G0, W0)」(2026-12-04, 대화) + `docs/superpowers/plans/2026-12-03-restructure-wireframe.md`(Mermaid 구조).

## Global Constraints

- 원격 푸시 금지(국내 서버 이전 전까지). 로컬 커밋만.
- `core/` 함수는 그대로 쓴다: `accounts.authenticate/create_account/missing_consents/record_consents`, `guest.subject`(쿠키·IP 해시), `saved.list_works/delete_work`.
- 비밀번호: 제출 직후 JS 입력칸·변수 비움, `localStorage`·`sessionStorage`·쿠키·`setStateValue` 금지(1회성 trigger로만), Python 로그에 남기지 않음.
- 컴포넌트에 넣는 사용자 값(로그인 ID, 저장 제목, 지역명)은 JS에서 `textContent`로만 넣는다(`innerHTML` 금지) — 저장 제목은 사용자 입력이다.
- `APP_SECRET` 경고는 화면에서 빼고 서버 로그 `logging.warning` 1회(프로세스당).
- 애니메이션: 모달 열기 280~340ms, C1 → C2 닫힘 약 250ms, `prefers-reduced-motion`이면 즉시 전환.
- 카드 문구: G0 「내 건물 확인하기」「내 지역 지원 사업 찾기」, W0 「소규모 노후 건축물 검색」「사업 공고 직접 업로드」(지시서 문구 그대로).

## Review Focus

1. 같은 화면에서 로그인 버튼 연타·Enter 연타 → 이벤트 1번만 처리(JS 로딩 중 잠금 + Python `seq` 중복 무시).
2. 약관 동의 기록이 없는 기존 계정(APP_ID 관리자)이 로그인 → 로그인 모달 안에서 약관 동의 단계(지금 `account_pending`과 같은 결과).
3. 다른 계정의 저장 id로 삭제 이벤트를 위조 → `saved.delete_work(account_id, id)`가 계정 조건으로 막는다(아무 일 없음).
4. 휴대폰 폭(375px) → C1 버튼 2열이 1열로, 모달·시트가 화면 안에 들어오고 키보드가 올라와도 제출 버튼이 보인다.
5. 본 작업 화면에서 헤더 제목 → C2 → 같은 용도로 다시 들어가면 고른 지역·결과가 남아 있다(`state.KEEP_WIDGETS` 경로 유지).

---

## 변경 파일

| 파일 | 내용 |
|---|---|
| 새 `app/components/entry_hub_shell/shell.html·shell.css·shell.js` | 셸 본체(빌드 없음) |
| 새 `app/entry_shell.py` | 컴포넌트 등록, `props()`(stage·사용자·S1 목록), `handle(event)`, 풀블리드 스타일 주입 |
| `app/main.py` | 로그인 전/허브/본 작업 라우팅을 `entry_shell.render()` 하나로, APP_SECRET 경고 → 로그, 아래 안내 문구는 본 작업 화면에서만 |
| `app/hub.py` | 삭제(위쪽 라디오·허브 버튼 → 셸) |
| `app/landing.py` | 삭제(→ C1). `INTRO`의 1~2줄만 셸로 |
| `app/account.py` | 탭 화면(`render_gate`·`_login_tab`·`_signup_tab`·`_guest_tab`·`_consent_step`·`render_status`) 삭제. `current/is_member/own_notices/_enter`는 유지, 로그인·가입·동의·로그아웃 로직은 `entry_shell.handle`이 부르는 순수 함수(`login/signup/consent/logout`)로 |
| `app/general/view.py` | G0 두 버튼 삭제(모달이 대신). `general.step` 없으면 C2로 |
| `app/home.py` | W0 두 카드(`choice_buttons`) 삭제(모달이 `home_mode` 정함) |
| `app/saved_view.py` | 남긴다: S1 맨 아래 '전체 관리' → 이 화면(조건 편집·공고 파일 내려받기). 위쪽 라디오 대신 셸 이벤트 `manage`로 연다 |
| `app/state.py` | 계약에 `shell.stage`·`shell.seq` 추가, `shared.mode='saved'`는 '전체 관리'용으로 유지 |

## Python ↔ JS 이벤트 프로토콜

Python → JS (`data`, 매 실행):
```json
{"stage": "C1|C2|header", "seq": 12,
 "user": {"name": "kim01", "guest": false} | null,
 "error": {"modal": "login|signup", "text": "ID 또는 비밀번호가 맞지 않습니다."} | null,
 "consent": {"login_id": "admin", "terms": [{"key": "service", "title": "...", "version": "...", "body": "..."}]} | null,
 "terms": [{"key", "title", "version", "body"}],
 "saved": [{"id": 3, "mode": "work|general", "kind": "notice|list|letter_template|report_template|general_check",
            "when": "2026-12-03 14:20", "region": "서울특별시 종로구", "title": "...", "actions": ["load", "requery", "list", "doc"]}],
 "flash": "삭제했습니다" | null}
```
JS → Python (`setTriggerValue("event", {...})`, `seq`는 JS가 받은 마지막 `seq`):
| type | 필드 | Python 처리 |
|---|---|---|
| `login` | `id`, `pw` | `authenticate` → 실패면 `error`, 동의 누락이면 `consent`, 성공이면 stage C2 |
| `signup` | `id`, `pw`, `pw2`, `agreed: [key]` | `create_account(id, pw, {key: version})`(동의 시각·버전 기록은 core 그대로) |
| `consent` | `agreed: [key]` | `record_consents` → C2 |
| `guest` | – | `_enter(guest=True)` → C2 |
| `logout` / `to_login` | – | 세션 비우기 → C1(`to_login`은 로그인 모달을 연 채로: `data.open="login"`) |
| `route` | `to: G1-1|G2-1|W2-1|W1-1` | `shared.mode`·`general.step`/`home_mode`·`stage="home"` 설정 → header |
| `home` | – | stage C2(다른 세션 값은 그대로) |
| `delete` | `id` | `saved.delete_work(account_id, id)` → 목록 갱신 |
| `open` | `id`, `action` | 저장 종류별 복원(아래) → header |
| `manage` | – | `shared.mode='saved'`(전체 관리 화면) → header |

`open` 복원: `general_check` → G2-5(`general.step="result"`, `general.loaded`), `notice` → W3(그 공고, `home.go_buildings`), `list` → W3(읍·면·동·선택 복원), `letter_template` → W4, `report_template` → W5. 행 안 빠른 동작: `다시 조회`(W3 조회·판정 화면), `목록`(W3 + 저장 선택), `문서/틀`(W4/W5).

같은 `seq`의 이벤트가 두 번 오면 두 번째는 버린다. 컴포넌트는 늘 페이지 맨 위 같은 자리·같은 key(`entry-hub-shell`)로 그려 다시 그려도 DOM이 유지된다(C1 → C2 전환 애니메이션이 이어지게).

## 테스트 영향

- AppTest로는 v2 컴포넌트 이벤트를 넣을 수 없다 → `handle(event)`를 순수 함수로 두고 **단위 테스트로 직접** 부른다(`tests/test_entry_shell.py`: 로그인 실패/성공/동의 단계/가입 불일치/게스트/삭제 위조/route 4종/open 5종/seq 중복).
- 바뀌는 AppTest: `test_account_ui.py`(6개, 탭 UI → `handle` 테스트로 옮김), `test_hub.py`(6개, 라디오·허브 버튼 → `handle` + `shared.mode` 직접 설정), `test_general_flow.py`·`test_candidates_view.py`의 `top-mode` 라디오 4곳 → 세션 값 직접 설정.
- 바뀌는 E2E 도우미: `signup`·`start_guest`·`open_work`·`switch` → 셸 버튼·모달로. 이 도우미를 쓰는 E2E 13개 파일은 도우미만 바꾸면 따라온다.
- 새 E2E `tests/e2e/test_shell_browser.py`: 지시서 4절의 5가지.

## Task 1: 셸 컴포넌트 골격 + C1 (모달 3종, FLIP, 블러, 인증 이벤트)
- 테스트: `test_entry_shell.py`의 login/signup/consent/guest/seq 케이스(먼저 실패 확인) → `handle` 구현 → 통과.
- 풀블리드: stage가 C1/C2면 `st.html("<style>…</style>")`로 `[data-testid=stHeader]`·`stToolbar`·`stMainBlockContainer` 여백 숨김, 셸 `100dvh`.
- 커밋.

## Task 2: C2 허브 + 헤더 + S1 시트
- 테스트: delete(본인/위조), open 5종, home, logout/to_login.
- 헤더는 C2와 본 작업 화면(`stage="header"`, 높이 56px 한 줄) 공통. 게스트 S1 배너는 잠금 + 누르면 로그인 안내.
- 커밋.

## Task 3: G0/W0 모달 + 라우팅, 기존 허브·랜딩·탭 제거
- 테스트: route 4종 → 해당 화면 첫 위젯이 그려지는지(AppTest로 세션 값 넣고 실행).
- `hub.py`·`landing.py` 삭제, `general/view.py`·`home.py` 선택 버튼 제거, APP_SECRET → 로그.
- 커밋.

## Task 4: E2E 5종 + 기존 E2E 도우미 이전 + Impeccable 점검
- `test_entry_shell.py`(E2E) 5가지, 도우미 교체 후 E2E 전체.
- Impeccable: `impeccable detect app/`(크롬 없음 → URL 검사 불가), 타이포 위계·여백·hover/focus-visible·375px 반응형은 Playwright 스크린샷 1회(축소)로 확인.
- 단위 전체 + E2E 전체, README·이 문서 결과 기록, 로컬 커밋.

## 결정 기록 (2026-12-04)

- 저장된 작업 화면: S1 맨 아래 '전체 관리'로 연결해 남긴다(조건 편집·공고 파일 내려받기).
- S1 행: 저장 하나 = 한 행(저장 일시, 지역 — 틀은 '지역 없음') + 종류·제목.
- 진행: Native(이 세션에서 Task 1~4, 끝에 리뷰어 1명).

## 결과 (2026-12-04)

- Task 1~3: 커밋 14afc82. Task 4: E2E 5종(`tests/e2e/test_shell_browser.py`, W0/G0 4카드 매개변수 + 가입 비밀번호 불일치 즉시 확인), 기존 E2E 도우미를 셸 흐름(`route`·`open_s1`·`to_hub`·`login`·`signup`)으로 이전.
- 단위 테스트와 이름이 겹쳐(`tests/test_entry_shell.py`) E2E 파일은 `test_shell_browser.py`로 두었다(pytest rootdir 모듈 이름 충돌).
- Impeccable: `detect` 0건. first-viewport는 컴포넌트가 shadow root 안에 그려져 선택자 확인이 안 되므로, 임시 서버로 C1·로그인·가입 오류·C2·S1 열림/삭제 확인·G0·머리줄을 데스크톱 1440/모바일 390으로 찍어 finish 리뷰를 받았다.
- 리뷰 반영: S1 삭제 확인 때 무엇을 지우는지 보이게(X는 행 끝), 가입 비밀번호 불일치는 보내기 전에 잡고 확인 칸으로 초점, 빈 칸·서버 오류 때도 첫 빈 칸으로 초점, 행 구분선 끝 처리, 가입 창 제목 아래 경계선, C2 카드 화살표(그림자 hover 제거), C1 설명 2줄, 로드하지 않는 Pretendard를 글꼴 목록에서 제외, 모바일 짧은 제목·터치 영역 40~44px, S1 폭을 카드 줄(880px)에 맞춤.
