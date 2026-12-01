"""② 후보 목록·지도의 지도 칸 (folium + streamlit-folium).

시군구·법정동 경계(조회한 동은 1차 후보 수로 채색). 대장 조회 뒤 건물 핀을 상태별로 찍고,
대조표·핀에서 한 곳 또는 여러 곳을 고르면 해당 핀을 강조한다.

좌표·경계는 st.session_state에만 둔다(브이월드 지오코더 응답은 저장 금지). 배경지도는 OSM:
브이월드 배경지도 타일은 키가 브라우저에 노출되므로 쓰지 않는다.
"""

from __future__ import annotations

import folium
import pandas as pd
import streamlit as st
from folium.plugins import BeautifyIcon, MarkerCluster
from streamlit_folium import st_folium

from app import wheel_picker
from app.state import Ctx
from app.tab_region import _reset_map_editor, detail_panel
from core import boundaries, geocode, regions
from core.evaluator import STATUS_LABEL
from core.building_cache import upsert_from_title_df
from core.pipeline import RegionResult, run_region

COLORS = {
    "CANDIDATE": "#2e7d32", "NEEDS_CHECK": "#ef6c00",
    "ORDINANCE_ONLY": "#1565c0", "NOT_ELIGIBLE": "#757575",
}
PRIORITY = ["CANDIDATE", "NEEDS_CHECK", "ORDINANCE_ONLY", "NOT_ELIGIBLE"]
# (핀 모양, 안의 아이콘, 범례 기호): 색을 못 구분해도 모양으로 구분되게
SHAPES = {
    "CANDIDATE": ("marker", "check", "▼"), "NEEDS_CHECK": ("rectangle", "question", "■"),
    "ORDINANCE_ONLY": ("circle", "info", "●"), "NOT_ELIGIBLE": ("doughnut", "remove", "○"),
}
ALL_STATUSES = tuple(PRIORITY)
CLUSTER_WARN = 2000


def pin_icon(status: str) -> BeautifyIcon:
    shape, icon, _ = SHAPES[status]
    return BeautifyIcon(
        icon=icon, icon_shape=shape, border_color="#ffffff", border_width=1.5,
        background_color=COLORS[status], text_color="#ffffff", inner_icon_style="font-size:11px;",
    )


def _init() -> None:
    for k in ("geo", "bounds"):
        st.session_state.setdefault(k, {})
    st.session_state.setdefault("map_picks", set())  # 대조표·핀에서 고른 필지 키(복수)
    st.session_state.setdefault("map_pick", None)  # 상세에 보여 줄 필지(마지막으로 고른 것)
    st.session_state.setdefault("map_focus", None)  # 지도를 옮겨 보여 줄 필지
    st.session_state.setdefault("letter_pins", set())  # 지도에서 안내문 대상에 추가한 대장PK
    pick = st.session_state["map_pick"]
    if pick and pick not in st.session_state["map_picks"]:
        st.session_state["map_picks"].add(pick)


def _emd_counts(res: RegionResult | None, sgg: str) -> dict[str, dict[str, int]]:
    """읍면동 경계 코드(8자리) → 상태별 건수."""
    out: dict[str, dict[str, int]] = {}
    if res is None or res.df.empty:
        return out
    for b, s in zip(res.df["bjdongCd"], res.df["status"]):
        e = boundaries.emd_code(sgg, str(b))
        out.setdefault(e, {}).setdefault(s, 0)
        out[e][s] += 1
    return out


def _green(n: int, mx: int) -> str:
    if n <= 0:
        return "#e8f5e9"
    t = min(1.0, n / max(1, mx))
    shades = ["#c8e6c9", "#81c784", "#4caf50", "#2e7d32", "#1b5e20"]
    return shades[min(len(shades) - 1, int(t * (len(shades) - 1) + 0.5))]


def geocode_parcel(df: pd.DataFrame, parcel: str, cache: dict) -> None:
    """선택한 필지 하나만 지오코딩. 이미 캐시에 있으면 부르지 않는다."""
    if not parcel or parcel in cache or df.empty:
        return
    recs = [r for r in df.to_dict("records") if geocode.parcel_key(r) == parcel]
    if not recs:
        return
    sub = pd.DataFrame(recs)
    statuses = tuple(dict.fromkeys(str(s) for s in sub["status"].tolist()))
    geocode.geocode_buildings(sub, cache, statuses=statuses, concurrency=1)


