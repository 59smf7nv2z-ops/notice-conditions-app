"""Leaflet 폴백(app/map_view.py): 부드러운 줌, SVG 핀, 범례 위치, 배경지도 선택."""

import re

from app import map_style, map_view


def _sq(key, code, s, w, n, e):
    return {"type": "Feature", "properties": {key: code, "full_nm": code},
            "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}}


def _map():
    sig = {"type": "FeatureCollection", "features": [_sq("sig_cd", "11110", 37.57, 126.95, 37.60, 127.0)]}
    emd = {"type": "FeatureCollection", "features": [_sq("emd_cd", "11110101", 37.57, 126.95, 37.60, 126.975)]}
    parcels = [{"key": "p1", "lat": 37.58, "lng": 126.96, "status": "CANDIDATE", "label": "1번지 · 1차 후보", "emd_cd": "11110101"}]
    return map_view.leaflet_map(sigungu=sig, emd=emd, emd_style={"11110101": {"fill": "#4caf50", "queried": True, "tip": "청운동"}},
                                parcels=parcels, bbox=[[37.57, 126.95], [37.60, 127.0]], basis="notice")


def test_leaflet_options(monkeypatch):
    monkeypatch.delenv("VWORLD_MAP_KEY", raising=False)
    html = _map().get_root().render()
    assert '"zoomSnap": 0.25' in html and '"zoomDelta": 0.5' in html and "fitBounds" in html
    assert "BeautifyIcon" not in html and "0 0 30 40" in html
    legend = re.search(r'<div style="(position:fixed[^"]*)">', html).group(1)
    assert "right:" in legend and "left:" not in legend


def test_tiles_choice(monkeypatch):
    monkeypatch.delenv("VWORLD_MAP_KEY", raising=False)
    assert map_view.tiles()[0] == "OpenStreetMap"
    monkeypatch.setenv("VWORLD_MAP_KEY", "VK")
    url, attr = map_view.tiles()
    assert url == "https://api.vworld.kr/req/wmts/1.0.0/VK/Base/{z}/{y}/{x}.png" and "브이월드" in attr


def test_leaflet_click_events(monkeypatch):
    state = {}
    monkeypatch.setattr(map_view.st, "session_state", state)
    outs = iter([
        {"last_object_clicked": {"lat": 37.58, "lng": 126.96}, "last_active_drawing": None},
        {"last_object_clicked": {"lat": 37.58, "lng": 126.96}, "last_active_drawing": {"properties": {"emd_cd": "11110101"}}},
    ])
    monkeypatch.setattr(map_view, "st_folium", lambda *a, **k: next(outs))
    kw = dict(sigungu={"type": "FeatureCollection", "features": []}, emd={"type": "FeatureCollection", "features": []}, emd_style={},
              parcels=[{"key": "p1", "lat": 37.58, "lng": 126.96, "status": "CANDIDATE", "label": "x", "emd_cd": "11110101"}],
              focus=None, bbox=None, basis="notice", map_id="11110")
    assert map_view.render_leaflet(**kw) == map_style.MapEvent(pick="p1", dong=None)
    assert map_view.render_leaflet(**kw) == map_style.MapEvent(pick=None, dong="11110101")  # 같은 클릭은 다시 알리지 않는다


def test_leaflet_picked_pin_is_bigger():
    small, big = map_view.pin_icon("CANDIDATE", "x"), map_view.pin_icon("CANDIDATE", "x", big=True)
    assert small.options["icon_size"][0] < big.options["icon_size"][0]
