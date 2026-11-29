"""③ 안내문."""

from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from app import template_editor
from app.state import Ctx
from core import letters
from core.evaluator import CANDIDATE, STATUS_LABEL
from core.llm import factory
from core.pipeline import RegionResult

CUSTOM = "custom"
TONE_LABELS = letters.TONES | {CUSTOM: "직접 쓰기"}
TPL_KEY = "letter-tpl"  # 직접 쓴 틀: session_state[f"{TPL_KEY}-text"]


def render(ctx: Ctx, res: RegionResult | None) -> None:
    st.caption(
        "수신자는 '{지번주소} 건축물 소유자(관리자)'로 씁니다. 소유자 성명·연락처는 이 시스템에 없으며, "
        "구청 내부 시스템에서 결합합니다."
    )
    if res is None or res.df.empty:
        st.info("'지역 일괄 대조' 화면에서 먼저 '조회·판정'을 누르세요.")
        return
    closed = letters.closed_line(ctx.notice, ctx.eval_date)
    if closed:
        st.warning(
            f"접수가 마감된 공고입니다(마감 {ctx.notice.apply_end}). 안내문은 만들 수 있으며, "
            "안내문마다 맨 위에 마감된 공고라고 적습니다."
        )
    if ctx.notice is None:
        st.info("공고가 없어 접수기간·신청방법 등은 '(공고 확인 필요)'로 표시됩니다.")
    if ctx.test_mode:
        st.warning("시험용(다른 지역 공고) 결과입니다. 실제 발송용으로 쓰지 마세요.")

    statuses = st.multiselect(
        "발송 대상", ["CANDIDATE", "NEEDS_CHECK"], default=["CANDIDATE", "NEEDS_CHECK"], format_func=STATUS_LABEL.get
    )
    targets = res.df[res.df["status"].isin(statuses)].reset_index(drop=True)
    pins: set = st.session_state.get("letter_pins", set())
    if pins and st.checkbox(f"지도에서 추가한 건물만 ({len(pins)}건)", value=True):
        targets = targets[targets["mgmBldrgstPk"].astype(str).isin(pins)].reset_index(drop=True)
    if targets.empty:
        st.info("발송 대상이 없습니다.")
        return
    chosen = _pick_buildings(ctx, res, targets)

    tone = st.radio("안내문 틀", list(TONE_LABELS), format_func=TONE_LABELS.get, horizontal=True)
    sample = chosen.iloc[0].to_dict() if not chosen.empty else targets.iloc[0].to_dict()
    if tone == CUSTOM:
        template = _custom_template(ctx, sample)
        if template is None:
            return
    else:
        # 공고·말투별 1회만 LLM을 부르고 세션에 캐시. 입력은 공고 조건과 말투뿐(건물 데이터 없음)
        stt = factory.status("write")
        cache: dict = st.session_state.setdefault("templates", {})
        key = (ctx.notice.notice_id if ctx.notice else "-", ctx.notice_edited, tone, stt.name, stt.model)
        regen = st.button(
            "문구 재생성", help=f"같은 공고·말투로 틀만 다시 만듭니다({stt.label})." + (" 샘플 모드에서는 내장 틀입니다." if stt.is_mock else "")
        )
        if regen or key not in cache:
            with st.spinner("안내문 틀 만드는 중"):
                cache[key] = letters.make_template_llm(ctx.notice, tone, factory.get_provider("write"))
        template, warns, from_llm = cache[key]
        for w in warns:
            st.warning(w)
        st.caption("안내문 틀: " + ("AI가 만든 틀(빠진 항목 검사 통과)" if from_llm else "기본 틀") + " · AI 없이 쓰려면 '직접 쓰기'")
        with st.expander("틀 보기(자리표시자 포함)"):
            st.code(template, language=None)

    if chosen.empty:
        st.info("발송할 건물을 하나 이상 고르세요.")
        return
    preview = letters.fill(template, chosen.iloc[0].to_dict(), ctx.notice, ctx.eval_date)
    st.markdown("**1건 미리보기**")
    st.text(preview)
    if tone in ("sms", CUSTOM):
        b = letters.sms_bytes(preview.replace(letters.REVIEW_LINE, "").strip())
        st.caption(f"문자 길이 {b}바이트 · {'SMS' if b <= letters.SMS_LIMIT_BYTES else 'LMS(90바이트 초과)'} "
                   "(검토 문구 제외 기준)")

    c1, c2 = st.columns(2)
    picked = chosen.copy()
    notice, today = ctx.notice, ctx.eval_date
    tag = "_마감공고" if closed else ""
    # 파일은 버튼을 누를 때만 만든다(수백 건 docx를 매번 다시 만들지 않도록). 디스크에는 쓰지 않는다.
    c1.download_button(
        f"안내문 docx ({len(chosen)}건, 건물별 페이지)",
        lambda: letters.letters_docx(picked, template, notice, today),
        file_name=f"{ctx.sigungu_name}_{ctx.eval_date.strftime('%Y%m%d')}_안내문_{TONE_LABELS[tone]}{tag}.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        on_click="ignore",
    )
    c2.download_button(
        "대상 목록 CSV",
        lambda: letters.targets_csv(picked),
        file_name=f"{ctx.sigungu_name}_{ctx.eval_date.strftime('%Y%m%d')}_안내대상.csv",
        mime="text/csv",
        on_click="ignore",
    )