def geocode_all(df: pd.DataFrame, cache: dict) -> None:
    """조회 결과 건물 좌표를 채운다. 캐시에 있는 필지는 건너뛴다."""
    if df.empty:
        return
    statuses = tuple(s for s in ALL_STATUSES if (df["status"] == s).any())
    pending = geocode.pending_parcels(df, cache, statuses)
    if not pending:
        return
    bar = st.progress(0.0, "지도 좌표 조회 중")
    try:
        g = geocode.geocode_buildings(
            df, cache, statuses=statuses,
            progress=lambda d, t: bar.progress(d / t if t else 1.0, f"좌표 조회 {d}/{t}"),
        )
    except geocode.GeocodeAuthError as e:
        st.error(str(e))
        g = None
    bar.empty()
    if g and g.stopped:
        st.error(g.stopped)
    elif g:
        st.caption(f"지오코더 호출 {g.calls}회 · 좌표 {g.found}개 · 못 찾음 {len(g.not_found)}개")


def render(ctx: Ctx, res: RegionResult | None, filtered: pd.DataFrame | None = None) -> None:
    _init()
    sgg = ctx.sigungu_cd
    try:
        sig = boundaries.sigungu_boundary(sgg, cache=st.session_state["bounds"])
        emd = boundaries.emd_boundaries(sgg, cache=st.session_state["bounds"])
    except boundaries.BoundaryError as e:
        st.error(str(e))
        return

    queried: set = st.session_state["queried"].get(sgg, set())
    queried_emd = {boundaries.emd_code(sgg, b) for b in queried}
    counts = _emd_counts(res, sgg)
    mx = max((c.get("CANDIDATE", 0) for c in counts.values()), default=0)

    # 핀은 조회한 전체 건물(상태 전부). 표 필터와 관계없이 상태를 보여 준다.
    source = res.df if res is not None and not res.df.empty else (
        filtered if filtered is not None else pd.DataFrame()
    )
    if not source.empty:
        geocode_all(source, st.session_state["geo"])
    parcels = geocode.attach_coords(source, st.session_state["geo"]) if not source.empty else pd.DataFrame()
    picks: set = st.session_state["map_picks"]
    mapped = parcels[parcels["geo_status"] == "OK"] if not parcels.empty else parcels
    if mapped.empty:
        pass
    elif picks:
        pk = mapped["mgmBldrgstPk"].astype(str)
        mapped = mapped[pk.isin(picks) | mapped["parcel_key"].isin(picks)]
    else:
        mapped = mapped.iloc[0:0]

    # --- 지도 --------------------------------------------------------------
    left, right = st.columns([2, 1])
    with left:
        bbox = _bbox(sig)
        home = ((bbox[0][0] + bbox[1][0]) / 2, (bbox[0][1] + bbox[1][1]) / 2) if bbox else (36.5, 127.8)
        home_zoom = _zoom_for(bbox) if bbox else 7
        m = folium.Map(location=home, zoom_start=home_zoom, tiles="OpenStreetMap", control_scale=True)
        folium.GeoJson(sig, name="시군구 경계", style_function=lambda f: {"color": "#37474f", "weight": 2, "fill": False}).add_to(m)
        emd_feats = []
        for f in emd["features"]:
            code = f["properties"]["emd_cd"]
            c = counts.get(code, {})
            f = dict(f, properties=dict(f["properties"], 후보=c.get("CANDIDATE", 0), 확인필요=c.get("NEEDS_CHECK", 0),
                                         상태="조회·판정 완료" if code in queried_emd else "미조회"))
            emd_feats.append(f)
        folium.GeoJson(
            {"type": "FeatureCollection", "features": emd_feats},
            name="법정동",
            style_function=lambda f: {
                "color": "#546e7a", "weight": 1, "fillOpacity": 0.45,
                "fillColor": _green(f["properties"]["후보"], mx) if f["properties"]["상태"] != "미조회" else "#bdbdbd",
            },
            highlight_function=lambda f: {"weight": 3, "color": "#000"},
            tooltip=folium.GeoJsonTooltip(fields=["full_nm", "상태", "후보", "확인필요"], aliases=["법정동", "상태", "1차 후보", "확인필요"]),
        ).add_to(m)

        if not mapped.empty:
            if len(mapped) >= CLUSTER_WARN:
                st.warning(f"표시할 건물이 {len(mapped):,}개입니다. 클러스터로 묶어 표시합니다.")
            cluster = MarkerCluster(name="대상 건물", options={"disableClusteringAtZoom": 18}).add_to(m)
            for key, g in mapped.groupby("parcel_key", sort=False):
                best = min(g["status"], key=lambda s: PRIORITY.index(s) if s in PRIORITY else 99)
                first = g.iloc[0]
                pks = ",".join(g["mgmBldrgstPk"].astype(str))
                label = STATUS_LABEL.get(best, best) + (f" 외 {len(g) - 1}동" if len(g) > 1 else "")
                folium.Marker(
                    [first["lat"], first["lng"]],
                    icon=pin_icon(best) if best in SHAPES else None,
                    tooltip=f"{first['platPlc']} · {label} · PK:{pks}",
                ).add_to(cluster)

        focus = st.session_state["map_focus"]
        center, zoom = home, home_zoom
        if focus is not None and not mapped.empty and len(picks) == 1:
            hit = mapped[mapped["mgmBldrgstPk"].astype(str) == str(focus)]
            if hit.empty:
                hit = mapped[mapped["parcel_key"] == focus]
            if not hit.empty:
                r0 = hit.iloc[0]
                center, zoom = (r0["lat"], r0["lng"]), 18
        legend = "".join(
            f'<span style="color:{COLORS[s]}">{SHAPES[s][2]}</span> {STATUS_LABEL[s]}&nbsp;&nbsp;' for s in PRIORITY
        ) + '<span style="color:#bdbdbd">■</span> 미조회 동'
        m.get_root().html.add_child(folium.Element(
            f'<div style="position:fixed;bottom:18px;left:18px;z-index:9999;background:#fff;padding:6px 10px;'
            f'border-radius:6px;font-size:12px;box-shadow:0 1px 4px rgba(0,0,0,.3)">{legend}</div>'
        ))
        out = st_folium(
            m, height=480, use_container_width=True, center=center, zoom=zoom,
            returned_objects=["last_object_clicked", "last_object_clicked_tooltip", "last_active_drawing"],
            key=f"map-{sgg}-{st.session_state.get('result_seq', 0)}",
        )

    # --- 클릭 처리 ------------------------------------------------------------
    # 표 체크 후 다시 그릴 때 예전 툴팁이 '새 클릭'으로 잡히지 않게, 좌표가 바뀔 때만 처리한다.
    clk = (out or {}).get("last_object_clicked") or {}
    tip = (out or {}).get("last_object_clicked_tooltip") or ""
    sig = (clk.get("lat"), clk.get("lng"), tip)
    prev_sig = st.session_state.get("map_last_click_sig")
    st.session_state["map_last_click_sig"] = sig
    if prev_sig is not None and sig != prev_sig and "PK:" in tip and not mapped.empty:
        pks = tip.split("PK:")[-1].strip().split(",")
        hit = mapped[mapped["mgmBldrgstPk"].astype(str).isin(pks)]
        if not hit.empty:
            bldg_ids = set(hit["mgmBldrgstPk"].astype(str))
            if bldg_ids <= picks:
                picks.difference_update(bldg_ids)
            else:
                picks.update(bldg_ids)
            last = next(iter(bldg_ids))
            st.session_state["map_pick"] = st.session_state["map_focus"] = last if last in picks else (next(iter(picks), None))
            _reset_map_editor()
            st.rerun()
    drawn = (out or {}).get("last_active_drawing") or {}
    clicked_emd = (drawn.get("properties") or {}).get("emd_cd")

    with right:
        if clicked_emd:
            _dong_panel(ctx, clicked_emd, queried)
        picks = st.session_state["map_picks"]
        pick = st.session_state["map_pick"]
        if picks:
            st.caption(f"지도에 표시 중인 필지 {len(picks)}곳")
        if pick is not None and not parcels.empty:
            rows = parcels[parcels["mgmBldrgstPk"].astype(str) == str(pick)]
            if rows.empty:
                rows = parcels[parcels["parcel_key"] == pick]
        else:
            rows = parcels.iloc[0:0]
        if not rows.empty:
            geo_st = rows.iloc[0].get("geo_status")
            if geo_st == "좌표 없음":
                st.warning("이 주소의 좌표를 찾지 못했습니다. 아래 대조표와 상세는 볼 수 있습니다.")
            elif geo_st == "미조회":
                st.caption("좌표를 아직 받지 못했습니다. 브이월드 키를 확인하세요.")
            if len(rows) > 1:
                i = wheel_picker.wheel_select(
                    st, f"이 필지의 건물 {len(rows)}동", range(len(rows)), key=f"map-bldg-{pick}",
                    format_func=lambda j: f"{rows.iloc[j]['dongNm'] or '동명 없음'} · {STATUS_LABEL[rows.iloc[j]['status']]}",
                )
            else:
                i = 0
            row = rows.iloc[i]
            detail_panel(row, compact=True, key_prefix="map-")
            pk = str(row["mgmBldrgstPk"])
            pins: set = st.session_state["letter_pins"]
            if pk in pins:
                if st.button("안내문 대상에서 빼기"):
                    pins.discard(pk)
                    st.rerun()
            elif row["status"] in ("CANDIDATE", "NEEDS_CHECK") and st.button("안내문 대상에 추가", type="primary"):
                pins.add(pk)
                st.rerun()
            if pins:
                st.caption(f"지도에서 고른 안내문 대상 {len(pins)}건 (위 '3 안내문' 단계에서 씀)")
        elif not clicked_emd:
            st.caption("대조표의 ‘지도에 표시’를 여러 건 체크하면 핀이 나옵니다. 읍·면·동 경계를 누르면 그 동을 조회할 수 있습니다.")


