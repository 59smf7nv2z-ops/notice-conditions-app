---
name: 소규모 노후건축물 지원 사업 대상 검색
description: 공고·조례 조건을 건축물대장과 대조해 지원 대상 건물을 찾는 정부 디지털 서비스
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
typography:
  display:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "clamp(26px, 3.2vw, 32px)"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "22px"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.02em"
  title-sm:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "18px"
    fontWeight: 700
    lineHeight: 1.55
  lead:
    fontFamily: "Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.55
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
  lg: "20px"
  xl: "24px"
  2xl: "32px"
  3xl: "48px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.sm}"
    padding: "0 20px"
    height: "52px"
    typography: "{typography.lead}"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.accent}"
    rounded: "{rounded.sm}"
    padding: "0 20px"
    height: "52px"
  button-secondary-hover:
    backgroundColor: "{colors.accent-soft}"
  button-quiet:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0 20px"
    height: "52px"
  button-quiet-hover:
    backgroundColor: "{colors.bg-pressed}"
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
    padding: "clamp(28px, 6vw, 48px)"
  choice-card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "32px"
  choice-card-hover:
    backgroundColor: "{colors.accent-soft}"
  route-button:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.md}"
    padding: "20px 22px"
  route-button-hover:
    backgroundColor: "{colors.accent-soft}"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "0 14px"
    height: "48px"
  chip:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "0 12px"
    height: "32px"
  chip-danger:
    backgroundColor: "{colors.danger}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.pill}"
  badge-kind:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent}"
    rounded: "{rounded.pill}"
    padding: "1px 8px"
  header-bar:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    height: "64px"
  sheet:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
    width: "min(880px, calc(100% - 32px))"
  modal:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
    width: "min(480px, calc(100% - 32px))"
---

# Design System: 소규모 노후건축물 지원 사업 대상 검색

> 기준 구현: `app/components/entry_hub_shell/shell.css`의 `.ehs` 변수 블록. 이 문서의 토큰은 그 셸(C1 랜딩·인증 모달, C2 용도 허브, S1 저장 작업 시트, G0/W0 시작 모달, 본 작업 헤더)에서 뽑았다.
> 본 작업 화면(`app/*.py`)은 아직 기본 Streamlit에 `.streamlit/config.toml` 테마(`primaryColor = "#c8323a"`, 빨강)를 쓰며 **이 시스템으로 옮겨지지 않았다.** 새 화면과 이전 작업은 이 문서의 토큰을 기준으로 삼는다.

## Overview

**Creative North Star: "한 화면에 결정 하나"**

GOV.UK의 명료함에 토스·네이버 부동산의 매끄러움을 더한 분야 표준 정부 디지털 서비스다. 회색 바탕 위 흰 카드, 파랑 하나, 시스템 한글 산세리프. 한 화면에는 사용자가 내릴 결정 하나만 놓고, 나머지는 여백으로 둔다. 위계는 장식이 아니라 글자 굵기·크기 대비와 테두리로 만든다.

밀도는 낮고 터치 대상은 크다(버튼 52px, 입력 48px, 모바일 삭제 버튼 44px). 화면은 평평하며, 그림자는 바닥에서 떠 있는 것(모달, 펼친 시트)에만 붙는다. 움직임은 하나의 문법을 따른다. 누른 자리에서 커져 나오고, 닫으면 그 자리로 돌아간다.

배너·슬로건·아이콘 타일이 가득한 지자체 포털 첫 화면은 의도적으로 거부한다.

**Key Characteristics:**
- 회색 바탕(`bg`) 위 흰 카드(`surface`), 1px 테두리(`line`)
- 주 동작 색은 파랑(`accent`) 하나. 한 화면에 채움 버튼 하나, 테두리 버튼 하나
- 시스템 한글 산세리프, 굵기 700/600/400로 위계
- 모서리 10 / 14 / 20px, 칩·배지는 알약형
- 그림자는 떠 있는 층에만, 오버레이는 잉크 28% + blur 12px
- 버튼 → 모달 FLIP 변형, 배너 → 시트 확장

## Colors

차가운 회색 중립 위에 행정 파랑 하나, 위험 상태에만 빨강을 쓰는 절제된 팔레트.

### Primary
- **행정 파랑** (`accent`): 주 동작 버튼 채움, 보조 버튼 테두리·글자, 초점 링, 입력 커서, 선택 카드 화살표, 링크 hover. 화면의 유일한 유채색 강조.
- **짙은 행정 파랑** (`accent-hover`): 주 버튼 hover.
- **옅은 파랑 물빛** (`accent-soft`): 보조 버튼·선택 카드·경로 버튼 hover 바탕, 종류 배지 바탕.
- **파랑 위 흰 글자** (`accent-ink`): 파랑·빨강 채움 위 글자.

