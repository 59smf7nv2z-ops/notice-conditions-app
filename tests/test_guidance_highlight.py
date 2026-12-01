"""추출·연결 실패 안내(원문 열기 / 공고 파일 올리기로 가기)와 원문 근거가 있는 칸 하이라이트."""

from core import notice_hunter as nh
from core.conditions import BusinessType, NoticeConditions
from tests.test_app_smoke import fakes, open_home  # noqa: F401


def _failed_hunt():
    cand = nh.Candidate("2026년 종로구 노후 건축물 안전점검 신청", "https://www.jongno.go.kr/1", "www.jongno.go.kr", "", "web",
                        score=9, year=2026)
    src = nh.SourceResult(cand, status="skipped", reason="페이지를 가져오지 못했습니다(HTTP 403).")
    return nh.HuntResult("search", candidates=[cand], message="검색 후보 1건.", auto=nh.AutoExtract(sources=[src]))


def test_failed_source_shows_guidance(fakes, monkeypatch):
    monkeypatch.setattr(nh, "hunt", lambda *a, **k: _failed_hunt())
    at = open_home()
    at.session_state["region"] = {"sgg": "11110", "all": True, "dongs": [], "v": 9}
    at.run()
    at.button(key="home-search").click().run()
    text = " ".join(m.value for m in at.markdown) + " ".join(x.value for x in at.info) + " ".join(c.value for c in at.caption)
    assert "원문 사이트에서 직접 확인" in text and "공고 파일을 내려받아" in text
    at.button(key="home-go-upload").click().run()
    assert not at.exception and at.session_state["home_mode"] == "upload"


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
