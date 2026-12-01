"""탭4 지도 드릴다운 (folium + streamlit-folium).

Level 1  시군구 경계 + 법정동 폴리곤(조회·판정한 동은 후보 수로 채색, 미조회 동은 회색). 동을 누르면 그 동 선택
Level 2  법정동 단위 대상 핀(MarkerCluster, 물방울 SVG 핀 하나에 색·기호로 상태 구분: 후보 ✓, 확인 필요 !, 조례만 ○, 상태 토글)
Level 3  핀·표에서 건물을 고르면 오른쪽 상세 패널

지도 엔진: 네이버 지도(app/naver_map.py, Client ID와 NCP 웹 서비스 URL 등록이 있을 때) → 아니면 Leaflet(이 파일).
두 엔진은 같은 입력을 받아 MapEvent(누른 필지·동)를 돌려준다.
좌표는 st.session_state에만 둔다(지오코딩 응답 저장 금지). Leaflet 배경지도는 VWORLD_MAP_KEY가 있으면 브이월드, 없으면 OSM.
"""

from __future__ import annotations

import os

import folium
import pandas as pd
import streamlit as st
from folium.plugins import MarkerCluster
from streamlit_folium import st_folium

from app import naver_map, wheel_picker
from app.map_style import UNQUERIED, MapEvent, dong_fill, legend_html, pin_svg
from app.state import Ctx
from app.tab_region import detail_panel
from core.store import cache
from core import boundaries, geocode, regions
from core.evaluator import CANDIDATE, label_of, status_labels
from core.export import result_table
from core.ordinances import SCALE_RULE_LABEL
from core.pipeline import RegionResult, run_region



def pin_icon(status: str, label: str) -> folium.DivIcon:
    """물방울 SVG 핀(30×40). 끝점이 좌표에 오도록 anchor를 아래 가운데에."""
    return folium.DivIcon(html=pin_svg(status, 30, label), icon_size=(30, 40), icon_anchor=(15, 40), class_name="nca-pin")
CLUSTER_WARN = 2000


def _init() -> None:
    for k in ("geo", "bounds"):
        st.session_state.setdefault(k, {})
    st.session_state.setdefault("map_pick", None)  # 선택한 필지 키
    st.session_state.setdefault("map_focus", None)  # 지도를 옮겨 보여 줄 필지(표에서 고른 것만. 핀은 이미 보이므로 옮기지 않는다)
    st.session_state.setdefault("letter_pins", set())  # 지도에서 안내문 대상에 추가한 대장PK


def _banner(ctx: Ctx) -> None:
    n, o = ctx.notice, ctx.ordinance
    parts = []
    if n:
        bound = lambda v, b, u: f"{v:g}{u} {'이하' if b == 'LE' else '미만'}" if isinstance(v, float) else f"{v}{u} {'이하' if b == 'LE' else '미만'}"  # noqa: E731
        nums = [f"{n.min_years}년 이상" if n.min_years else ""]
        nums += [bound(n.max_floors, n.floors_bound, "층") if n.max_floors else "", bound(n.max_area, n.area_bound, "㎡") if n.max_area else ""]
        code, _ = n.period_status(ctx.eval_date)
        state = {"OPEN": "접수 중", "NOT_STARTED": "접수 전", "CLOSED": "접수 마감", "UNKNOWN": "기간 확인 불가"}[code]
        period = f"접수 {n.apply_start or '?'}~{n.apply_end or '?'}" if (n.apply_start or n.apply_end) else "접수기간 미상"
        parts.append(f"**{n.program_name or n.notice_id}** · {period} ({state}) · {'검수 완료' if n.reviewed else '미검수'}")
        parts.append("핵심 조건: " + ", ".join(x for x in nums if x))
    else:
        parts.append("공고 없음 – 조례 기준 판정" if o else "공고·조례 없음 – 법정 기준(30년)")
    if o:
        parts.append(f"조례 규모 기준: {SCALE_RULE_LABEL.get(o.scale_rule_type, o.scale_rule_type)}")
    if ctx.test_mode:
        parts.append(":red-badge[시험용]")
    st.markdown("  \n".join(parts))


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