def pick_numbers(text: str, n: int) -> set[int]:
    """'1-30, 45, 50~60' → 0부터 센 번호 집합. 비우면 모두. 범위를 벗어나거나 읽을 수 없으면 ValueError."""
    if not text.strip():
        return set(range(n))
    out: set[int] = set()
    for part in re.split(r"[,\s]+", re.sub(r"\s*[-~]\s*", "-", text.strip())):
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise ValueError(f"'{part}'를 읽지 못했습니다. 예: 1-30, 45")
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        a, b = min(a, b), max(a, b)
        if a < 1 or b > n:
            raise ValueError(f"번호는 1~{n} 사이로 쓰세요('{part}').")
        out.update(range(a - 1, b))
    return out


def _pick_buildings(ctx: Ctx, res: RegionResult, targets: pd.DataFrame) -> pd.DataFrame:
    """동·경과연수·주소 글자로 좁히고, 번호 범위로 고르고, 표에서 하나씩 고친다. 고른 건물을 돌려준다."""
    num = lambda c: pd.to_numeric(targets[c], errors="coerce") if c in targets else pd.Series(float("nan"), index=targets.index)  # noqa: E731
    targets = targets.assign(_b=num("bun"), _j=num("ji")).sort_values(["bjdongCd", "_b", "_j", "platPlc"]).reset_index(drop=True)
    dong = targets["bjdongCd"].astype(str).map(lambda c: ctx.bjdong_names.get(c, c))
    age = pd.to_numeric(targets["age_years"], errors="coerce")

    c1, c2, c3 = st.columns(3)
    dongs = c1.multiselect("읍·면·동", list(dict.fromkeys(dong)), placeholder="모두")
    keep = dong.isin(dongs) if dongs else pd.Series(True, index=targets.index)
    lo, hi = (int(age.min()), int(age.max())) if age.notna().any() else (0, 0)
    if lo < hi:
        a, b = c2.slider("경과연수", lo, hi, (lo, hi), format="%d년")
        if (a, b) != (lo, hi):  # 좁히면 경과연수를 모르는 건물은 뺀다
            keep &= age.between(a, b)
    q = c3.text_input("주소에 들어간 글자", placeholder="예: 산, 12-3")
    if q.strip():
        keep &= targets["platPlc"].astype(str).str.contains(q.strip(), regex=False)
    view, vdong = targets[keep].reset_index(drop=True), dong[keep].reset_index(drop=True)
    if view.empty:
        st.info("조건에 맞는 건물이 없습니다. 위 거르기를 넓혀 보세요.")
        return view.drop(columns=["_b", "_j"])

    rng = st.text_input("번호로 고르기", placeholder=f"예: 1-30, 45, 50-60 · 비우면 보이는 {len(view)}건 모두")
    try:
        on = pick_numbers(rng, len(view))
    except ValueError as e:
        st.error(str(e))
        on = set(range(len(view)))
    table = pd.DataFrame({
        "번호": range(1, len(view) + 1),
        "발송": [i in on for i in range(len(view))],
        "읍·면·동": vdong,
        "지번주소": view["platPlc"],
        "상태": view["status"].map(STATUS_LABEL),
        "경과연수": view["age_years"],
    })
    sig = hash((tuple(view["mgmBldrgstPk"].astype(str)), rng)) & 0xFFFFFFFF  # 거르기·번호가 바뀌면 체크를 새로 정한다
    edited = st.data_editor(
        table, hide_index=True, use_container_width=True, key=f"targets-{res.condition_hash}-{sig:x}",
        disabled=["번호", "읍·면·동", "지번주소", "상태", "경과연수"],
        column_config={"발송": st.column_config.CheckboxColumn("발송"), "번호": st.column_config.NumberColumn(width="small")},
    )
    chosen = view[edited["발송"].values].drop(columns=["_b", "_j"])
    st.caption(f"선택 {len(chosen)}건 / 보이는 {len(view)}건 / 대상 {len(targets)}건 · 거르기나 번호를 바꾸면 표의 체크가 새로 정해집니다.")
    return chosen


