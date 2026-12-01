"""보조금통합포털 지방보조사업 검색(포털 응답 모킹). 외부 호출 없음."""

import json
from datetime import date
from urllib.parse import parse_qs

import pytest
import requests
import responses

from core import notice_hunter as nh
from core.llm.mock import MockProvider

TODAY = date(2026, 11, 30)
LIST = f"{nh.BOJO}/loadBsnsDetailLab.do"
DETAIL = f"{nh.BOJO}/ca/retrieveLabDtlbzDetailAjax.do"


def item(year, sido, code, bid, title):
    args = f"'{year}','{sido}','{code}','{bid}', this"
    return (f'<li><span class="tag biz purple">지방</span><div class="tit"><a onclick="f_labDtlbzPopup({args});">{title}</a></div>'
            f'<button onclick="f_labDtlbzPopup({args});">사업정보</button></li>')


DETAILS = {
    "A1": {"labSfrndNm": "종로구", "manageBsnsNm": "소규모 노후 건축물 안전점검", "sportCndCn": "사용승인 30년 이상 연면적 660m2 이하",
           "sportCn": "관내 소규모 노후 건축물 소유자", "bsnsCn": "직권 안전점검<br>428개동"},
    "B1": {"labSfrndNm": "마포구", "manageBsnsNm": "2026년 소규모 노후건축물 안전점검", "sportCndCn": "", "sportCn": "", "bsnsCn": ""},
    "C1": {"labSfrndNm": "종로구", "manageBsnsNm": "건축사 민원상담", "sportCndCn": "", "sportCn": "", "bsnsCn": ""},
    "6290000202440077": {"wdrLcgvNm": "전남광주통합특별시", "labSfrndNm": "전남광주통합특별시", "manageBsnsNm": "소규모노후건축물안전점검지원 (광주)",
                         "sportCndCn": "건축물 사용승인 후 40년이 경과하고 200제곱미터 미만 주택 및 근린생활시설 지원 대상",
                         "sportCn": "소규모 노후 건축물 소유 시민", "bsnsCn": "소규모 노후 건축물의 구조,화재 안전점검"},
}


def detail(request):
    q = {k: v[0] for k, v in parse_qs(request.body).items()}
    d = {"bsnsyear": q["bsnsyear"], "wdrLcgvCode": q["wdrLcgvCode"], "wdrLcgvNm": "서울특별시",
         "labSfrndCode": q["labSfrndCode"], "manageBsnsId": q["manageBsnsId"],
         "bsnsBeginDe": "2026.01.01.", "bsnsEndDe": "2030.12.31.", "bsnsPurpsCn": "",
         "totBsnsAmount": "0", "frstRegistDt": "2026.06.10."} | DETAILS[q["manageBsnsId"]]
    return 200, {}, json.dumps({"data": d})


@pytest.fixture
def portal():
    nh._bojo_names.clear()
    with responses.RequestsMock() as rs:
        rs.post(LIST, body=item(2026, "6110000", "3000000", "A1", "소규모 노후 건축물 안전점검")
                + item(2026, "6110000", "3130000", "B1", "2026년 소규모 노후건축물 안전점검")
                + item(2026, "6110000", "3000000", "C1", "건축사 민원상담"))
        rs.add_callback(responses.POST, DETAIL, callback=detail)
        yield rs


def test_keeps_only_this_district_and_relevant(portal):
    cands = nh.bojo_candidates("11110", TODAY)  # 서울특별시 종로구
    assert [c.title for c in cands] == ["소규모 노후 건축물 안전점검"]  # 마포구 사업, 점검 아닌 사업은 뺀다
    c = cands[0]
    assert c.kind == "bojo" and c.year == 2026 and c.date == "2026-06-10" and c.score >= nh.AUTO_MIN_SCORE
    assert "manageBsnsId=A1" in c.url and c.url.startswith(f"{nh.BOJO}/bojo.do?popShareUrl=")
    assert "지원조건: 사용승인 30년 이상 연면적 660m2 이하" in c.body and "자치단체: 서울특별시 종로구" in c.body
    assert "<br>" not in c.body and "공고문이 아님" in c.body
    sent = parse_qs(portal.calls[0].request.body)
    assert sent["selSido"] == ["6110000"] and sent["selectYear"] == ["2026"]


def test_known_other_district_skips_detail_call(portal):
    nh.bojo_candidates("11110", TODAY)
    n = len(portal.calls)
    nh.bojo_candidates("11110", TODAY)
    assert len(portal.calls) - n == n - 1  # 두 번째는 마포구(3130000) 상세를 다시 열지 않는다


def test_extract_uses_body_without_fetching(portal):
    c = nh.bojo_candidates("11110", TODAY)[0]
    n = len(portal.calls)
    r = nh.process_source(c, MockProvider())
    assert r.page.text == c.body and len(portal.calls) == n  # 주소를 열지 않는다


def test_unknown_sido_makes_no_call():
    assert nh.bojo_candidates("없는 지역", TODAY) == []