### Neutral
- **먹색 잉크** (`ink`): 본문·제목 글자.
- **보조 회색 잉크** (`ink-2`): 설명, 메타, 비활성 라벨, 닫기 아이콘.
- **서류 회색 바탕** (`bg`): 화면 바탕, 조용한 버튼 채움, 행 hover, 약관 본문 바탕.
- **눌린 회색** (`bg-pressed`): 조용한 버튼 hover, 목록 행 사이 구분선.
- **흰 종이** (`surface`): 카드, 헤더, 시트, 모달, 입력.
- **가는 테두리** (`line`): 카드·헤더·시트·약관 테두리, 모달 머리·발 구분선.
- **짙은 테두리** (`line-strong`): 입력 테두리, 조용한 버튼 hover 테두리, 스크롤바.

### Semantic
- **경고 빨강** (`danger`): 오류 문구, 삭제 확인 질문, 삭제 확정 칩 채움, 삭제 버튼 hover 아이콘.
- **옅은 경고 바탕** (`danger-soft`): 삭제 확인 중인 행 바탕, 삭제 버튼 hover 원.

### Named Rules
**The One Blue Rule.** 강조 색은 `accent` 하나다. 한 화면에 파랑 채움 버튼은 하나, 파랑 테두리 버튼은 많아야 하나. 빨강(`danger`)은 지우기와 오류에만 쓴다.

**The Token-Only Rule.** 셸 안의 색은 `.ehs` 변수로만 쓴다. 디자인 레퍼런스가 바뀌면 그 블록만 고친다.

## Typography

**Body Font:** 시스템 한글 산세리프 (Apple SD Gothic Neo → Malgun Gothic → Noto Sans KR → system-ui)

**Character:** 운영체제가 이미 가진 한글 서체를 그대로 쓴다. 웹폰트를 불러오지 않으므로 첫 화면이 바로 그려지고, 공문서처럼 익숙하다. Pretendard는 로드되지 않아 스택에서 뺐다. 다시 넣으려면 폰트 파일을 실제로 불러올 때만 넣는다.

### Hierarchy
- **Display** (700, `clamp(26px, 3.2vw, 32px)`, 1.3, -0.025em, `text-wrap: balance`): 화면당 하나뿐인 제목(C1 서비스명, C2 질문).
- **Headline** (700, 24px, -0.02em): 선택 카드 제목(실무용/일반인).
- **Title** (700, 22px, 1.3, -0.02em): 모달 제목.
- **Title-sm** (700, 18px): 경로 버튼 제목.
- **Lead** (400, 17px): C1 설명 문단. 버튼 글자도 17px/600.
- **Body** (400, 16px, 1.55): 기본 글자, 선택 카드 설명(최대 32ch).
- **Label** (600, 15px): 입력 라벨, 약관 동의 라벨, 오류 문구, 헤더 사용자 영역.
- **Meta** (400, 13px, tabular-nums): 저장 행 날짜·메타, 입력 도움말, 약관 본문. 배지·칩은 12~13px/600.

### Named Rules
**The Keep-All Rule.** 한글은 `word-break: keep-all`로 어절 단위로 줄바꿈한다. 제목은 `balance`, 문단은 `pretty`.

**The Weight-Not-Color Rule.** 위계는 굵기(700/600/400)와 크기로 만든다. 제목을 색으로 칠하지 않는다.

## Layout

- **단계 구조:** C1·C2는 뷰포트 전체를 덮는 고정 층(`100dvh`, 회색 바탕), 내용은 가운데 정렬(`place-items: center`, 바닥 여백 120px은 S1 배너 자리). 본 작업 단계에서는 셸이 56px 높이의 둥근 헤더 한 줄로 줄어든다.
- **폭:** C1 카드 560px, C2·S1 880px, 모달 480px(회원가입·약관 560px). 모두 `min(…, 100%)` 또는 `calc(100% - 32px)`로 좁은 화면에 맞춘다.
- **헤더:** 64px, 좌우 여백 `clamp(16px, 4vw, 48px)`, 왼쪽 서비스명, 오른쪽 사용자 이름 + 밑줄 링크.
- **간격 리듬:** 8 / 12 / 16 / 20 / 24 / 32 / 48px. 버튼 쌍 간격 12px, 카드 사이 16px, 모달 안 필드 사이 16px, 모달 안쪽 여백 32px(모바일 24px).
- **반응형:** 640px 이하에서 선택 카드는 1열(안쪽 24px), 서비스명은 짧은 이름으로, 저장 행은 2행 그리드(제목+삭제 / 빠른 동작), 칩 40px·삭제 44px로 커진다. 380px 이하에서 로그인·계정 등록 버튼 쌍도 1열.

