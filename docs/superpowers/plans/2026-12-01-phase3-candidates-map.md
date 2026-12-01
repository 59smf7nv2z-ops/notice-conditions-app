# Phase 3 — 후보 목록·지도 통합과 네이버 지도(2단계) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 2단계를 한 화면(조회·판정 → 지도와 선택한 건물 → 후보 목록)으로 합친다. 지도는 네이버 Web Dynamic Map, 좌표는 네이버 Geocoding(BCODE 필터)을 먼저 쓴다. 키가 없으면 브이월드·Leaflet → OSM으로 폴백한다. 행정경계는 경량 정적 GeoJSON으로 덮는다. 단건 조회와 동 자동 전체 선택은 없앤다.

**Architecture:**
- 지오코딩 공급자는 `core/geocode.py` 안에서 고르고, 결과는 지금처럼 세션 dict에만 둔다.
- 지도는 두 엔진이 같은 데이터(경계 FeatureCollection, 동별 상태, 필지 핀 목록)를 받는다.
  - 네이버: components v2(`app/naver_map.py`)
  - 폴백: folium(`app/map_view.py`)
- 핀 모양·색·범례는 `app/map_style.py` 하나에서 나온다.
- 경계는 정적 파일 → 실행 중 받기 순서로 읽는다.

**Tech Stack:** NAVER Maps JS v3(`ncpKeyId`), NCP Geocoding, components v2, folium/streamlit-folium(폴백), requests/responses, Playwright.

**Spec:** 지시서 Phase 3(2단계). 전체 계획: `2026-12-01-app-upgrade-overview.md`(결정 D·E). 전제: Phase 2 완료(`2cd49ea`).

## Global Constraints

- 네이버 지도 스크립트는 `ncpClientId`가 아니라 **`ncpKeyId`**로 불러온다: `https://oapi.map.naver.com/openapi/v3/maps.js?ncpKeyId={NAVER_MAP_KEY_ID}`
- Geocoding:
  - 요청: `GET https://maps.apigw.ntruss.com/map-geocode/v2/geocode`
  - 헤더: `x-ncp-apigw-api-key-id: {NAVER_MAP_KEY_ID}`, `x-ncp-apigw-api-key: {NAVER_MAP_KEY_SECRET}`, `Accept: application/json`
  - 파라미터: `query={지번주소}`, `filter=BCODE@{법정동코드10자리}`
  - 응답 읽기: `addresses[0].x`(경도), `addresses[0].y`(위도)
- 지오코딩 결과는 DB·파일에 저장하지 않는다(세션 dict에만, 세션이 끝나면 사라짐). 로그에 주소를 남기지 않는다.
- 키·시크릿을 쓰는 곳:
  - `NAVER_MAP_KEY_SECRET`은 서버(지오코딩)에서만 쓴다.
  - 브라우저로 가는 것은 `NAVER_MAP_KEY_ID`뿐이다. 지도 JS가 원래 브라우저에서 키 ID를 쓰고, NCP '웹 서비스 URL' 등록으로 보호된다.
- 키가 없을 때의 폴백 순서:
  - 지오코딩: 브이월드
  - 지도: Leaflet + 브이월드 배경지도(키가 있을 때) → OSM
- Leaflet 폴백 줌: `zoomSnap: 0.25`, `zoomDelta: 0.5`
- 좌표는 버튼 `[지도 좌표 불러오기]`를 눌렀을 때만 부른다(자동 실행 금지).
- 경계 파일: `data/boundaries/{시군구코드}.geojson`. 단순화 약 10m, 좌표 소수 5자리, 속성은 `code`·`name`만 남긴다. 크기는 파일당 300KB 이하, 전체 15MB 이하(결정 E).
- React 라이브러리를 쓰지 않는다. 네이버 지도는 components v2의 경량 JS로 붙인다.

## 결정이 필요한 것 (추천안)

