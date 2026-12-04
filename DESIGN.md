---
name: 소규모 노후건축물 지원 사업 대상 검색
description: 공고·조례 조건을 건축물대장과 대조해 지원 대상 건물을 찾는 정부 디지털 서비스. 단계 카드를 쌓아 한 번에 결정 하나만 연다.
colors:
  accent: "#1d56bc"
  accent-hover: "#17489f"
  accent-soft: "#e8eff9"
  accent-ink: "#ffffff"
  ink: "#1e2124"
  ink-2: "#58616a"
  bg: "#f4f5f7"
  bg-pressed: "#eceef1"
  surface: "#ffffff"
  line: "#d6dae0"
  line-strong: "#b9c0c9"
  danger: "#c2272d"
  danger-soft: "#fdeeee"
  st-ok: "#2e7d32"
  st-ok-soft: "#e9f3ea"
  st-check: "#b45309"
  st-check-soft: "#fbf0e4"
  st-check-ink: "#9a4708"
  st-ord: "#5b6b7f"
  st-ord-soft: "#eef1f5"
  st-no: "#6b7280"
  st-no-soft: "#f0f1f3"
  st-no-ink: "#58616a"
typography:
  display:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "clamp(26px, 3.2vw, 32px)"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "18px"
    fontWeight: 700
    lineHeight: 1.55
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.55
  meta:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "tnum"
rounded:
  sm: "10px"
  md: "14px"
  lg: "20px"
  pill: "999px"
spacing:
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  2xl: "48px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.sm}"
    padding: "0 18px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0 18px"
    height: "44px"
  button-secondary-hover:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent}"
  button-danger:
    backgroundColor: "{colors.danger}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.sm}"
    height: "44px"
  card-on:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
    padding: "24px 28px"
  card-done:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
    padding: "10px 16px 10px 24px"
  card-off:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.lg}"
    padding: "14px 24px"
  step-current:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent}"
    rounded: "{rounded.pill}"
    padding: "5px 14px"
  step-idle:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "5px 14px"
  badge-ok:
    backgroundColor: "{colors.st-ok-soft}"
    textColor: "{colors.st-ok}"
    rounded: "{rounded.pill}"
    padding: "3px 12px 3px 10px"
  badge-check:
    backgroundColor: "{colors.st-check-soft}"
    textColor: "{colors.st-check-ink}"
    rounded: "{rounded.pill}"
    padding: "3px 12px 3px 10px"
  badge-ord:
    backgroundColor: "{colors.st-ord-soft}"
    textColor: "{colors.st-ord}"
    rounded: "{rounded.pill}"
    padding: "3px 12px 3px 10px"
  badge-no:
    backgroundColor: "{colors.st-no-soft}"
    textColor: "{colors.st-no-ink}"
    rounded: "{rounded.pill}"
    padding: "3px 12px 3px 10px"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    height: "44px"
  alert-info:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
  shell-button:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.sm}"
    height: "52px"
  choice-card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "32px"
  header-bar:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    height: "64px"
---

# Design System: 소규모 노후건축물 지원 사업 대상 검색

> 기준 구현: 토큰은 `app/components/tokens.css`(셸 `.ehs`와 Streamlit `:root`가 함께 읽는다), 작업 화면은 `app/ui.css`·`app/ui.py`·`app/motion.py`, 셸은 `app/components/entry_hub_shell/`, Streamlit 테마는 `.streamlit/config.toml`. 진입·허브 셸과 모든 작업 화면(G1·G2·W1~W4·보고서·전체 관리)이 이 한 벌의 토큰을 쓴다.

## Overview

**Creative North Star: "단계 카드 쌓기"**

분야 표준 정부 디지털 서비스다. 회색 바탕(`#f4f5f7`) 위 흰 카드, 반경 20, 1px 선, 그림자 없음, 파랑 하나. 한 화면에는 지금 내릴 결정 하나만 열린 카드에 두고, 끝낸 결정은 요약 한 줄로 접고, 아직 못 가는 단계는 흐린 제목만 남긴다. 위계는 장식이 아니라 글자 굵기·크기와 1px 선으로 만든다.