def _parcels(res: RegionResult, statuses: list[str]) -> pd.DataFrame:
    df = res.df[res.df["status"].isin(statuses)]
    return geocode.attach_coords(df, st.session_state["geo"])


def render(ctx: Ctx, res: RegionResult | None) -> None:
    _init()
    _banner(ctx)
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

    # --- 상태 토글 · 좌표 가져오기 ---------------------------------------------
    t1, t2, t3, t4 = st.columns([1, 1, 1, 2])
    show = [s for s, c, d in (("CANDIDATE", t1, True), ("NEEDS_CHECK", t2, True), ("ORDINANCE_ONLY", t3, False))
            if c.checkbox(status_labels(ctx.basis)[s], value=d, key=f"map-show-{s}")]
    if res is not None and not res.df.empty and show:
        pending = geocode.pending_parcels(res.df, st.session_state["geo"], tuple(show))
        if pending:
            if t4.button(f"지도 좌표 가져오기 (필지 {len(pending)}곳, 좌표 조회 최대 {2 * len(pending)}회)", type="primary"):
                bar = st.progress(0.0, "좌표 조회 중")
                try:
                    g = geocode.geocode_buildings(
                        res.df, st.session_state["geo"], statuses=tuple(show),
                        progress=lambda d, t: bar.progress(d / t, f"좌표 조회 {d}/{t}"),
                    )
                except geocode.GeocodeAuthError as e:
                    st.error(str(e))
                    g = None
                bar.empty()
                if g and g.stopped:
                    st.error(g.stopped)
                elif g:
                    st.session_state.setdefault("geo_msg", {})[sgg] = (
                        f"지오코더 호출 {g.calls}회 · 좌표 {g.found}개 · 못 찾음 {len(g.not_found)}개"
                        + (f" · 오류 {len(g.errors)}개" if g.errors else "")
                    )
                    st.rerun()
        else:
            t4.caption(st.session_state.get("geo_msg", {}).get(sgg) or "표시할 건물의 좌표를 모두 받았습니다.")

    parcels = _parcels(res, show) if res is not None and not res.df.empty else pd.DataFrame()
    mapped = parcels[parcels["geo_status"] == "OK"] if not parcels.empty else parcels

    # --- 지도: 네이버(키·URL 등록이 있을 때) → 아니면 Leaflet ----------------------
    labels = status_labels(ctx.basis)
    emd_style = {}
    for f in emd["features"]:
        code = f["properties"]["emd_cd"]
        c, q = counts.get(code, {}), code in queried_emd
        detail = f"{labels[CANDIDATE]} {c.get('CANDIDATE', 0)} · 확인필요 {c.get('NEEDS_CHECK', 0)}" if q else "미조회"
        emd_style[code] = {"fill": dong_fill(c.get("CANDIDATE", 0), mx, q), "queried": q,
                           "tip": f"{f['properties'].get('full_nm', code)} · {detail}"}
    items = naver_map.parcel_items(mapped, sgg, ctx.basis) if not mapped.empty else []
    kw = dict(sigungu=sig, emd=emd, emd_style=emd_style, parcels=items, focus=st.session_state["map_focus"],
              bbox=_bbox(sig), basis=ctx.basis, map_id=sgg)
    left, right = st.columns([2, 1])
    with left:
        if naver_map.available():
            names = {f["properties"]["emd_cd"]: f["properties"].get("full_nm", "") for f in emd["features"]}
            ev = naver_map.render(key=naver_map.key_id(), dongs=naver_map.dong_bubbles(items, names), **kw)
            if ev.auth_failed:
                st.rerun()  # 이 세션은 이제 Leaflet으로 그린다
        else:
            if st.session_state.get("naver_auth_failed"):
                st.caption("네이버 지도 인증에 실패해 기본 지도로 표시합니다(NCP 웹 서비스 URL 등록 확인).")
            ev = render_leaflet(**kw)
        st.caption("경계: 브이월드(국토교통부) · 좌표는 이 세션에만 둡니다.")
    if ev.pick:
        # 다시 그리지 않는다: 오른쪽 상세 칸은 아래에서 이 값을 읽어 이번 실행에 바로 그린다.
        st.session_state["map_pick"] = ev.pick
    if ev.dong:
        st.session_state["map_dong"] = ev.dong
    clicked_emd = st.session_state.get("map_dong")

    with right:
        if clicked_emd:
            _dong_panel(ctx, clicked_emd, queried)
        pick = st.session_state["map_pick"]
        if pick is not None and not parcels.empty and (parcels["parcel_key"] == pick).any():
            rows = parcels[parcels["parcel_key"] == pick]
            if len(rows) > 1:
                i = wheel_picker.wheel_select(
                    st, f"이 필지의 건물 {len(rows)}동", range(len(rows)), key=f"map-bldg-{pick}",
                    format_func=lambda j: f"{rows.iloc[j]['dongNm'] or '동명 없음'} · {label_of(rows.iloc[j])}",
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
            st.caption("핀을 누르면 건물 상세가, 읍·면·동 경계를 누르면 그 동 정보가 여기에 나옵니다.")

    # --- 표 · 좌표 없음 ----------------------------------------------------------
    if parcels.empty:
        if res is None or res.df.empty:
            st.info("'지역 일괄 대조' 화면에서 '조회·판정'을 누르거나, 지도에서 읍·면·동 경계를 눌러 조회하세요.")
        return
    st.markdown("**지도 대상 건물** (행을 고르면 상세 패널이 열리고 지도가 그 건물로 이동)")
    view = parcels.reset_index(drop=True)
    table = result_table(view)
    table.insert(0, "좌표", view["geo_status"].values)
    ev = st.dataframe(table, hide_index=True, use_container_width=True, on_select="rerun",
                      selection_mode="single-row", key=f"map-table-{sgg}")
    sel = ev.selection.rows if ev and ev.selection else []
    # 표 선택은 다시 그려도 남아 있으므로, 선택이 '바뀌었을 때'만 지도 선택을 덮어쓴다(핀 클릭이 우선)
    sel_key = view.iloc[sel[0]]["parcel_key"] if sel else None
    if sel_key != st.session_state.get("map_table_sel"):
        st.session_state["map_table_sel"] = sel_key
        if sel_key is not None and sel_key != st.session_state["map_pick"]:
            st.session_state["map_pick"] = st.session_state["map_focus"] = sel_key
            st.rerun()  # 지도는 위에 이미 그려졌으므로, 그 건물로 옮기려면 한 번 더 그린다
    missing = view[view["geo_status"] == "좌표 없음"]
    if not missing.empty:
        with st.expander(f"좌표 없음 {len(missing)}건 (표에는 있고 지도에는 없음)"):
            st.dataframe(result_table(missing)[["지번주소", "도로명주소", "상태", "대장PK"]], hide_index=True)


def tiles() -> tuple[str, str | None]:
    """배경지도: VWORLD_MAP_KEY(브이월드 2D 지도, 도메인 제한 키)가 있으면 브이월드, 없으면 OpenStreetMap."""
    key = (os.environ.get("VWORLD_MAP_KEY") or "").strip()
    if key:
        return f"https://api.vworld.kr/req/wmts/1.0.0/{key}/Base/{{z}}/{{y}}/{{x}}.png", "배경지도 © 브이월드(국토교통부)"
    return "OpenStreetMap", None


def leaflet_map(*, sigungu: dict, emd: dict, emd_style: dict[str, dict], parcels: list[dict], bbox: list | None, basis: str) -> folium.Map:
    home = ((bbox[0][0] + bbox[1][0]) / 2, (bbox[0][1] + bbox[1][1]) / 2) if bbox else (36.5, 127.8)
    url, attr = tiles()
    m = folium.Map(location=home, zoom_start=_zoom_for(bbox) if bbox else 7, tiles=url, attr=attr, control_scale=True,
                   zoom_snap=0.25, zoom_delta=0.5)
    if bbox:
        m.fit_bounds(bbox)
    folium.GeoJson(sigungu, name="시군구 경계", style_function=lambda f: {"color": "#37474f", "weight": 2, "fill": False}).add_to(m)
    feats = [dict(f, properties=dict(f["properties"], tip=emd_style.get(f["properties"]["emd_cd"], {}).get("tip") or f["properties"].get("full_nm", "")))
             for f in emd.get("features", [])]
    if feats:
        folium.GeoJson(
            {"type": "FeatureCollection", "features": feats}, name="법정동",
            style_function=lambda f: {"color": "#546e7a", "weight": 1, "fillOpacity": 0.45,
                                      "fillColor": emd_style.get(f["properties"]["emd_cd"], {}).get("fill", UNQUERIED)},
            highlight_function=lambda f: {"weight": 3, "color": "#000"},
            tooltip=folium.GeoJsonTooltip(fields=["tip"], labels=False),
        ).add_to(m)
    if parcels:
        if len(parcels) >= CLUSTER_WARN:
            st.warning(f"표시할 필지가 {len(parcels):,}곳입니다. 클러스터로 묶어 표시합니다.")
        cluster = MarkerCluster(name="대상 건물", options={"disableClusteringAtZoom": 18}).add_to(m)
        for p in parcels:
            folium.Marker([p["lat"], p["lng"]], icon=pin_icon(p["status"], p["label"]), tooltip=p["label"]).add_to(cluster)
    # 범례는 오른쪽 아래(왼쪽 아래 축척과 겹치지 않게, 출처 표기 위로)
    m.get_root().html.add_child(folium.Element(
        '<div style="position:fixed;bottom:28px;right:10px;z-index:9999;background:#fff;padding:6px 10px;'
        f'border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.3)">{legend_html(basis)}</div>'
    ))
    return m


def render_leaflet(*, sigungu: dict, emd: dict, emd_style: dict[str, dict], parcels: list[dict], focus: str | None,
                   bbox: list | None, basis: str, map_id: str, height: int = 620) -> MapEvent:
    """네이버 지도와 같은 입력·출력(MapEvent). st_folium은 마지막 클릭을 계속 돌려주므로 바뀐 것만 알린다."""
    m = leaflet_map(sigungu=sigungu, emd=emd, emd_style=emd_style, parcels=parcels, bbox=bbox, basis=basis)
    hit = next((p for p in parcels if p["key"] == focus), None) if focus else None
    out = st_folium(
        m, height=height, use_container_width=True, center=(hit["lat"], hit["lng"]) if hit else None, zoom=18 if hit else None,
        returned_objects=["last_object_clicked", "last_active_drawing"], key=f"map-{map_id}",
    ) or {}
    ss = st.session_state
    pick = dong = None
    clicked = out.get("last_object_clicked")
    if clicked and clicked != ss.get(f"lf-click-{map_id}"):
        ss[f"lf-click-{map_id}"] = clicked
        near = (p for p in parcels if abs(p["lat"] - clicked["lat"]) < 1e-7 and abs(p["lng"] - clicked["lng"]) < 1e-7)
        pick = next((p["key"] for p in near), None)
    code = ((out.get("last_active_drawing") or {}).get("properties") or {}).get("emd_cd")
    if code and code != ss.get(f"lf-dong-{map_id}"):
        ss[f"lf-dong-{map_id}"] = dong = code
    return MapEvent(pick=pick, dong=dong)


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
            fetch=lambda s, b: cache.fetch_dong_cached(s, b),  # 저장된 대장이면 API를 부르지 않는다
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
