"""휠 선택기(app/wheel_picker.py): 더미 항목('고르세요') 없이 실제 선택지만 넘긴다."""

from types import SimpleNamespace

import pytest

from app import wheel_picker

DUMMY = ("고르세요", "골라 주세요")


@pytest.fixture
def seen(monkeypatch):
    calls = []

    def fake(**kw):
        calls.append(kw)
        return SimpleNamespace(pick=kw.pop("_pick", None))

    monkeypatch.setattr(wheel_picker, "_wheel", fake)
    return calls


def test_items_are_only_real_options(seen):
    got = wheel_picker.wheel("시·도", ["서울특별시", "부산광역시"], None, key="w")
    data = seen[0]["data"]
    assert [it["t"] for it in data["items"]] == ["서울특별시", "부산광역시"]
    assert not any(it["t"] in DUMMY for it in data["items"]) and data["value"] == -1 and data["hint"]
    assert got is wheel_picker.NOTHING


def test_value_index_and_pick(monkeypatch):
    monkeypatch.setattr(wheel_picker, "_wheel", lambda **kw: SimpleNamespace(pick=1))
    assert wheel_picker.wheel("시·도", ["a", "b"], "a", key="w") == "b"
    monkeypatch.setattr(wheel_picker, "_wheel", lambda **kw: SimpleNamespace(pick=-1))
    assert wheel_picker.wheel("시·도", ["a", "b"], "a", key="w") is wheel_picker.NOTHING  # 고르지 않음(더미 선택 없음)


def test_wheel_select_has_no_dummy(seen):
    import streamlit as st

    st.session_state.clear()
    wheel_picker.wheel_select(None, "층수 경계", ["LE", "LT"], key="fb")
    assert [it["t"] for it in seen[0]["data"]["items"]] == ["LE", "LT"] and seen[0]["data"]["value"] == 0