| # | 무엇 | 추천 |
|---|---|---|
| P3-A | **경계 데이터 출처·라이선스.** 지금 `core/boundaries.py`는 "브이월드 경계 데이터는 약관에서 저장 허용이 확인될 때까지 파일로 저장하지 않는다"는 원칙이다 | Task 3 첫 단계에서 약관을 확인해 보고드린다. 확인할 것: 브이월드 2D 데이터 API 저장 허용 여부, 공공데이터포털·브이월드 '법정구역정보(읍면동)' 파일의 공공누리 유형. 승인을 받은 뒤 파일을 만든다. 승인 전에는 지금처럼 실행 중에 받아 세션에만 둔다 |
| P3-B | Leaflet 폴백 배경지도 | 브이월드 WMTS 타일은 2D 지도 서비스 키가 필요하다(지금 `.env`의 지오코더·데이터 키로 되는지는 모름). `VWORLD_MAP_KEY`가 있으면 브이월드, 없으면 OSM으로 한다. 새 키 발급은 직접 하신다 |
| P3-C | 핀이 수천 개일 때 | 낮은 줌(< 16)에서는 법정동별 개수 거품 하나로, 16 이상에서는 필지 핀으로 그린다. 별도 클러스터 라이브러리는 쓰지 않는다 |
| P3-D | 네이버가 못 찾은 주소 | 같은 필지를 브이월드로 한 번 더 찾는다(브이월드 키가 있을 때). 호출 수는 공급자별로 보여 준다 |
| P3-E | 단건 조회를 없앤 뒤의 `data/building_cache.db`(실제 주소가 쌓인 로컬 파일, git 미추적) | 코드에서 기능을 지운 뒤, 파일 삭제는 따로 여쭙고 지운다 |
| P3-F | 동 자동 전체 선택을 없애면, 공고 적용·저장 공고 불러오기·다시 검색 뒤 동이 비어 있다 | 지시서대로 사용자가 직접 고른다. 화면에 "읍·면·동을 고르세요"와 '읍·면·동 전체' 체크를 바로 보인다 |
| P3-G | 네이버 지도 E2E | NCP '웹 서비스 URL'에 `http://localhost:8501`과 E2E용 `http://localhost:8765`를 등록해 주셔야 한다. E2E 서버는 `E2E_PORT=8765`로 고정해 띄운다. 등록 전에는 네이버 E2E를 건너뛰고 폴백 경로만 확인한다 |

## Review Focus

- **같은 지번이 여러 동에 있을 때:** 같은 이름의 법정동 지번(예: '1번지'가 여러 동에 있음)이 다른 동 좌표로 찍히면 안 된다. BCODE 필터가 반드시 붙었는지 테스트한다(Task 2).
- **네이버 인증 실패:** 키 ID는 맞지만 URL이 등록되지 않은 경우다. 빈 회색 지도로 남으면 안 되고, 안내와 함께 Leaflet 폴백으로 바뀌어야 한다(Task 5).
- **핀이 수천 개일 때:** 서울 한 구 전체(수천 필지)에서 지도가 멈추면 안 된다. 낮은 줌에서는 동 거품으로 그린다(Task 5의 성능 E2E: 핀 3,000개에서 첫 그림 2초 이내).
- **경계 파일이 없는 지역:** 정적 파일이 없는 시·군·구도 지금처럼 실행 중에 받아 그린다(Task 3).
- **동을 고르지 않고 2단계에 왔을 때:** '조회·판정'이 잠겨 있고, 무엇을 해야 하는지 보여야 한다(Task 1).

---

### Task 1: 단건 조회 삭제, 동 자동 전체 선택 제거 (결정 P3-E, P3-F)