## Elevation & Depth

평평한 것이 기본이다. 바닥에 붙은 표면(카드, 헤더, 선택 카드)은 그림자 없이 1px 테두리로만 구분한다. 그림자는 바닥에서 떠 있는 층에만 붙고, 그 층 뒤에는 흐린 스크림이 깔린다.

### Shadow Vocabulary
- **떠 있는 층** (`box-shadow: 0 24px 48px -16px rgba(30,33,36,0.28), 0 2px 6px rgba(30,33,36,0.08)`): 모달, 펼친 S1 시트.
- **접힌 배너** (`box-shadow: 0 8px 24px -12px rgba(30,33,36,0.22)`): 화면 아래 떠 있는 접힌 S1 배너.
- **스크림** (`rgba(30,33,36,0.28)` + `backdrop-filter: blur(12px)`): 모달·시트 뒤 배경.

### Named Rules
**The Float-Only Shadow Rule.** 그림자는 떠 있는 층(모달, 시트, 하단 배너)에만 쓴다. 바닥 카드는 테두리로 구분한다.

## Shapes

부드럽지만 둥글둥글하지 않은 모서리. 큰 층일수록 반경이 크다.
- **작은 반경** (`rounded.sm`): 버튼, 입력.
- **중간 반경** (`rounded.md`): 경로 버튼, 약관 상자, 저장 행, 본 작업 헤더.
- **큰 반경** (`rounded.lg`): 카드, 선택 카드, 시트, 모달.
- **알약형** (`rounded.pill`): 칩, 종류 배지. 원형: 닫기(40px)·삭제(36px) 아이콘 버튼.
- 아이콘은 선 굵기 2의 인라인 SVG(20px, 삭제 16px), 끝·모서리 둥글게.

## Components

### Buttons
담백하고 큼직하다.
- **Shape:** 작은 반경, 높이 52px, 좌우 20px, 17px/600.
- **Primary:** `accent` 채움 + 흰 글자. hover `accent-hover`.
- **Secondary:** 흰 바탕 + `accent` 테두리·글자. hover `accent-soft` 바탕. Primary와 같은 너비로 나란히 놓는다.
- **Quiet:** `bg` 채움 + `line` 테두리 + 잉크 글자. hover `bg-pressed` + `line-strong`. 덜 중요한 진입(게스트)용.
- **Press / Loading:** 누르면 1px 내려감(120ms). 제출 중에는 비활성(불투명도 0.72) + 글자 옆 16px 회전 링.
- **Link:** 보조 회색 글자, 1px 밑줄(offset 3px), hover 시 `accent`.

### Chips
- **Style:** 흰 바탕, `line` 테두리, 알약형, 높이 32px(모바일 40px), 13px/600.
- **Hover:** 테두리·글자 `accent`.
- **Danger:** 삭제 확정 칩만 `danger` 채움 + 흰 글자.
- **Kind badge:** `accent-soft` 바탕 + `accent` 글자, 12px/600, 저장 행의 작업 종류 표시.

### Cards / Containers
- **Corner Style:** 큰 반경.
- **Background:** `surface`, 테두리 `line`, 그림자 없음.
- **Hero card (C1):** 폭 560px, 안쪽 `clamp(28px, 6vw, 48px)`.
- **Choice card (C2):** 2열, 최소 높이 200px, 안쪽 32px. 제목 24px/700, 설명 16px 보조 회색, 오른쪽 아래 파랑 화살표. 카드 전체가 버튼이며 hover 시 테두리 `accent` + 바탕 `accent-soft`.
- **Route button (G0/W0 모달):** 중간 반경, 안쪽 20px 22px, 제목 18px/700 + 설명 15px. hover는 선택 카드와 같다.

