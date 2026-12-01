"""2단계 '후보 목록·지도' 한 화면: 위에서 아래로 조회·판정과 현황 → [지도 좌표 불러오기] → 지도(왼쪽)·선택한 동/건물(오른쪽) → 후보 표."""

from __future__ import annotations

from app import map_view, tab_region
from app.state import Ctx


def render(ctx: Ctx) -> None:
    res, view = tab_region.query_block(ctx)
    map_view.render(ctx, res)  # 결과가 없어도 경계는 그린다(지도에서 동을 눌러 조회할 수 있게)
    if res is not None and not res.df.empty:
        tab_region.result_list(ctx, res, view)