**Files:**
- Modify:
  - `app/tab_region.py`: `_building_lookup`, `_lookup_badge`, `persist=`를 지운다
  - `app/map_view.py`: `upsert_from_title_df`를 지운다
  - `app/main.py`: 하단 안내 문구
  - `app/state.py`: docstring
  - 동 자동 전체 선택: `app/sidebar.py`(`apply_region`의 `all_dongs=True`), `app/home.py`(`_go_buildings`), `app/saved_view.py`(`_research`)
- Delete: `core/building_cache.py`, `app/cache_view.py`, `tests/test_building_cache.py`
- Test: `tests/test_app_smoke.py`(자동 전체 선택을 기대하던 단언을 바꾼다), 새 파일 `tests/test_phase3_cleanup.py`

**Interfaces:**
- Produces:
  - `sidebar.apply_region(codes, label, current)`: 지역만 고르고 동은 비운다. 안내문은 "읍·면·동을 고르세요"로 끝난다.
  - `home._go_buildings(sgg, notice_id, dongs=None)`: `dongs`가 없으면 동을 비운 채로 간다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_no_single_lookup_anywhere`: 작업 화면에 "건물 단건 조회"·"지번주소" 입력·"저장된 건물" 글자가 없다. `importlib.util.find_spec("core.building_cache") is None`.
  - `test_applying_notice_region_does_not_select_all_dongs`: 공고 지역을 적용하면 `region["all"] is False`이고 `region["dongs"] == []`다. 작업 화면에는 "읍·면·동을 하나 이상 고르세요"가 보이고 '조회·판정' 버튼이 없다.
  - `test_saved_notice_load_needs_dong_pick(member)`: 저장 공고를 불러오면 작업 화면에서 동이 비어 있다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인**(새 파일, `tests/test_app_smoke.py`, `tests/test_saved_view.py`). 지시서 기준 테스트 수가 단건 조회 테스트만큼 줄어든다. 그 수를 커밋 메시지에 적는다.
- [ ] **Step 5: 커밋.** 그다음 `data/building_cache.db` 삭제를 따로 여쭙는다.

### Task 2: 지오코딩 — 네이버 먼저(BCODE 필터), 브이월드 폴백, 세션에만 (결정 P3-D)

**Files:**
- Modify:
  - `core/geocode.py`
  - `core/store/usage.py`: `geocode_api` 종류를 더하고 `CALL_KINDS`에 넣는다
- Test: `tests/test_geocode_naver.py`

**Interfaces:**
- Produces:
  - `geocode.NAVER_GEOCODE_URL = "https://maps.apigw.ntruss.com/map-geocode/v2/geocode"`
  - `geocode.naver_keys() -> tuple[str, str] | None`: `NAVER_MAP_KEY_ID`, `NAVER_MAP_KEY_SECRET`. 둘 다 있어야 한다.
  - `geocode.geocode_naver(session, address: str, bcode10: str, keys: tuple[str, str]) -> tuple[float, float] | None`
    - 돌려주는 값: `(lat, lng)` = (`float(addresses[0].y)`, `float(addresses[0].x)`). `addresses`가 비면 None.
    - 401/403 → `GeocodeAuthError`. 메시지에 키를 넣지 않는다.
    - 429/5xx·시간 초과 → 다시 시도(기존 `RETRY_WAIT`, `MAX_ATTEMPTS`).
  - `geocode.bcode_of(row) -> str`: `sigunguCd + bjdongCd`(10자리). 형식이 틀리면 `""`이고, 그러면 필터 없이 부르지 않고 그 필지는 브이월드로 넘긴다.
  - `geocode.provider() -> str`: `"naver"`(키 있음) | `"vworld"` | `"none"`
  - `geocode.geocode_buildings(..., provider: str | None = None)`: 공급자를 하나 고른 뒤 필지마다 네이버 → (못 찾으면) 브이월드 순으로 찾는다.
    - `GeocodeResult`에 `calls_by: dict[str, int]`를 더한다.
    - 캐시는 지금처럼 호출 측의 세션 dict다(지오코딩 결과의 영구 저장 금지).
  - 호출 한 번마다 `usage.record("geocode_api")`.

- [ ] **Step 1: 실패하는 테스트 작성**(`responses`)
  - `test_naver_request_shape`: 보낸 요청을 확인한다.
    - URL이 `NAVER_GEOCODE_URL`이다
    - 헤더가 `x-ncp-apigw-api-key-id`, `x-ncp-apigw-api-key`, `Accept: application/json` 셋이다
    - `params["filter"] == "BCODE@1111010100"`이고 `params["query"]`가 지번주소다
  - `test_naver_parses_first_address`: `{"addresses": [{"x": "126.97", "y": "37.58"}]}`이면 `(37.58, 126.97)`.
  - `test_naver_empty_falls_back_to_vworld`: 네이버가 `addresses: []`, 브이월드가 OK면 좌표가 나오고 `calls_by == {"naver": 1, "vworld": 1}`.
  - `test_no_naver_keys_uses_vworld_only`: 네이버 키가 없으면 네이버 URL을 부르지 않는다.
  - `test_auth_error_message_has_no_key`: 401이면 `GeocodeAuthError`이고 메시지에 키 값이 없다.
  - `test_results_not_persisted`: 지오코딩 뒤 `api_cache` 표·`APP_CACHE_DIR`에 아무것도 없다.
  - `test_geocode_calls_counted`: 사용량 `geocode_api`가 호출 수와 같다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인**(새 파일과 기존 `tests/test_geocode.py`).
- [ ] **Step 5: 커밋.**

### Task 3: 법정동 경계 — 출처·라이선스 확인 뒤 경량 정적 GeoJSON (결정 E, P3-A)

**Files:**
- Create:
  - `scripts/build_boundaries.py`
  - `data/boundaries/README.md`(출처·라이선스·만든 날짜·단순화 값)
  - `data/boundaries/{코드}.geojson`
- Modify:
  - `core/boundaries.py`: `simplify`, `static_layer`. `emd_boundaries`·`sigungu_boundary`가 정적 파일을 먼저 읽는다.
- Test: `tests/test_boundaries_static.py`

**Interfaces:**
- Produces:
  - `boundaries.simplify(fc: dict, tolerance_m: float = 10.0, digits: int = 5) -> dict`: 더글라스-포이커(위도 보정 미터 환산). 링이 4점 미만으로 줄면 원래 링을 둔다(다각형이 사라지지 않게).
  - `boundaries.static_layer(sigungu_cd: str) -> dict | None`: 파일이 있으면 `{"sigungu": FC, "emd": FC}`.
  - `emd_boundaries(sgg, cache=...)`와 `sigungu_boundary(...)`: 정적 파일 → (없으면) 기존 API·세션 캐시 순서. 반환 모양은 지금과 같다(`emd_cd`, `full_nm` 속성. 정적 파일의 `code`·`name`에서 만든다).
  - `scripts/build_boundaries.py --sgg 11110 11140 …`, `--all-with-data`(조례·공고가 있는 시·군·구): 받기 → 단순화 → 저장, 그리고 크기를 보고한다.

- [ ] **Step 0: 출처·라이선스 확인(결정 P3-A).** 아래 두 가지를 확인해 링크와 함께 보고하고, 어느 쪽으로 만들지 승인을 받는다.
  - 브이월드 이용약관·2D 데이터 API의 저장·재배포 조건
  - 공공데이터포털·브이월드 '법정구역정보(읍면동)'의 공공누리 유형

  승인 전에는 Step 1~4(코드와 테스트)만 진행하고, 경계 파일은 만들지 않는다.
- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_simplify_keeps_shape_and_shrinks`: 1,000점 원을 단순화하면 점이 100개 미만이고, 넓이 오차가 2% 이내이며, 좌표가 소수 5자리다.
  - `test_simplify_never_drops_rings`: 아주 작은 다각형도 링 4점 이상이 남는다.
  - `test_static_file_preferred_over_api`: `data/boundaries`를 임시 폴더로 돌리고 파일을 하나 두면, API(responses)를 부르지 않고 그 경계를 돌려준다. 파일이 없는 코드는 API를 부른다.
  - `test_boundary_files_within_budget`: `data/boundaries/*.geojson`이 각 300KB 이하, 합계 15MB 이하다. 파일이 0개면 통과한다.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.** 승인을 받으면 스크립트로 쓰는 지역부터 만들고 크기를 보고한다.