### Inputs / Fields
- **Style:** 높이 48px, `line-strong` 테두리, 작은 반경, 흰 바탕, 커서 `accent`. 라벨은 위에 15px/600, 도움말은 아래 13px 보조 회색.
- **Hover:** 테두리가 한 단계 짙어짐.
- **Focus:** 2px `accent` 외곽선(안쪽 -1px) + 테두리 `accent`. 셸 전체 초점 표시는 2px `accent` 외곽선, offset 2px.
- **Error:** 필드 아래가 아닌 폼 끝의 `role="alert"` 문단에 `danger` 15px/600.
- **Terms block:** `line` 테두리 상자, 위는 `bg` 바탕 13px 약관 본문(최대 128px 스크롤), 아래는 20px 체크박스(`accent-color`) + 동의 라벨.

### Navigation
- **Header bar:** 흰 바탕 64px, 아래 `line` 1px. 서비스명 17px/700(hover `accent`), 오른쪽 사용자 이름 600 + 밑줄 링크. 본 작업 단계에서는 사방 테두리 + 중간 반경의 56px 한 줄 카드가 된다.

### S1 저장 작업 시트 (signature)
화면 아래 떠 있는 둥근 배너(높이 64px, 880px)가 위로 커져 시트(최대 `min(78dvh, 640px)`)가 된다. 화살표가 180° 뒤집히고, 그림자가 떠 있는 층 그림자로 바뀐다(340ms, `--ease`). 비회원에게는 "로그인 후 이용 가능"을 보이고 누르면 140px까지 살짝 펼쳐 안내한다.
- **Row:** 제목(600, 말줄임) + 13px 메타 + 종류 배지 / 빠른 동작 칩 / 원형 삭제 버튼. 행 사이 `bg-pressed` 1px 선, hover `bg` 바탕.
- **2단계 삭제:** 삭제를 누르면 행이 `danger-soft`로 바뀌고 빨강 질문 + [취소][삭제(빨강 칩)]가 빠른 동작 자리에 나온다.

### Modal (signature)
흰 바탕, 큰 반경, 떠 있는 층 그림자, 오른쪽 위 40px 원형 닫기. 긴 폼(회원가입·약관)은 제목 / 스크롤 본문 / 고정 발(오류 + 제출 버튼)로 나뉘고 사이에 `line` 구분선.
- **열기 (FLIP):** 누른 버튼의 사각형에서 출발해 화면 가운데로 변형(`--morph` 300ms, `cubic-bezier(0.22, 1, 0.36, 1)`). 변형 중에는 속 내용을 숨겼다가(180ms 페이드) 다 펼친 뒤 보인다. 동시에 스크림이 흐려진다.
- **닫기:** 원래 버튼으로 되돌아가며 줄어든다(`--collapse` 250ms, `cubic-bezier(0.4, 0, 1, 1)` + ease-in 페이드).
- **화면 진입:** 단계가 바뀔 때 섹션이 8px 아래에서 올라오며 나타난다(320ms, `--ease`).

### Named Rules
**The Return-To-Origin Rule.** 떠오르는 층은 누른 자리에서 나와 그 자리로 돌아간다. 모달은 버튼에서, 시트는 배너에서.

**The Reduced-Motion Rule.** `prefers-reduced-motion: reduce`이면 `--morph`·`--collapse`를 0ms로 하고 모든 애니메이션·트랜지션을 끈다. JS도 같은 조건에서 0ms를 읽는다.

## Do's and Don'ts

### Do:
- **Do** 색·모서리·움직임은 `.ehs` 변수(`--accent`, `--r`, `--morph` 등)로만 쓴다.
- **Do** 한 화면에 결정 하나를 둔다. 파랑 채움 버튼은 하나.
- **Do** 바닥 카드는 1px `line` 테두리로, 떠 있는 층만 그림자로 구분한다.
- **Do** 터치 대상을 크게 둔다(버튼 52px, 입력 48px, 모바일 칩 40px·삭제 44px).
- **Do** 사용자 값은 `textContent`로 넣고, 비밀번호 칸은 제출 직후 비운다.
- **Do** 지우기처럼 되돌릴 수 없는 동작은 2단계로 확인하고 빨강은 그 자리에만 쓴다.
- **Do** Streamlit 작업 화면을 옮길 때는 이 토큰(특히 `accent` 파랑)으로 맞춘다.

### Don't:
- **Don't** 배너·슬로건·아이콘 타일이 가득한 지자체 포털 첫 화면을 만들지 않는다.
- **Don't** 바닥 카드에 그림자를 넣지 않는다.
- **Don't** 파랑 외의 두 번째 강조 색을 들이지 않는다.
- **Don't** 로드하지 않는 웹폰트(예: Pretendard)를 글꼴 스택 앞에 두지 않는다.
- **Don't** 제목 위에 작은 머리말(키커·아이브로)을 얹지 않는다.
