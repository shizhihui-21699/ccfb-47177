"""上机纸规格与版面适配: 常见纸规、成品开本推算、毫米级版面坐标."""

from __future__ import annotations

from dataclasses import dataclass

# 常见纸张/上机尺寸 (宽 x 高, mm). 宽=进纸横向, 高=走纸方向.
PRESS_SHEETS = {
    # 国标正度/大度纸 (未裁切平板纸原纸)
    "A0": (841, 1189),
    "A1": (594, 841),
    "A2": (420, 594),
    "A3": (297, 420),
    "A4": (210, 297),
    "大度全开": (889, 1194),
    "大度对开": (597, 889),
    "大度四开": (444, 597),
    "正度全开": (787, 1092),
    "正度对开": (546, 787),
    "正度四开": (393, 546),
}

# 常见成品开本 (trim size, mm)
TRIM_SIZES = {
    "A4": (210, 297),
    "A5": (148, 210),
    "大16开": (210, 285),
    "正16开": (185, 260),
    "大32开": (140, 203),
    "正32开": (130, 184),
}


@dataclass
class PressFit:
    """一张上机纸的版面适配结果."""

    sheet_name: str
    sheet_w: float
    sheet_h: float
    nx: int
    ny: int
    trim_w: float                 # 单个成品页宽 (含出血)
    trim_h: float
    content_w: float              # 不含出血的成品尺寸
    content_h: float
    usable_w: float
    usable_h: float
    fits: bool
    rotated: bool                 # 网格是否相对纸张旋转 90° 排版
    waste_mm: tuple               # (左右剩余, 上下剩余)
    gripper_edge: str             # 叼口所在边
    error: str | None = None


def get_sheet(name: str) -> tuple[float, float]:
    if name not in PRESS_SHEETS:
        raise ValueError(f"未知上机纸规格: {name}, 可选 {list(PRESS_SHEETS)}")
    return PRESS_SHEETS[name]


def get_trim(name: str) -> tuple[float, float]:
    if name not in TRIM_SIZES:
        raise ValueError(f"未知成品开本: {name}, 可选 {list(TRIM_SIZES)}")
    return TRIM_SIZES[name]


def fit_signature(sheet_name: str, nx: int, ny: int, trim_name: str,
                  params: dict) -> PressFit:
    """检查一帖 (nx×ny 个成品位) 能否排进上机纸, 并返回毫米几何."""
    sheet_w, sheet_h = get_sheet(sheet_name)
    content_w, content_h = get_trim(trim_name)
    bleed = params["bleed_mm"]
    gripper = params["gripper_mm"]
    side_lay = params["side_lay_mm"]

    # 每个页码位含四周出血
    cell_w = content_w + 2 * bleed
    cell_h = content_h + 2 * bleed

    # 可用区域: 走纸方向前端留叼口, 侧边留侧规
    usable_w = sheet_w - side_lay
    usable_h = sheet_h - gripper

    # 两种朝向: 原样 (nx 列 × ny 行) 与旋转 90° (ny 列 × nx 行)
    orientations = [
        (False, nx, ny, cell_w, cell_h),
        (True, ny, nx, cell_h, cell_w),
    ]
    chosen = None
    for rotated, gx, gy, cw, ch in orientations:
        need_w, need_h = cw * gx, ch * gy
        if need_w <= usable_w and need_h <= usable_h:
            chosen = (rotated, gx, gy, cw, ch, need_w, need_h)
            break

    if chosen is None:
        need_w, need_h = cell_w * nx, cell_h * ny
        return PressFit(
            sheet_name=sheet_name, sheet_w=sheet_w, sheet_h=sheet_h,
            nx=nx, ny=ny, trim_w=cell_w, trim_h=cell_h,
            content_w=content_w, content_h=content_h,
            usable_w=usable_w, usable_h=usable_h, fits=False, rotated=False,
            waste_mm=(0, 0), gripper_edge="bottom(走纸前端)",
            error=(
                f"版面超界: 正向需 {need_w:.1f}×{need_h:.1f}mm, "
                f"可用 {usable_w:.1f}×{usable_h:.1f}mm (已扣叼口{gripper}/侧规{side_lay})"
            ),
        )

    rotated, gx, gy, cw, ch, need_w, need_h = chosen
    return PressFit(
        sheet_name=sheet_name,
        sheet_w=sheet_w,
        sheet_h=sheet_h,
        nx=gx,
        ny=gy,
        trim_w=cw,
        trim_h=ch,
        content_w=content_w,
        content_h=content_h,
        usable_w=usable_w,
        usable_h=usable_h,
        fits=True,
        rotated=rotated,
        waste_mm=(round(usable_w - need_w, 2), round(usable_h - need_h, 2)),
        gripper_edge="bottom(走纸前端)",
    )


def page_rect_mm(fit: PressFit, col: int, row: int,
                 origin_x: float = 0.0, origin_y: float = 0.0,
                 bleed_mm: float = 3.0) -> dict:
    """返回某网格位在纸上的毫米矩形 (左上角原点, y 向下).

    矩形为含出血的整格; 内容框比每边内缩 bleed_mm.
    """
    x = origin_x + col * fit.trim_w
    y = origin_y + row * fit.trim_h
    return {
        "x": round(x, 3),
        "y": round(y, 3),
        "w": round(fit.trim_w, 3),
        "h": round(fit.trim_h, 3),
        "bleed_per_edge_mm": bleed_mm,
        "content_box": {
            "x": round(x + bleed_mm, 3),
            "y": round(y + bleed_mm, 3),
            "w": round(fit.content_w, 3),
            "h": round(fit.content_h, 3),
        },
    }