Streamlit 기본 대시보드처럼 모든 칸을 펼친 배치, 배너·슬로건·아이콘 타일이 가득한 지자체 포털 첫 화면은 의도적으로 거부한다. 색은 파랑 하나와 판정 상태 네 색뿐이고, Streamlit 기본 빨강은 어느 화면에도 나오지 않는다.

시스템은 두 층이다. 셸(처음 화면·용도 선택·저장 작업 시트·모달)은 크고 느긋하다(버튼 52px). 작업 화면은 같은 토큰으로 더 촘촘하다(버튼·입력 44px, 카드 안쪽 24px 28px). 움직임은 하나의 곡선과 한 벌의 시간(300ms)을 공유해 한 앱으로 느껴진다.

**Key Characteristics:**
- 회색 바탕(`bg`) 위 흰 카드(`surface`), 반경 20, 1px `line`, 그림자 없음
- 주 동작 파랑(`accent`) 하나. 열린 카드 하나에 파랑 채움 버튼 하나
- 시스템 한글 산세리프, 굵기 700/600/400, 글꼴을 새로 들이지 않음
- 판정 상태 색 네 가지(초록·주황·회청색·회색)는 이름이 대상에 따라 달라도 색은 공유
- 단계 막대는 카드 위, 보고서 링크는 막대 오른쪽 끝
- 모든 움직임은 `cubic-bezier(0.22, 1, 0.36, 1)` 300ms 계열, 움직임 줄이기 설정이면 전부 끔

## Colors

차가운 회색 중립 위에 행정 파랑 하나, 판정 상태 네 색, 지우기·오류 전용 빨강.