- [ ] **Step 4: 통과 확인.**
- [ ] **Step 5: 커밋.** 경계 파일은 승인을 받은 뒤 따로 커밋한다.

### Task 4: 지도 공통 모양 — SVG 상태 핀, 색, 범례

**Files:**
- Create: `app/map_style.py`
- Modify: `app/map_view.py`(`pin_icon`의 BeautifyIcon 사각형 `?` 핀을 SVG로)
- Test: `tests/test_map_style.py`

**Interfaces:**
- Produces:
  - `map_style.COLORS: dict[str, str]`, `map_style.PRIORITY: tuple[str, ...]`(지금 값을 옮겨 온다)
  - `map_style.pin_svg(status: str, size: int = 30) -> str`:
    - 물방울 핀(가로 30 × 세로 40 비율 고정, 찌그러지지 않게 `viewBox` 고정)
    - 가운데 기호: CANDIDATE ✓, NEEDS_CHECK !, ORDINANCE_ONLY ○
    - 흰 테두리 2px, `role="img"`, `aria-label`=상태 이름
  - `map_style.legend_html(basis: str) -> str`: 상태 핀 + "미조회 동" 회색, 이름은 `evaluator.status_labels(basis)`
  - `map_style.dong_fill(candidates: int, max_candidates: int, queried: bool) -> str`: 지금 `_green`을 옮긴다
  - `map_style.MapEvent(pick: str | None, dong: str | None, auth_failed: bool = False)`: frozen dataclass. 두 지도 엔진(Task 5·6)이 똑같이 돌려준다
