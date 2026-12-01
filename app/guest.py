"""게스트 식별: 서명한 브라우저 쿠키(nca_guest) + 접속 IP의 일방향 해시.

- 쿠키 값 = '{uid}.{HMAC-SHA256(APP_SECRET, uid) 앞 32자}'. 서명이 틀리면 새 uid를 만든다(위조 방지).
- 쿠키를 막은 브라우저도 쓸 수 있다: 세션 동안은 st.session_state의 uid로 이어서 센다.
- IP 원문은 저장하지 않는다(guests.ip_hash = HMAC(APP_SECRET, IP) 앞 16자).
- APP_SECRET이 없으면 실행 중에만 쓰는 임시 비밀값을 쓴다 → 서버를 다시 켜면 게스트 식별이 초기화된다.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import uuid

import streamlit as st

from core.store import db

COOKIE = "nca_guest"
MAX_AGE = 31536000  # 1년
_FALLBACK_SECRET = secrets.token_hex(32)

_WRITE_COOKIE = st.components.v2.component(
    "guest_cookie",
    js="export default function ({ data }) { if (data && data.cookie) document.cookie = data.cookie; }",
)


def _secret() -> bytes:
    return (os.environ.get("APP_SECRET") or _FALLBACK_SECRET).encode()


def sign(uid: str) -> str:
    return f"{uid}.{hmac.new(_secret(), uid.encode(), hashlib.sha256).hexdigest()[:32]}"


def verify(value: str) -> str | None:
    uid = (value or "").split(".", 1)[0]
    if not re.fullmatch(r"[0-9a-f]{32}", uid):
        return None
    return uid if hmac.compare_digest(sign(uid), value) else None


def ip_hash(ip: str) -> str:
    return hmac.new(_secret(), ip.encode(), hashlib.sha256).hexdigest()[:16]


def _text(v: object) -> str:
    return v if isinstance(v, str) else ""  # 테스트 실행기 등에서 문자열이 아닌 값이 올 수 있다


def client_ip() -> str:
    """프록시 뒤면 X-Forwarded-For의 첫 주소, 아니면 직접 접속 주소."""
    forwarded = _text(st.context.headers.get("X-Forwarded-For")).split(",")[0].strip()
    return forwarded or _text(getattr(st.context, "ip_address", None)) or "unknown"


def subject() -> str:
    """이 게스트의 사용량 주체 'guest:{uid}'. 처음 보는 게스트면 쿠키를 심고 guests 행을 만든다."""
    ss = st.session_state
    from_cookie = verify(_text(st.context.cookies.get(COOKIE)))
    uid = ss.get("guest_uid") or from_cookie or uuid.uuid4().hex
    ss["guest_uid"] = uid
    if from_cookie != uid and not ss.get("guest_cookie_written"):
        secure = "; Secure" if _text(st.context.headers.get("X-Forwarded-Proto")) == "https" else ""
        _WRITE_COOKIE(key="guest-cookie", data={"cookie": f"{COOKIE}={sign(uid)}; Max-Age={MAX_AGE}; Path=/; SameSite=Lax{secure}"})
        ss["guest_cookie_written"] = True
    if not ss.get("guest_seen"):
        now = db.now()
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO guests (guest_id, ip_hash, first_seen, last_seen) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (guest_id) DO UPDATE SET ip_hash = excluded.ip_hash, last_seen = excluded.last_seen",
                (uid, ip_hash(client_ip()), now, now),
            )
        ss["guest_seen"] = True
    return f"guest:{uid}"