### Primary
- **행정 파랑** (`accent` #1d56bc): 주 동작 채움, 초점 링, 커서, 링크, 현재 단계 글자, 접힌 카드의 완료 표시. 흰 글자 대비 6.9:1. Streamlit 테마의 `primaryColor`·`linkColor`도 같은 값.
- **짙은 행정 파랑** (`accent-hover` #17489f): 주 버튼·링크 hover.
- **옅은 파랑 물빛** (`accent-soft` #e8eff9): 현재 단계 알약 바탕, 보조 버튼 hover, 다중선택 칩, 원문 근거 강조, 정보 알림 바탕.
- **파랑 위 흰 글자** (`accent-ink` #ffffff): 파랑·빨강 채움 위 글자.

### Neutral
- **먹색 잉크** (`ink` #1e2124): 본문·제목·라벨.
- **보조 회색 잉크** (`ink-2` #58616a): 설명, 캡션, 요약 줄의 내용, 아직 못 가는 카드 제목, 비활성 단계, 보고서 링크.
- **서류 회색 바탕** (`bg` #f4f5f7): 화면 바탕, 미래 카드(투명이라 바탕이 비침), 표 머리.
- **눌린 회색** (`bg-pressed` #eceef1): Streamlit `secondaryBackgroundColor`, 셸 조용한 버튼 hover.
- **흰 종이** (`surface` #ffffff): 카드, 헤더, 입력, 팝오버.
- **가는 테두리** (`line` #d6dae0): 카드·접기 칸·카드 안 구분선·팝오버 테두리.
- **짙은 테두리** (`line-strong` #b9c0c9): 입력·보조 버튼 테두리, 단계 사이 이음선, 파일 올리기 점선, 스크롤바.

### Status (판정 상태)
상태 색은 지도 핀·배지·알림·막대가 모두 같은 토큰을 읽는다(`tests/test_theme.py`가 지도 색과 맞춰 본다). 배경은 `-soft` 짝.
- **해당 가능 초록** (`st-ok` #2e7d32, soft #e9f3ea): 판정 엔진 CANDIDATE.
- **확인 필요 주황** (`st-check` #b45309, soft #fbf0e4): NEEDS_CHECK. 경고 알림 바탕도 같은 짝.
- **조례만 회청색** (`st-ord` #5b6b7f, soft #eef1f5): ORDINANCE_ONLY. 파랑 계열로 하면 주 동작 색과 겹쳐서 일부러 회청색을 쓴다.
- **해당 없음 회색** (`st-no` #6b7280, soft #f0f1f3): NOT_ELIGIBLE.
- **배지 글자:** 13px 배지 글자는 옅은 바탕 위 4.5:1을 넘어야 한다. `st-check`(4.47:1)·`st-no`(4.28:1)는 모자라서 배지 글자만 `st-check-ink` #9a4708(5.70:1)·`st-no-ink` #58616a를 쓴다. 지도 핀은 원래 색 그대로(`tests/test_theme.py`가 대비를 계산해 본다).

### Semantic
- **경고 빨강** (`danger` #c2272d, soft #fdeeee): 오류 알림, 삭제 확정(키가 `danger-`로 시작하는 버튼과 셸 삭제 칩)에만. 눌린 상태 `#a51f25`는 토큰이 아닌 직접 값.

### Named Rules
**The One Blue Rule.** 강조 색은 `accent` 하나다. 열린 카드에 파랑 채움 버튼은 하나, 나머지는 흰 바탕+선이거나 밑줄 링크다. 두 번째 강조 색(보라·청록 등)은 들이지 않는다.

**The Status-Not-Accent Rule.** 판정을 말하는 색은 `st-*` 네 가지뿐이고, 같은 색을 단추나 장식에 쓰지 않는다. 배지는 색에만 기대지 않고 항상 이름 글자를 함께 쓴다.

**The Token-Only Rule.** 색·모서리·곡선은 `tokens.css` 변수로만 쓴다. Streamlit 기본 빨강이 보이면 `config.toml` 테마가 빠진 것이다.

## Typography

**Body Font:** 시스템 한글 산세리프 (Apple SD Gothic Neo → Malgun Gothic → Noto Sans KR → system-ui). 새 글꼴을 들이지 않는다. 제목 글꼴(`headingFont`)도 같은 스택이다.

**Character:** 운영체제가 가진 한글 서체를 그대로 쓴다. 웹폰트가 없어 첫 화면이 바로 그려지고 공문서처럼 익숙하다. 위계는 굵기와 크기로만 만든다.

### Hierarchy
- **Display** (700, `clamp(26px, 3.2vw, 32px)`, 1.3, -0.025em): 셸의 화면당 하나뿐인 제목(서비스명, 용도 질문).
- **Headline** (700, 26px, 1.3, -0.02em, 모바일 22px): 작업 화면의 유일한 화면 제목(지역 경로 '구 › 동', '내 건물 확인하기'). `text-wrap: balance`.
- **Title** (700, 18px, -0.01em): 카드 제목. 미래 카드는 600 + `ink-2`. 접힌 카드의 제목은 16px/700.
- **Body** (400, 16px, 1.55): 기본 글자. 문단은 `text-wrap: pretty`.
- **Label** (600, 15px): 위젯 라벨, 탭, 단계 막대 글자, 접힌 카드 요약(15px/400 `ink-2`), 카드 안 소제목(h4·h5는 16px).
- **Meta** (400, 13px, 숫자 tabular-nums): 지표 라벨(600), 캡션, 전체 관리 행 메타. 배지는 13px/700(큰 배지 18px/700), 지표 값은 24px/700.

### Named Rules
**The Keep-All Rule.** 한글은 `word-break: keep-all`로 어절 단위로 줄바꿈한다. 제목은 `balance`, 문단은 `pretty`.

**The Weight-Not-Color Rule.** 위계는 굵기(700/600/400)와 크기로 만든다. 제목을 색으로 칠하지 않는다. 색을 바꾸는 것은 미래 카드를 흐리게 할 때뿐이다.

## Layout

- **바탕과 폭:** 본문 컨테이너 최대 1320px, 위 여백 3.5rem, 아래 4rem. 일반인 화면(G)은 가운데 760px 좁은 기둥(`st-key-gpage`). 셸은 뷰포트를 덮는 고정 층(100dvh)에 카드 560px(처음 화면)·880px(용도 선택·저장 작업 시트)·모달 480px.
- **순서(위에서 아래):** 단계 막대 → 화면 제목(지역 경로) → 카드 줄. 카드 사이 간격은 Streamlit 기본 세로 간격, 카드 안 요소 사이는 14px.
- **카드 안 구분:** 안의 묶음은 상자가 아니라 위 1px 선 + 14px 여백으로 나눈다(`line`). 공고 근거 강조만 옅은 파랑 바탕 상자.
- **간격 리듬:** 8 / 12 / 16 / 24 / 32 / 48px. 카드 안쪽 24px 28px(모바일 18px 16px).
- **반응형(640px 이하):** 컨테이너 좌우 12px, 제목 22px, 카드 안쪽 줄임, 단계 막대는 줄바꿈하고 `::before` 이음선을 숨기며 보고서 링크는 막대 아래 한 줄로 내려간다. 후보 건물 건수 지표는 3열 줄바꿈. 셸은 선택 카드 1열, 칩 40px.
- **터치 대상:** 작업 화면 버튼·입력 최소 44px, 셸 버튼 52px·입력 48px·모바일 삭제 44px.

## Elevation & Depth

평평하다. 모든 카드·입력·접기 칸·표는 그림자 없이 1px 선으로만 구분한다. 그림자는 바닥에서 떠 있는 층에만 붙는다.

### Shadow Vocabulary
- **떠 있는 층** (`box-shadow: 0 24px 48px -16px rgba(30,33,36,0.28), 0 2px 6px rgba(30,33,36,0.08)`, 토큰 `--shadow-float`): 팝오버 본문, 토스트, 셸 모달, 펼친 저장 작업 시트.
- **접힌 배너** (`box-shadow: 0 8px 24px -12px rgba(30,33,36,0.22)`): 셸 화면 아래 접힌 저장 작업 배너만.
- **스크림** (`rgba(30,33,36,0.28)`, 토큰 `--scrim`, + `backdrop-filter: blur(12px)`): 셸 모달·시트 뒤.

### Named Rules
**The Float-Only Shadow Rule.** 카드·입력·표에는 그림자를 넣지 않는다. 그림자는 팝오버·토스트·모달·시트처럼 떠 있는 층 전용이다.

## Shapes

- **작은 반경** (`rounded.sm` 10px): 버튼, 입력, 선택 상자, 강조 상자. Streamlit 테마 `baseRadius`·`buttonRadius`도 10px.
- **중간 반경** (`rounded.md` 14px): 알림 상자, 접기 칸, 표, 파일 올리기, 셸 작업 헤더.
- **큰 반경** (`rounded.lg` 20px): 단계 카드(열림·접힘·미래), 셸 카드·시트·모달, 팝오버.
- **알약형** (`rounded.pill`): 단계 막대 항목, 상태 배지, 칩.
- 선은 1px. 점선은 파일 올리기 칸에만. 한쪽만 굵은 강조 막대는 없다(알림도 사방 선).
- 배지의 8px 색 점이 상태의 유일한 도형이다. 그림 아이콘·이모지 대신 글자와 점을 쓴다.

## Components

### Step Card (signature: 단계 카드 쌓기)
`ui.card(key, title, state="on"|"done"|"off")`가 그리는 단계 카드. 키는 `card-{state}-{key}`다. 상태 조각 뒤의 `-`까지 선택자 계약이라, 상태가 바뀌면 키가 바뀌어 새로 그려진다.
- **on(열림):** 흰 바탕, 1px `line`, 반경 20, 안쪽 24px 28px. 제목 18px/700과 내용, 그리고 파랑 주 버튼 하나. 열릴 때 8px 아래에서 올라온다(320ms).
- **done(접힘):** 같은 흰 카드를 안쪽 10px 16px 10px 24px로 줄여 한 줄만 둔다. 제목(16px/700) + 요약(15px `ink-2`, 말줄임) + 오른쪽 끝 [바꾸기](밑줄 링크 버튼). 완료 값은 `accent` 700. 접힌 카드에는 내용을 그리지 않는다.
- **off(미래):** 투명 바탕(회색 바탕이 비침), 안쪽 14px 24px, 제목만 600 + `ink-2`. 눌러도 열리지 않는다.
- **카드 안 카드 금지:** 안의 묶음은 위 구분선으로 나눈다.

### Step Bar
카드 줄 위의 단계 막대(`motion.step_bar`). 알약형 항목이 가는 선(20px, `line-strong`)으로 이어진다.
- **지금 단계:** `accent-soft` 바탕 + `accent` 글자 + 30% 파랑 테두리. 채움 파랑이 아니다(주 버튼은 카드 안에만).
- **지난 단계:** 투명, 잉크 글자, hover 때 흰 바탕 + `line-strong` 테두리. 누르면 그 단계로.
- **갈 수 없는 단계:** `ink-2`, 불투명도 .6, 비활성.
- **보고서 링크:** 막대 오른쪽 끝(`margin-left: auto`)에 테두리·바탕 없는 조용한 링크. 모바일에서는 막대 아래 한 줄.
- 현재 단계는 스크린리더용 `.sr-only` 문장으로도 알린다.

### Buttons
담백하다. 높이 44px, 좌우 18px, 600.
- **Primary:** `accent` 채움 + 흰 글자, hover `accent-hover`. 열린 카드당 하나. 예: [건축물대장 조회], [후보 건물 찾기], [확인하기].
- **Secondary:** 흰 바탕 + `line-strong` 테두리 + 잉크 글자. hover 때 `accent-soft` 바탕 + `accent` 테두리·글자.
- **Tertiary(링크형):** `ink-2` 글자, 밑줄(offset 3px), hover 시 `accent`. [바꾸기]와 보고서 링크.
- **Danger:** 키가 `danger-`로 시작하는 primary만 `danger` 채움. 삭제 확정에만.
- **Press / Disabled / Focus:** 누르면 1px 내려감(120ms). 비활성은 불투명도 .45. 초점은 2px `accent` 외곽선(offset 2px).
- 셸 버튼은 같은 색이되 높이 52px, 17px/600, 조용한 버튼(`bg` 채움 + `line`)이 하나 더 있다.

### Status Badge
`ui.status_badge(status, label, big)`. 8px 색 점 + 이름, 알약형, `st-*` 글자 + `-soft` 바탕, 13px/700(큰 배지 18px/700, 일반인 결과의 첫 줄). 색은 대상과 상관없이 같고 이름만 다르다.

| 판정 | 색 | 일반인(G) | 실무용(W) |
|---|---|---|---|
| CANDIDATE | 초록 | 해당 가능 | 1차 후보 (공고 없이 조례 기준이면 '소규모 노후 건축물') |
| NEEDS_CHECK | 주황 | 확인 필요 | 확인필요 |
| ORDINANCE_ONLY | 회청색 | 조례 기준만 해당 | 조례만 충족 |
| NOT_ELIGIBLE | 회색 | 해당 없음 | 비해당 |

### Inputs / Fields
- **Style:** 높이 44px, `line-strong` 테두리, 반경 10, 흰 바탕. 라벨은 위 15px/600. 글·숫자·날짜·선택·다중선택이 같은 모양.
- **Focus:** 테두리 `accent` + 1px `accent` 링. 커서도 `accent`.
- **다중선택 칩:** `accent-soft` 바탕 + `accent` 글자(채움 파랑은 주 버튼 하나뿐이라 옅게).
- **파일 올리기:** 흰 바탕 + `line-strong` 점선 + 반경 14, 안내문을 한글('파일을 여기에 끌어다 놓으세요', '파일 고르기')로 바꿔 둔다. CSS로 가리지 않고 셸 JS(`shell.js` koreanize)가 글자 노드 값을 바꿔 낭독기도 한글로 읽는다. 문서 언어도 셸이 `lang="ko"`로 정한다.

### Alerts
옅은 바탕 + 30% 색 테두리 사방 + 잉크 글자. 정보 `accent-soft`, 경고 `st-check-soft`, 성공 `st-ok-soft`, 오류 `danger-soft`. 한쪽 막대 없음.

### Popover, Dropdown, Expander
- 팝오버·드롭다운은 누른 자리(왼쪽 위)에서 scale .96 → 1로 커지며 나온다. 팝오버 본문은 반경 20 + `line` + 떠 있는 층 그림자.
- 접기 칸은 `line` 테두리 + 반경 14, 안이 위에서 드러난다(260ms). 카드 안 접기 칸은 투명 바탕.

### Shell (진입·허브)
- **헤더:** 흰 바탕 64px 아래 `line`. 작업 단계에서는 사방 선 + 반경 14의 56px 한 줄. 서비스명 17px/700(hover `accent`), 사용자 이름 600 + 밑줄 링크.
- **선택 카드:** 흰 바탕, 반경 20, 안쪽 32px, 최소 높이 200px, 전체가 버튼. hover 때 `accent` 테두리 + `accent-soft`, 오른쪽 아래 파랑 화살표.
- **저장 작업 시트:** 화면 아래 접힌 배너(64px)가 위로 커져 시트가 된다(340ms). 행은 제목 + 13px 메타 + 종류 배지 + 빠른 동작 칩 + 원형 삭제. 삭제는 2단계(행이 `danger-soft`, [취소][삭제 칩]).
- **모달:** 누른 버튼 자리에서 가운데로 변형(FLIP)하고 닫으면 그 자리로 돌아간다. 뒤에 스크림.
- 전체 관리 화면의 행은 이 시트 행과 같은 문법(제목 600, 메타 13px, 행 위 `line` 구분선).

## Motion

- **곡선과 시간:** `--ease: cubic-bezier(0.22, 1, 0.36, 1)`, `--morph: 300ms`, `--collapse: 250ms`(셸 모달 닫힘). 호버는 160ms, 누름은 120ms.
- **화면 전환(`motion.view`):** 앞 단계로는 오른쪽에서 16px 이동 + 페이드, 뒤로는 왼쪽에서(300ms). 방향이 없으면 200ms 페이드만. 같은 화면 안의 다시 그리기는 움직이지 않는다.
- **카드 진입:** 열린 카드가 8px 아래에서 올라온다(320ms).
- **단계 막대:** 현재 단계 알약이 진행 방향으로 채워진다(clip-path, 300ms).
- **지역 제목:** 동이 바뀔 때 동 이름만 왼쪽에서 10px 밀려 들어온다(320ms).
- **팝오버·드롭다운(pop-in):** translateY(-4px) + scale .96 → 1, 200ms.
- **접기 칸:** 위에서 드러남 260ms, 화살표 회전 260ms.
- **실행 중:** 달리는 사람 그림 대신 16px 회전 원(.8s).

### Named Rules
**The Reduced-Motion Rule.** `prefers-reduced-motion: reduce`이면 `--morph`·`--collapse`를 0ms로 하고 화면·카드·막대·제목·팝오버·접기 칸의 애니메이션과 버튼 전환을 모두 끈다. 실행 중 회전만 2.4s로 느리게 남긴다.

**The Return-To-Origin Rule.** 떠오르는 층은 누른 자리에서 나와 그 자리로 돌아간다. 팝오버는 버튼에서, 셸 모달은 누른 버튼에서, 시트는 배너에서.

## Streamlit 1.67 구현 메모

- Streamlit 1.67은 `data-baseweb` 속성을 붙이지 않는다. 선택자는 `data-testid`(`stVerticalBlock`, `stBaseButton-primary|secondary|tertiary`, `stTextInputRootElement`, `stNumberInputContainer`, `stDateInputField`, `stAlertContainer`, `stPopoverBody` 등)와 우리가 붙인 `st-key-*` 클래스로만 건다. 드롭다운은 `div:has(> [data-testid$="VirtualDropdown"])`로 잡는다.
- 단계 카드 키 계약: `card-{state}-{key}`(`ui.card_key`). 선택자는 `[class*="st-key-card-done-"]`처럼 상태 조각 뒤 `-`까지 맞춰 쓴다. 카드 컨테이너는 `[data-testid="stVerticalBlock"][class*="st-key-card-"]`로 고르고, 테두리·반경은 Streamlit 기본을 이기려 `!important`를 쓴다.
- 다른 키 계약: `stepnav-{fwd|back}-{n}`, `step-{i}(-cur)`, `open-report`, `view-{scope}-{name}-{dir}-{n}`, `crumb-{n}`, `danger-*`, `ev-*`, `gpage*`, 카드 안 묶음 `letter-*`·`cand-*`·`sv-*`.
- 토큰은 `motion.css()`가 `tokens.css`와 `ui.css`를 한 `<style>`로 주입한다. 테마색은 `.streamlit/config.toml`에 같은 값을 적어 위젯 기본색(빨강 포함)이 파랑·상태 색으로 바뀌게 한다. 보라(`violet*`)는 회청색 `#5b6b7f`로 덮어 두 번째 강조 색을 막는다.
- 툴바는 `toolbarMode = "minimal"`, 장식 줄(`stDecoration`)과 달리는 사람 아이콘은 숨긴다.

## Do's and Don'ts

### Do:
- **Do** 지금 결정은 열린 카드 하나에 두고, 끝낸 결정은 요약 한 줄 + [바꾸기]로 접고, 미래 단계는 흐린 제목만 둔다.
- **Do** 열린 카드마다 파랑 채움 버튼 하나. 단계 막대는 카드 위에, 보고서 링크는 막대 오른쪽 끝에 조용히 둔다.
- **Do** 카드 안 묶음은 위 1px `line` 구분선 + 14px 여백으로 나눈다.
- **Do** 판정은 `st-*` 색 + 이름 글자 배지로 쓴다. 일반인은 '해당 가능·확인 필요·조례 기준만 해당·해당 없음', 실무용은 '1차 후보·확인필요·조례만 충족·비해당'.
- **Do** 색·모서리·곡선은 `tokens.css` 변수로, 움직임은 `--ease`와 300ms 계열로 쓴다.
- **Do** 새 CSS는 `data-testid`와 `st-key-*`로 걸고, 카드 키는 `card-{state}-{key}`를 지킨다.
- **Do** 움직임을 추가하면 `prefers-reduced-motion` 규칙 목록에도 함께 넣는다.

### Don't:
- **Don't** 카드 안에 테두리 상자(카드 안 카드)를 만들지 않는다. 구분선을 쓴다.
- **Don't** 제목 위에 작은 머리말(키커·아이브로)을 얹지 않는다.
- **Don't** 한쪽만 굵은 강조 막대(알림·카드·인용)를 쓰지 않는다. 테두리는 사방 1px.
- **Don't** 파랑 외의 두 번째 강조 색을 들이지 않는다. '조례만'도 파랑이 아니라 회청색이다.
- **Don't** 이모지·글자 아이콘으로 상태나 동작을 꾸미지 않는다.
- **Don't** Streamlit 기본 빨강(`#ff4b4b` 계열)을 어디에도 남기지 않는다. 빨강은 `danger` 하나, 지우기와 오류에만.
- **Don't** 카드·입력·표에 그림자를 넣지 않는다. 그림자는 떠 있는 층 전용.
- **Don't** 새 웹폰트를 들이거나 글꼴 스택을 바꾸지 않는다.
- **Don't** 배너·슬로건·아이콘 타일이 가득한 지자체 포털 화면, 모든 칸을 펼친 대시보드 배치를 만들지 않는다.
