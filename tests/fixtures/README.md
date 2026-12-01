# 테스트 견본 파일

- `report_template.hwp`(없음, 사용자 제공 대기): 상급자 보고서 틀 HWP 견본. 개인정보가 없는 실제 HWP 1개를 넣으면
  `tests/e2e/test_journey.py::test_j7b_report_hwp`가 LibreOffice 변환 → 구조 읽기 → Word 생성을 실제로 확인한다.
  없으면 그 테스트는 '견본 없음'으로 건너뛴다. (LibreOffice는 HWP를 읽기만 하고 만들지 못해 테스트가 만들 수 없다.)
