"""하루 사용량 카운터와 한도(core/store/usage.py), 외부 호출 지점의 기록."""

import pytest
import requests
import responses

from core import building_api
from core.llm import usage_log
from core.llm.base import Usage
from core.store import db, usage


@pytest.fixture(autouse=True)
def _db(monkeypatch):
    db.migrate()
    for k in ("GUEST_DAILY_LIMIT", "ACCOUNT_DAILY_API_LIMIT", "ACCOUNT_DAILY_LLM_TOKENS"):
        monkeypatch.delenv(k, raising=False)
    usage.set_subject(None)
    yield
    usage.set_subject(None)


def test_record_accumulates_per_day_and_kind(monkeypatch):
    usage.set_subject("account:1")
    for _ in range(3):
        usage.record("building_api")
    usage.record("llm_tokens", 120)
    assert usage.today_total("account:1", ("building_api",)) == 3
    assert usage.today_total("account:1", ("llm_tokens",)) == 120
    assert usage.today_total("account:1", usage.CALL_KINDS) == 3
    monkeypatch.setattr(db, "today", lambda: "2099-01-01")
    assert usage.today_total("account:1", ("building_api",)) == 0


def test_no_subject_is_noop():
    usage.record("building_api")
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM usage_daily").fetchone()[0] == 0


def test_unknown_kind_rejected():
    usage.set_subject("account:1")
    with pytest.raises(ValueError):
        usage.record("nope")


def test_guard_unlimited_by_default():
    usage.set_subject("guest:x")
    for _ in range(50):
        usage.record("search_api")
    usage.guard("search_api")  # 한도 0 = 무제한


def test_guard_blocks_guest_when_limit_set(monkeypatch):
    monkeypatch.setenv("GUEST_DAILY_LIMIT", "2")
    usage.set_subject("guest:x")
    usage.record("building_api")
    usage.guard("building_api")
    usage.record("search_api")
    with pytest.raises(usage.LimitExceeded, match="게스트"):
        usage.guard("building_api")
    usage.set_subject("account:7")  # 계정은 게스트 한도와 무관
    usage.record("building_api", 5)
    usage.guard("building_api")


def test_account_limits(monkeypatch):
    monkeypatch.setenv("ACCOUNT_DAILY_API_LIMIT", "3")
    monkeypatch.setenv("ACCOUNT_DAILY_LLM_TOKENS", "100")
    usage.set_subject("account:1")
    usage.record("llm_tokens", 100)
    usage.guard("building_api")  # 토큰 한도는 LLM 호출에만
    with pytest.raises(usage.LimitExceeded, match="토큰"):
        usage.guard("llm_call")
    usage.record("building_api", 3)
    with pytest.raises(usage.LimitExceeded):
        usage.guard("search_api")


def test_bad_limit_value_means_unlimited(monkeypatch):
    monkeypatch.setenv("GUEST_DAILY_LIMIT", "abc")
    usage.set_subject("guest:x")
    usage.record("building_api", 10)
    usage.guard("building_api")


@responses.activate
def test_registry_fetch_counts_each_http_call(monkeypatch):
    usage.set_subject("account:2")
    body = {"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."},
                         "body": {"items": {"item": []}, "numOfRows": 10, "pageNo": 1, "totalCount": 0}}}
    responses.get(f"{building_api.BASE_URL}/{building_api.OPERATION}", json=body)
    responses.get(f"{building_api.BASE_URL}/{building_api.OPERATION}", json=body)
    s = requests.Session()
    building_api.fetch_page(s, "11110", "10100", 1, key="TEST")
    building_api.fetch_page(s, "11110", "10100", 2, key="TEST")
    assert usage.today_total("account:2", ("building_api",)) == 2


def test_llm_usage_log_counts_calls_and_tokens():
    usage.set_subject("account:3")
    usage_log.record(Usage("claude", "m", input_tokens=100, output_tokens=20, cache_read_tokens=30), "extract", "0" * 16)
    assert usage.today_total("account:3", ("llm_call",)) == 1
    assert usage.today_total("account:3", ("llm_tokens",)) == 150


def test_parallel_registry_pages_are_counted(monkeypatch):
    """페이지를 병렬 스레드로 받아도 지금 사용자 몫으로 센다."""
    usage.set_subject("account:9")
    calls = []

    def fake_page(session, sgg, bjd, page, rows=100, key=None, extra=None):
        usage.record("building_api")
        calls.append(page)
        return ([], 250) if page == 1 else ([], 250)

    monkeypatch.setattr(building_api, "fetch_page", fake_page)
    monkeypatch.setattr(building_api, "api_key", lambda: "TEST")
    building_api.fetch_dong("11110", "10100", concurrency=3)
    assert sorted(calls) == [1, 2, 3] and usage.today_total("account:9", ("building_api",)) == 3
