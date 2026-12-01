"""E2E용: 가짜 필지(기본 3,000개)로 지도 컴포넌트만 띄운다. ?engine=leaflet 이면 Leaflet 폴백, ?n=필지 수."""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from app import map_view, naver_map  # noqa: E402


def square(code_key, code, name, s, w, n, e):
    ring = [[w, s], [e, s], [e, n], [w, n], [w, s]]
    return {"type": "Feature", "properties": {code_key: code, "full_nm": name}, "geometry": {"type": "Polygon", "coordinates": [ring]}}


S, W, N, E, MID = 37.57, 126.95, 37.60, 127.00, 126.975
sig = {"type": "FeatureCollection", "features": [square("sig_cd", "11110", "시험구", S, W, N, E)]}
emd = {"type": "FeatureCollection", "features": [square("emd_cd", "11110101", "시험구 서동", S, W, N, MID),
                                                  square("emd_cd", "11110102", "시험구 동동", S, MID, N, E)]}
rnd = random.Random(7)
statuses = ["CANDIDATE", "NEEDS_CHECK", "ORDINANCE_ONLY"]
parcels = []
for i in range(int(st.query_params.get("n", 3000))):
    lat, lng = rnd.uniform(S + 0.002, N - 0.002), rnd.uniform(W + 0.002, E - 0.002)
    parcels.append({"key": f"p{i}", "lat": lat, "lng": lng, "status": statuses[i % 3], "label": f"시험 {i}번지",
                    "emd_cd": "11110101" if lng < MID else "11110102"})
if st.button("다른 시군구로 바꾸기"):  # 경계를 갈아 끼울 때 옛 경계가 모두 지워지는지 보는 용도
    st.session_state["swapped"] = True
if st.session_state.get("swapped"):
    sig = {"type": "FeatureCollection", "features": [square("sig_cd", "11140", "다른구", S, W, N, MID)]}
    emd = {"type": "FeatureCollection", "features": [square("emd_cd", "11140101", "다른구 한동", S, W, N, MID)]}
kw = dict(
    sigungu=sig, emd=emd, parcels=parcels, focus=None, bbox=[[S, W], [N, E]], basis="notice",
    map_id="11140" if st.session_state.get("swapped") else "11110", height=560,
    emd_style={"11110101": {"fill": "#4caf50", "queried": True, "tip": "시험구 서동"}, "11110102": {"fill": "#bdbdbd", "queried": False, "tip": "시험구 동동"}},
)
if st.query_params.get("engine") == "leaflet":
    ev = map_view.render_leaflet(**kw)
else:
    ev = naver_map.render(key=naver_map.key_id(), dongs=naver_map.dong_bubbles(parcels), **kw)
for k in ("pick", "dong", "auth_failed"):
    if getattr(ev, k):
        st.session_state[f"last_{k}"] = getattr(ev, k)
st.write(f"pick={st.session_state.get('last_pick')} dong={st.session_state.get('last_dong')} auth={st.session_state.get('last_auth_failed')}")
