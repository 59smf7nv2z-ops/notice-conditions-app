"""계정별 저장(core/store/saved.py): 공고·건물 목록·틀. 다른 계정의 행은 읽거나 지울 수 없다."""

import pytest

from core.conditions import BusinessType, NoticeConditions
from core.store import accounts, db, saved, terms

ALL = {k: t.version for k, t in terms.TERMS.items()}


@pytest.fixture
def two():
    return accounts.create_account("alice", "pw123456", ALL).id, accounts.create_account("bob1", "pw123456", ALL).id


def notice(nid: str = "n1", name: str = "소규모 노후건축물 안전점검") -> NoticeConditions:
    return NoticeConditions(notice_id=nid, program_name=name, sigungu_codes=["11110", "11140"],
                            business_type=BusinessType.APPLY_INSPECTION, min_years=30)


def test_notice_save_list_update_delete_with_file(two):
    a, _ = two
    nid = saved.save_notice(a, notice(), ("공고문.HWPX", b"PK-fake"))
    (row,) = saved.list_notices(a)
    assert row.id == nid and row.sigungu_cd == "11110" and row.title == "소규모 노후건축물 안전점검" and row.file_name == "공고문.HWPX"
    assert row.notice.min_years == 30
    assert saved.notice_file(a, nid) == ("공고문.HWPX", b"PK-fake")
    with db.connect() as conn:  # 파일 내용은 DB(saved_files)에 둔다(PostgreSQL을 쓰면 함께 남게)
        keys = [r["path"] for r in conn.execute("SELECT path FROM saved_files")]
    assert len(keys) == 1 and keys[0].endswith(".hwpx")
    saved.update_notice(a, nid, notice().model_copy(update={"min_years": 40, "program_name": "바뀐 이름"}))
    (row,) = saved.list_notices(a)
    assert row.notice.min_years == 40 and row.title == "바뀐 이름" and row.updated_at >= row.created_at
    saved.delete_notice(a, nid)
    assert saved.list_notices(a) == []
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM saved_files").fetchone()[0] == 0


def test_shared_file_kept_until_last_row(two):
    a, _ = two
    one = saved.save_notice(a, notice("n1"), ("a.pdf", b"same"))
    saved.save_notice(a, notice("n2"), ("b.pdf", b"same"))  # 같은 내용 → 같은 파일
    saved.delete_notice(a, one)
    (left,) = saved.list_notices(a)
    assert saved.notice_file(a, left.id) == ("b.pdf", b"same")


def test_other_account_cannot_read_or_delete(two):
    a, b = two
    nid = saved.save_notice(a, notice(), ("x.pdf", b"data"))
    saved.delete_notice(b, nid)
    assert len(saved.list_notices(a)) == 1 and saved.list_notices(b) == []
    assert saved.notice_file(b, nid) is None
    with pytest.raises(LookupError):
        saved.update_notice(b, nid, notice())


def test_building_lists(two):
    a, b = two
    lid = saved.save_building_list(a, "11110", "청운동 1차", "ordinance", None, ["10100"], ["p1", "p2"])
    (row,) = saved.list_building_lists(a)
    assert (row.id, row.label, row.basis, row.bjdong_cds, row.pks) == (lid, "청운동 1차", "ordinance", ["10100"], ["p1", "p2"])
    with pytest.raises(ValueError):
        saved.save_building_list(a, "11110", "x", "guess", None, [], [])
    saved.delete_building_list(b, lid)
    assert len(saved.list_building_lists(a)) == 1
    saved.delete_building_list(a, lid)
    assert saved.list_building_lists(a) == []


def test_template_same_name_overwrites(two):
    a, _ = two
    first = saved.save_template(a, "letter", "어르신용", "{주소} 안내", {"tone": "elder"})
    again = saved.save_template(a, "letter", "어르신용", "{주소} 새 안내")
    saved.save_template(a, "report", "월간 보고", "구조")
    (row,) = saved.list_templates(a, "letter")
    assert again == first and row.body == "{주소} 새 안내" and row.meta == {}
    assert [t.name for t in saved.list_templates(a, "report")] == ["월간 보고"]
    with pytest.raises(ValueError):
        saved.save_template(a, "memo", "x", "y")
    saved.delete_template(a, first)
    assert saved.list_templates(a, "letter") == []


def test_account_delete_cascades(two):
    a, _ = two
    saved.save_notice(a, notice())
    saved.save_building_list(a, "11110", "목록", "notice", "n1", ["10100"], ["p1"])
    saved.save_template(a, "letter", "틀", "본문")
    with db.connect() as conn:
        conn.execute("DELETE FROM accounts WHERE id = ?", (a,))
        counts = [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("saved_notices", "saved_building_lists", "templates", "consents")]
    assert counts == [0, 0, 0, 2]  # 남은 동의 2건은 bob1 것


def test_legacy_file_on_disk_still_readable(two):
    """saved_files 표가 생기기 전에 디스크에 저장한 공고 파일도 읽는다."""
    a, _ = two
    nid = saved.save_notice(a, notice(), ("옛.pdf", b"old"))
    with db.connect() as conn:
        (rel,) = conn.execute("SELECT file_path FROM saved_notices WHERE id = ?", (nid,)).fetchone()
        conn.execute("DELETE FROM saved_files WHERE path = ?", (rel,))
    (db.data_dir() / rel).parent.mkdir(parents=True, exist_ok=True)
    (db.data_dir() / rel).write_bytes(b"old")
    assert saved.notice_file(a, nid) == ("옛.pdf", b"old")
    saved.delete_notice(a, nid)
    assert not (db.data_dir() / rel).exists()