def _custom_template(ctx: Ctx, sample: dict) -> str | None:
    """AI 없이 직접 쓰는 틀. 블록을 끼워 넣고, 쓰는 대로 아래 미리보기가 바뀐다. 쓸 수 없는 틀이면 None."""
    tk = f"{TPL_KEY}-text"
    st.session_state.setdefault(tk, letters.BUILTIN["elder"])

    def load(text: str) -> None:
        st.session_state[tk] = text

    def upload() -> None:
        f = st.session_state.get("letter-tpl-file")
        if f is not None:
            raw = f.getvalue()
            try:
                st.session_state[tk] = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                st.session_state[tk] = raw.decode("cp949", errors="replace")

    c1, c2, _ = st.columns([1, 1, 2])
    with c1.popover("다른 틀에서 시작"):
        for t, label in letters.TONES.items():
            st.button(f"{label} 내장 틀", key=f"tpl-from-{t}", on_click=load, args=(letters.BUILTIN[t],),
                      use_container_width=True)
        st.file_uploader("저장해 둔 틀(.txt) 불러오기", type=["txt"], key="letter-tpl-file", on_change=upload)
    c2.download_button("틀 저장(.txt)", st.session_state[tk].encode("utf-8"), file_name="안내문_틀.txt",
                       mime="text/plain", on_click="ignore")

    values = letters.notice_values(ctx.notice) | letters.building_values(sample) | {
        letters.STATUS_PLACEHOLDER: letters.STATUS_PHRASE.get(sample.get("status"), letters.STATUS_PHRASE[CANDIDATE])
    }
    groups = [
        {"name": "건물", "keys": letters.BUILDING_PLACEHOLDERS},
        {"name": "공고", "keys": letters.NOTICE_PLACEHOLDERS},
        {"name": "판정", "keys": (letters.STATUS_PLACEHOLDER,)},
    ]
    text = template_editor.editor(TPL_KEY, [
        {"name": g["name"], "items": [{"k": k, "s": values[k]} for k in g["keys"]]} for g in groups
    ])
    errors = letters.template_errors(text)
    if errors:
        for e in errors:
            st.error(e)
        st.caption("블록은 위 목록에 있는 이름만 쓸 수 있습니다. 블록을 눌러 넣으면 이름이 틀리지 않습니다.")
        return None
    tips = [p for p in letters.validate_template(text) if p not in errors]
    if tips:
        st.warning("발송 전에 살펴보세요: " + " · ".join(tips))
    return text