def _dong_panel(ctx: Ctx, emd_cd: str, queried: set) -> None:
    sgg = ctx.sigungu_cd
    dongs = [(b, n) for b, n in regions.list_bjdong(sgg) if boundaries.emd_code(sgg, b) == emd_cd]
    if not dongs:
        return
    names = ", ".join(n for _, n in dongs[:5]) + (f" 외 {len(dongs) - 5}개" if len(dongs) > 5 else "")
    st.markdown(f"**선택한 법정동**: {names}")
    todo = [b for b, _ in dongs if b not in queried]
    if not todo:
        st.caption("조회·판정 완료")
        return
    if st.button(f"이 동 조회·판정 (읍·면·동 {len(todo)}곳)", key=f"map-run-{emd_cd}"):
        bar = st.progress(0.0, "대장 조회")
        r = run_region(
            sgg, todo, ctx.notice, ctx.ordinance, ctx.eval_date, st.session_state["raw"],
            lambda f, t: bar.progress(min(1.0, f), t),
            results_cache=st.session_state["results"], options=ctx.options, test_mode=ctx.test_mode,
            persist=lambda s, _b, df: upsert_from_title_df(s, df),
        )
        bar.empty()
        st.session_state["queried"].setdefault(sgg, set()).update(b for b in todo if (sgg, b) in st.session_state["raw"])
        if r.failed_dongs:
            st.error("조회하지 못한 동이 있습니다: " + ", ".join(r.failed_dongs))
        else:
            st.rerun()


def _zoom_for(bbox: list[list[float]]) -> int:
    """경계 크기에 맞는 대략의 확대 수준(지도 폭 약 800px 기준)."""
    import math

    span = max(bbox[1][0] - bbox[0][0], bbox[1][1] - bbox[0][1], 1e-4)
    return max(7, min(17, int(math.log2(360 / span)) + 1))


def _bbox(fc: dict) -> list[list[float]] | None:
    xs, ys = [], []

    def walk(c):
        if isinstance(c[0], (int, float)):
            xs.append(c[0]), ys.append(c[1])
        else:
            for x in c:
                walk(x)

    for f in fc.get("features", []):
        walk(f["geometry"]["coordinates"])
    return [[min(ys), min(xs)], [max(ys), max(xs)]] if xs else None
