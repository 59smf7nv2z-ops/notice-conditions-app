"""하루 사용량 카운터와 한도.

- 누가 쓰는지는 실행마다 set_subject('account:{id}' | 'guest:{uid}')로 정한다(ContextVar라 Streamlit 세션 스레드마다 따로).
  subject가 없으면(테스트·명령줄 스크립트) 아무것도 세지 않는다.
- 외부 호출 지점이 한 줄씩 센다: 대장 API 요청(building_api), 네이버·보조금 포털 요청(search_api), LLM 호출(llm_call)과 토큰(llm_tokens).
- 한도(환경변수, 0 = 무제한):
  GUEST_DAILY_LIMIT        게스트의 building_api + search_api + llm_call 합계
  ACCOUNT_DAILY_API_LIMIT  계정의 같은 합계
  ACCOUNT_DAILY_LLM_TOKENS 계정의 llm_tokens(LLM 호출 전에만 확인)
"""

from __future__ import annotations

import logging
import os
from contextvars import ContextVar

from core.store import db

KINDS = ("building_api", "search_api", "geocode_api", "llm_call", "llm_tokens")
CALL_KINDS = ("building_api", "search_api", "geocode_api", "llm_call")
log = logging.getLogger(__name__)
_subject: ContextVar[str | None] = ContextVar("usage_subject", default=None)


class LimitExceeded(RuntimeError):
    """화면에 그대로 보여 줄 한국어 메시지."""


def set_subject(subject: str | None) -> None:
    _subject.set(subject)


def subject() -> str | None:
    return _subject.get()


def record(kind: str, amount: int = 1) -> None:
    if kind not in KINDS:
        raise ValueError(f"알 수 없는 사용량 종류: {kind}")
    who = _subject.get()
    if not who or amount <= 0:
        return
    try:
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO usage_daily (subject, day, kind, amount) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (subject, day, kind) DO UPDATE SET amount = usage_daily.amount + excluded.amount",  # PostgreSQL은 표 이름 한정이 필요
                (who, db.today(), kind, amount),
            )
    except db.Error:  # 사용량 기록 때문에 조회·추출이 멈추지 않게
        log.warning("사용량을 기록하지 못했습니다(%s)", kind, exc_info=True)


def today_total(subject: str, kinds: tuple[str, ...]) -> int:
    marks = ",".join("?" * len(kinds))
    with db.connect() as conn:
        row = conn.execute(
            f"SELECT COALESCE(SUM(amount), 0) FROM usage_daily WHERE subject = ? AND day = ? AND kind IN ({marks})",
            (subject, db.today(), *kinds),
        ).fetchone()
    return int(row[0])


def _limit(name: str) -> int:
    try:
        return max(0, int(os.environ.get(name) or 0))
    except ValueError:
        return 0  # 잘못 쓴 값은 무제한으로(막히는 쪽보다 안전)


def guard(kind: str) -> None:
    """한도를 넘었으면 LimitExceeded. 외부 호출을 시작하기 전에 부른다."""
    who = _subject.get()
    if not who:
        return
    if who.startswith("guest:"):
        lim = _limit("GUEST_DAILY_LIMIT")
        if lim and today_total(who, CALL_KINDS) >= lim:
            raise LimitExceeded(f"오늘 게스트 사용 한도({lim:,}회)를 다 썼습니다. 내일 다시 이용하거나 회원가입 후 로그인해 주세요.")
        return
    lim = _limit("ACCOUNT_DAILY_API_LIMIT")
    if lim and today_total(who, CALL_KINDS) >= lim:
        raise LimitExceeded(f"오늘 외부 조회 한도({lim:,}회)를 다 썼습니다. 내일 다시 이용해 주세요.")
    tokens = _limit("ACCOUNT_DAILY_LLM_TOKENS")
    if kind.startswith("llm") and tokens and today_total(who, ("llm_tokens",)) >= tokens:
        raise LimitExceeded(f"오늘 AI 사용 한도({tokens:,} 토큰)를 다 썼습니다. 내일 다시 이용해 주세요.")
