# -*- coding: utf-8 -*-
"""
版面布局模块
============

把折页引擎给出的 W×H 成品面板网格排到上机纸上：

* 自动尝试横向/竖向两种纸向，扣除咬口、侧规、拖梢后判断是否排得下；
* 计算每个成品面板在纸上的实际毫米坐标（含爬移位移）；
* 输出正反面两张印版（plate）的完整几何描述，供前端按比例绘制。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .fold import ImposedPage, SignatureImposition
from .params import PRESS_MARGINS


@dataclass
class PlateCell:
    book_page: Optional[int]          # None=空白页
    local_page: int
    col: int
    row: int
    x: float                          # 面板左上角（mm，印版坐标系）
    y: float
    w: float
    h: float
    rotation: int                     # 字头旋转角
    side: int                         # +1 正面 / -1 反面
    blank: bool = False
    creep_dx: float = 0.0


@dataclass
class Plate:
    side: int                         # +1 正面 / -1 反面
    cells: List[PlateCell]
    sheet_w: float
    sheet_h: float
    rotated_sheet: bool               # 上机纸是否旋转 90° 使用


@dataclass
class SheetLayout:
    signature_index: int
    trim_w: float
    trim_h: float
    grid_w: int
    grid_h: int
    rotated_sheet: bool
    origin_x: float
    origin_y: float
    front: Plate
    back: Plate
    fit_ok: bool
    fit_messages: List[str] = field(default_factory=list)


def fit_sheet(imposed: SignatureImposition,
              signature_index: int,
              trim_w: float, trim_h: float,
              sheet_w: float, sheet_h: float,
              gutter: float = 0.0) -> SheetLayout:
    """
    计算一个帖的上机纸布局。
    trim_w/trim_h：成品宽高（竖开本）；网格每格就是一个成品面。
    爬移位移在折页引擎里按面板给出（creep_dx），这里换算成毫米偏移。
    """
    W, H = imposed.grid_w, imposed.grid_h
    m = PRESS_MARGINS
    messages: List[str] = []

    # 两种纸向：原向 / 旋转 90°
    candidates = [
        (False, sheet_w, sheet_h),
        (True, sheet_h, sheet_w),
    ]
    chosen = None
    for rotated, eff_w, eff_h in candidates:
        avail_w = eff_w - m["side_lay"] * 2
        avail_h = eff_h - m["gripper"] - m["tail"]
        need_w = W * trim_w + (W - 1) * gutter
        need_h = H * trim_h + (H - 1) * gutter
        if need_w <= avail_w and need_h <= avail_h:
            chosen = (rotated, eff_w, eff_h, avail_w, avail_h, need_w, need_h)
            break
    if chosen is None:
        messages.append(
            f"成品 {trim_w:.0f}×{trim_h:.0f} 排 {W}×{H} 无法装入上机纸 "
            f"{sheet_w:.0f}×{sheet_h:.0f}（含咬口{m['gripper']:.0f}/侧规{m['side_lay']:.0f}/拖梢{m['tail']:.0f}），"
            "请换大纸或减小开本/帖页数")
        # 仍然返回一个按原向硬排的布局，前端给出红色警示
        rotated, eff_w, eff_h = False, sheet_w, sheet_h
        avail_w = eff_w - m["side_lay"] * 2
        avail_h = eff_h - m["gripper"] - m["tail"]
        need_w = W * trim_w + (W - 1) * gutter
        need_h = H * trim_h + (H - 1) * gutter
        fit_ok = False
    else:
        rotated, eff_w, eff_h, avail_w, avail_h, need_w, need_h = chosen
        fit_ok = True
        if rotated:
            messages.append("上机纸旋转 90° 走纸（横向进纸）")

    # 居中放置，咬口边留出
    origin_x = m["side_lay"] + (avail_w - need_w) / 2
    origin_y = m["gripper"] + (avail_h - need_h) / 2

    page_index: Dict[tuple, ImposedPage] = {(p.gx, p.gy, p.side): p for p in imposed.pages}

    def build_plate(side: int) -> Plate:
        cells: List[PlateCell] = []
        # 反面视图做左右镜像：显示列 col 对应平纸列 W-1-col
        for row in range(H):
            for col in range(W):
                flat_col = W - 1 - col if side == -1 else col
                pg = page_index.get((flat_col, row, side))
                if pg is None:
                    continue
                x = origin_x + col * (trim_w + gutter) + pg.creep_dx
                y = origin_y + row * (trim_h + gutter) + pg.creep_dy
                cells.append(PlateCell(
                    book_page=pg.book_page, local_page=pg.local_page,
                    col=col, row=row, x=x, y=y, w=trim_w, h=trim_h,
                    rotation=pg.rotation, side=side,
                    blank=pg.book_page is None, creep_dx=pg.creep_dx))
        return Plate(side=side, cells=cells, sheet_w=eff_w, sheet_h=eff_h,
                     rotated_sheet=rotated)

    front = build_plate(1)
    back = build_plate(-1)
    return SheetLayout(
        signature_index=signature_index, trim_w=trim_w, trim_h=trim_h,
        grid_w=W, grid_h=H, rotated_sheet=rotated,
        origin_x=origin_x, origin_y=origin_y,
        front=front, back=back, fit_ok=fit_ok, fit_messages=messages)
