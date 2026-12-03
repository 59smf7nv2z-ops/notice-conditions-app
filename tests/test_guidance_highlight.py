"""원문 근거가 있는 조건 칸 하이라이트(공고문 업로드 검수 화면)."""

from core.conditions import BusinessType, NoticeConditions
from tests.test_app_smoke import fakes, open_home  # noqa: F401


def test_evidence_fields_highlighted(fakes):
    n = NoticeConditions(notice_id="d", sigungu_codes=["11110"], business_type=BusinessType.APPLY_INSPECTION, min_years=30,
                         max_area=200.0, evidence={"min_years": "사용승인 후 30년 이상", "use_filter": "주택"})
    at = open_home("upload")
    at.session_state["draft"] = {"origin": "upload", "notice": n, "issues": [], "classify": {"repair": False},
                                 "provider": "mock:mock", "usage": "", "region": ""}
    at.run()
    assert not at.exception
    labels = [x.label for x in at.number_input] + [x.label for x in at.text_input]
    assert any(lab.endswith("· 원문 근거 있음") and "경과연수" in lab for lab in labels)
    assert not any(lab.endswith("· 원문 근거 있음") and "연면적" in lab for lab in labels)
    assert any(lab.endswith("· 원문 근거 있음") and lab.startswith("용도") for lab in labels)