def test_hunt_survives_portal_outage(monkeypatch):
    monkeypatch.setattr(nh, "load_notices", lambda: [])
    monkeypatch.setattr(nh, "search_candidates", lambda *a, **k: ([], 0))

    def down(*a, **k):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(nh, "bojo_candidates", down)
    r = nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    assert r.stage == "none" and "보조금통합포털 검색에 실패" in r.message and "조례 기준" in r.message


def test_hunt_lists_portal_candidates_without_naver_keys(monkeypatch):
    monkeypatch.setattr(nh, "load_notices", lambda: [])
    monkeypatch.setattr(nh, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("NAVER_CLIENT_ID", raising=False)
    c = nh.Candidate("소규모 노후 건축물 안전점검", f"{nh.BOJO}/bojo.do?x", "www.bojo.go.kr", "", "bojo", score=5, year=2026, body="x")
    monkeypatch.setattr(nh, "bojo_candidates", lambda *a, **k: [c])
    r = nh.hunt("11110", "서울특별시 종로구", TODAY, has_ordinance=True)
    assert r.stage == "search" and r.candidates == [c] and "네이버 검색을 쓸 수 없습니다" in r.message


class Provider:
    """보조사업 작업 지시를 받았는지 기록하고, 직권 점검으로 분류한 결과를 돌려준다."""

    name, model = "fake", "fake"

    def __init__(self):
        self.tasks = []

    def generate_json(self, system, parts, schema):
        from core.llm.base import Usage
        from core.llm.mock import sample_extract

        self.tasks.append(parts[-1].text)
        data = sample_extract().model_dump() | {"year": {"value": "2025", "evidence": None}, "notice_date": {"value": "2025-08-27", "evidence": None},
                                                 "local_gov": {"value": "서울특별시", "evidence": "서울특별시"}}
        return schema(business_type="EX_OFFICIO_INSPECTION", business_evidence=None, has_repair_section=False, **data), Usage("fake", "fake")


def test_portal_record_extracts_even_if_ex_officio(portal):
    from core.conditions import BusinessType
    from core.llm import prompts

    c = nh.bojo_candidates("11110", TODAY)[0]
    p = Provider()
    r = nh.process_source(c, p, "11110")
    assert p.tasks == [prompts.BOJO_TASK] and r.status == "used"
    n, issues = r.extract.notice, r.extract.issues
    assert n.business_type == BusinessType.APPLY_INSPECTION  # 판정할 수 있게 신청형으로 둔다
    assert n.year == "2026" and n.notice_date is None  # AI가 읽은 연도·공고일이 아니라 사업연도
    assert n.sigungu_codes == ["11110"]  # AI가 읽은 '서울특별시'(25개 구)가 아니라 포털의 자치단체(종로구)
    assert "공고문 아님" in issues[0] and "직권 점검" in issues[1]


def test_web_candidate_still_needs_apply_type():
    c = nh.Candidate("안전점검 결과", "https://x.example.go.kr/1", "x.example.go.kr", "", "web",
                     body="소규모 노후건축물 안전점검 " * 20)
    r = nh.process_source(c, Provider())
    assert r.status == "other_type" and r.extract is None


def test_merged_province_program_stays_in_its_old_area():
    """전남광주통합특별시 본청의 '(광주)' 사업은 사업 ID(옛 광주광역시 6290000)로 광주 5개 구에만 건다."""
    nh._bojo_names.clear()
    with responses.RequestsMock() as rs:
        rs.post(LIST, body=item(2026, "6130000", "6130000", "6290000202440077", "소규모노후건축물안전점검지원 (광주)"))
        rs.add_callback(responses.POST, DETAIL, callback=detail)
        (c,) = nh.bojo_candidates("12210", TODAY)  # 광주 동구
        assert c.region_codes == ["12210", "12240", "12270", "12300", "12330"] and c.score >= nh.AUTO_MIN_SCORE
        assert nh.bojo_candidates("12110", TODAY) == []  # 목포시


def test_transient_errors_are_retried(monkeypatch):
    """503·'시스템오류' 화면·연결 끊김은 잠시 뒤 다시 시도해 결과를 받는다."""
    monkeypatch.setattr(nh.time, "sleep", lambda s: None)
    nh._bojo_names.clear()
    with responses.RequestsMock() as rs:
        rs.post(LIST, status=503)
        rs.post(LIST, body="<html><title>시스템오류</title>서비스 처리 중 오류가 발생했습니다.</html>")
        rs.post(LIST, body=item(2026, "6110000", "3000000", "A1", "소규모 노후 건축물 안전점검"))
        rs.post(DETAIL, body=requests.ConnectionError("reset"))
        rs.add_callback(responses.POST, DETAIL, callback=detail)
        cands = nh.bojo_candidates("11110", TODAY)
    assert [c.title for c in cands] == ["소규모 노후 건축물 안전점검"]


def test_persistent_outage_names_the_reason(monkeypatch):
    monkeypatch.setattr(nh.time, "sleep", lambda s: None)
    nh._bojo_names.clear()
    with responses.RequestsMock() as rs:
        rs.post(LIST, body=requests.ReadTimeout("slow"))
        with pytest.raises(nh.HunterError, match="응답 시간 초과"):
            nh.bojo_candidates("11110", TODAY)
        assert len(rs.calls) == nh.BOJO_TRIES
