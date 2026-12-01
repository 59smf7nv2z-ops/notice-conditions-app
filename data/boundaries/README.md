# 법정동 경계(경량 정적 GeoJSON)

- 출처: 국토교통부 브이월드 2D데이터 API(`LT_C_ADSIGG_INFO`, `LT_C_ADEMD_INFO`).
  공공데이터포털 이용허락범위 '공공저작물 출처표시(공공누리 제1유형)' — 2026-12-01 확인. 지도에 출처를 표기한다.
- 만드는 법: `.venv/bin/python scripts/build_boundaries.py --sgg 11110 …` 또는 `--all-with-data`
  (`--dry-run`이면 크기만 보고). 약 10m 단순화, 좌표 소수 5자리, 속성은 `level`·`code`·`name`.
- 크기 한도: 파일당 약 100KB(넘으면 허용 오차를 1.5배씩 키움, 최대 80m), 전체 15MiB(`tests/test_boundaries_static.py`가 확인). 50m×50m보다 작은 섬·구멍은 버린다(조각마다 가장 큰 것은 남김).
- 파일이 없는 지역은 앱이 실행 중에 받아 세션에만 둔다.