- [ ] **Step 1~5:** 테스트 `test_pin_svg_has_fixed_viewbox_and_label`(`viewBox="0 0 30 40"`, `aria-label`, 상태별 기호·색), `test_legend_uses_basis_names`(조례 기준이면 "소규모 노후 건축물") → 실패 확인 → 구현 → 통과 → 커밋.

### Task 5: 네이버 지도 컴포넌트 (결정 P3-C)

**Files:**
- Create: `app/naver_map.py`
- Test:
  - `tests/test_naver_map.py`(Python 쪽 데이터)
  - `tests/e2e/test_phase3_naver.py`(결정 P3-G: 키와 URL 등록이 있을 때만)

**Interfaces:**
- Consumes: `map_style.*`(Task 4), 경계 FeatureCollection(Task 3), `geocode.attach_coords` 결과
- Produces:
  - `naver_map.available() -> bool`: `NAVER_MAP_KEY_ID`가 있고, 이번 세션에 인증 실패가 없었다.
  - `naver_map.render(*, key: str, sigungu: dict, emd: dict, emd_style: dict[str, dict], parcels: list[dict], dongs: list[dict], focus: str | None, bbox: list, height: int = 620) -> MapEvent`. 입력:
    - `emd_style[emd_cd] = {"fill": "#…", "queried": bool, "tip": str}`
    - `parcels = [{"key": parcel_key, "lat", "lng", "status", "label", "svg"}]`
    - `dongs = [{"emd_cd", "lat", "lng", "count"}]`: 낮은 줌용 거품
  - 돌려주는 값은 `map_style.MapEvent`(Task 4): 이번 실행에서 누른 필지·동, 인증 실패
  - JS 동작:
    - 스크립트는 문서에 한 번만 넣는다(`ncpKeyId`).
    - `bbox`가 바뀌면 `fitBounds`(구역 조회·선택 시 자동 줌), `focus`가 있으면 그 필지로 `panTo`·줌 18.
    - 경계: `map.data.addGeoJson`, 스타일은 `emd_style`. 동을 누르면 `setTriggerValue('dong', emd_cd)`, 마우스를 올리면 강조와 툴팁.
    - 줌 16 이상이면 필지 SVG 마커를 그리고 누르면 `setTriggerValue('pick', key)`. 16 미만이면 `dongs` 거품을 그리고 누르면 그 동으로 줌.
    - 범례는 오른쪽 아래 HTML 오버레이다. 네이버 축척·로고는 왼쪽 아래라 겹치지 않는다.
    - `window.navermap_authFailure`가 불리면 `setTriggerValue('auth_failed', true)`.
    - 부드러운 줌은 네이버 기본값 그대로 쓴다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_render_payload`: 컴포넌트 함수를 가로채 `data`를 확인한다.
    - `key`가 들어 있고 시크릿 값은 없다(`NAVER_MAP_KEY_SECRET` 문자열이 `json.dumps(data)`에 없음)
    - `parcels`의 `svg`가 `map_style.pin_svg` 결과다
    - `dongs`의 개수 합이 필지 수와 같다
  - `test_available_needs_key_and_no_auth_failure`
  - E2E `test_naver_map_click_and_zoom`(키와 `E2E_PORT` 등록이 있을 때만, 없으면 skip):
    - 지도가 그려진다(`naver.maps.Map` 인스턴스)
    - 동 경계를 누르면 오른쪽에 동 정보가 나온다
    - 줌 16 이상에서 핀을 누르면 '선택한 건물'이 나온다
    - 구를 바꾸면 경계 상자로 이동한다
  - E2E `test_many_pins_stay_responsive`: 가짜 필지 3,000개에서 첫 그림이 2초 이내.
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인.**
- [ ] **Step 5: 커밋.**

### Task 6: Leaflet 폴백 다듬기 (결정 P3-B)

**Files:**
- Modify: `app/map_view.py`(폴백 엔진으로만 남긴다)
- Test: `tests/test_map_fallback.py`, E2E `tests/e2e/test_phase3_fallback.py`

**Interfaces:**
- Produces:
  - `map_view.render_leaflet(ctx, ...) -> MapEvent`: Task 5와 같은 입력과 출력이라, 화면은 엔진만 바꿔 부른다.
  - 배경지도: `VWORLD_MAP_KEY`가 있으면 `https://api.vworld.kr/req/wmts/1.0.0/{key}/Base/{z}/{y}/{x}.png`(출처 표기 '브이월드'), 없으면 OpenStreetMap
  - `folium.Map(..., zoom_snap=0.25, zoom_delta=0.5)`와 `fit_bounds(bbox)`
  - 핀은 `folium.DivIcon(html=map_style.pin_svg(...), icon_size=(30, 40), icon_anchor=(15, 40))`
  - 범례는 오른쪽 아래(축척은 왼쪽 아래)

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_leaflet_options`: 만든 folium 지도 HTML에 `"zoomSnap": 0.25`, `"zoomDelta": 0.5`가 있고 `BeautifyIcon`이 없다. 범례 스타일에 `right:`가 있고 `left:`는 없다.
  - `test_tiles_choice`: `VWORLD_MAP_KEY`가 있으면 브이월드 타일, 없으면 OSM.
  - E2E `test_fallback_without_naver_keys`(서버 환경에서 네이버 키를 비움):
    - Leaflet 지도가 그려진다
    - 범례 상자와 축척 상자의 화면 사각형이 겹치지 않는다(`boundingBox` 교차 없음)
    - 휠 한 칸에 줌이 0.5 변한다
- [ ] **Step 2~5:** 실패 확인 → 구현 → 통과 → 커밋.

### Task 7: '후보 목록·지도' 한 화면, '조건별 비교' 잘림 수정

**Files:**
- Create: `app/candidates_view.py`
- Modify:
  - `app/main.py`: `SECTIONS`·`section-pick` 분할 버튼을 없애고, 2단계는 `candidates_view.render`
  - `app/tab_region.py`: `render`를 `query_block(ctx) -> RegionResult | None`과 `result_list(ctx, res)`로 나눈다
  - `app/map_view.py`: 지도 아래의 '지도 대상 건물' 표는 없애고 목록 하나로 합친다
  - `detail_panel(compact=True)`: '조건별 비교'를 줄바꿈되는 표(`st.table` 또는 2열 markdown)로
- Test: `tests/test_candidates_view.py`, E2E 한 개

**Interfaces:**
- Produces:
  - `candidates_view.render(ctx) -> None`. 위에서 아래로:
    1. `query_block`: 조회·판정, 현황
    2. `[지도 좌표 불러오기]` 버튼: 좌표가 없는 필지가 있을 때만, 공급자와 예상 호출 수 표시
    3. 왼쪽 지도(엔진 선택: `naver_map.available()`이면 네이버, 아니면 Leaflet), 오른쪽 '선택한 건물'·'선택한 동'
    4. `result_list`: 필터와 표. 행을 고르면 지도 `focus`가 바뀐다
  - 지도에서 미조회 동을 누르면 오른쪽 동 패널에 '이 동 조회·판정'이 나온다(기존 `_dong_panel` 유지). 조회한 뒤에는 그 동 경계로 줌한다.
  - 단계 표시줄 2단계 이름 "2 후보 목록·지도"는 그대로 둔다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_single_screen_no_section_switch(fakes)`: 2단계에 `section-pick`이 없다. 조회·판정 뒤 한 화면에 지도 자리(엔진 컴포넌트), '선택한 건물' 안내, 후보 표가 모두 있다.
  - `test_geocode_only_on_button(fakes, monkeypatch)`: 조회·판정 뒤 지오코딩 함수 호출이 0회이고, `[지도 좌표 불러오기]`를 눌러야 1회다.
  - `test_row_select_focuses_map(fakes)`: 표에서 행을 고르면 `map_focus`가 그 필지다.
  - E2E `test_comparison_table_not_clipped`: 핀이나 행을 골라 '선택한 건물'을 열었을 때, '조건별 비교' 표의 모든 셀이 `scrollWidth <= clientWidth + 1`이다(글자 잘림 없음).
