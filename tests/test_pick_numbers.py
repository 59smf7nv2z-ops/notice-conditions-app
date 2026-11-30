import pytest

from app.tab_letters import pick_numbers


def test_pick_numbers():
    assert pick_numbers("", 5) == {0, 1, 2, 3, 4}
    assert pick_numbers("1-3, 5", 5) == {0, 1, 2, 4}
    assert pick_numbers("4 ~ 2", 5) == {1, 2, 3}       # 거꾸로·띄어 써도 된다
    assert pick_numbers("2 - 3  1", 5) == {0, 1, 2}
    for bad in ("0", "6", "1-9", "가"):
        with pytest.raises(ValueError):
            pick_numbers(bad, 5)
