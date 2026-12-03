# 원본 대비 변경 사항 (v5)

원본은 `notice-conditions-final.zip`(진행본)입니다. 일정 1번(로그인 화면에 회원가입)과 4번(좌측 필터 정리)만 반영했습니다. 2·3·5·6번은 손대지 않았습니다.

## 1. 로그인 · 회원가입
| 원본 | 변경 |
|---|---|
| 공용 계정 하나(`APP_ID`/`APP_PASSWORD`)로만 로그인, 로그인 뒤 관할 선택 | **회원가입 → 바로 로그인**(승인 절차 없음). 관할은 가입할 때 정함 |
| 계정 저장소 없음 | `core/accounts.py` 신설. 비밀번호는 원문이 아니라 salt를 붙인 PBKDF2-SHA256(60만 회) 해시로 저장 |
| — | 로그인하면 "환영합니다, **ID**님 (관할: …)" 표시 |
| `APP_ID`/`APP_PASSWORD` 필요 | **필요 없음**(관리자 계정 제거) |

- 가입 ID 규칙: 영문·숫자·`_ . -` 4~20자(대소문자 구분 안 함), 비밀번호 8자 이상, 최대 200명.
- 저장 위치: 기본은 `data/users.db`(SQLite, `.gitignore`로 저장소에 안 올라감). `DATABASE_URL`을 넣으면 외부 PostgreSQL(Neon 등)에 저장해 앱이 다시 시작돼도 남음. 접속 주소는 화면·로그·오류 문구에 나오지 않음.
- **주의**: Streamlit Cloud에서 `DATABASE_URL` 없이 쓰면 앱이 다시 시작될 때 가입 계정이 사라집니다.
- 삭제된 계정은 다음 동작에서 로그아웃됩니다(외부 DB는 30초 간격으로 확인).
- `requirements.txt`에 `psycopg[binary]>=3.2` 추가.

## 2. 좌측 필터(사이드바) 정리
- 사이드바를 없애고, 필터를 **필요한 화면 안으로** 옮겼습니다.
  - 읍·면·동, 공고 선택, 조건 편집기, "판정 설정"(기준일·부속·집합·시험용·조회 결과 지우기) → **지역 일괄 대조** 화면의 패널
  - 다른 화면에서는 필터가 보이지 않고, 패널에서 고른 값은 유지됨
- '다른 지역 공고 적용(시험용)' 선택지를 화면에서 뺐습니다(내부 처리는 그대로).
- 읍·면·동 선택이 다시 그려질 때 지워지던 문제를 `app/region_picker.py`에서 고침.
- 화면 문구에서 "사이드바" 표현 삭제(`tab_region.py`, `tab_hunt.py`, `tab_upload.py`, `state.py`).

## 파일별 변경
- 신규: `core/accounts.py`, `tests/test_accounts_store.py`, `.streamlit/secrets.toml.example`, 이 문서
- 수정: `app/main.py`, `app/officer.py`, `app/sidebar.py`, `app/region_picker.py`, `app/state.py`, `app/tab_hunt.py`, `app/tab_region.py`, `app/tab_upload.py`, `app/home.py`(계정 관리 화면 제거), `requirements.txt`, `.env.example`, `.gitignore`(`data/*.db`), `README.md`, `PRODUCT.md`, `tests/conftest.py`, `tests/test_officer.py`, `tests/test_app_smoke.py`

## 시험
- 원본 321개 → 330개 통과(4개 건너뜀: PostgreSQL 전용, 시험용 DB 주소가 있을 때만 실행). 시험용 PostgreSQL을 연결했을 때 333개 통과.
- **확인하지 못한 것**: 실제 VWorld 키로 지도 동작, Windows 실행, Neon 실제 접속.

## 아직 안 한 일정
2번(두 번째 탭 단순화, 지도·대조표 한 페이지) · 3번(지도 완성) · 5번(이전 단계 복귀 시 세션 유지) · 6번(최종 통합, 중복 폴더 `notice-conditions-upload` 정리)