- [ ] **Step 2~5:** 실패 확인 → 구현 → 통과 → 커밋.

### Task 8: Phase 3 검증 — 전체 테스트, E2E, UI 점검

**Files:** `README.md`(2단계 화면·지도 엔진·키·경계 데이터 출처), `.env.example`(`VWORLD_MAP_KEY`, `E2E_PORT`)

- [ ] **Step 1: 전체 테스트.**
  ```bash
  .venv/bin/python -m pytest -q
  ```
  Expected: 모두 통과(Task 1에서 줄어든 단건 조회 테스트 수는 따로 적는다).
- [ ] **Step 2: E2E.**
  ```bash
  .venv/bin/python -m pytest -m e2e tests/e2e -q
  ```
  - 네이버 테스트는 키와 URL 등록이 있을 때만 실행한다.
  - 지시서 Phase 3 항목 확인: 단건 조회 없음, 동 직접 선택, 좌표는 버튼으로만, 핀 클릭 → 선택한 건물, 동 클릭 → 조회, 경계 상자 줌, 범례·축척 겹침 없음, 조건별 비교 잘림 없음.
- [ ] **Step 3: UI 점검.** `impeccable detect app/`를 돌린다. 지도 화면을 데스크톱과 390px에서 한 장씩 캡처해 핀·범례·패널을 확인한다.
- [ ] **Step 4: 커밋**(푸시하지 않는다).
