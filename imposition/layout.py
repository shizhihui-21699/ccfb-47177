"""平面拼版构建: 把折手仿真结果转成印版上每个页码的几何位置与头脚朝向."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .folding import FoldedSignature, build_animation_keyframes
from .presets import fold_preview


@dataclass
class PagePlacement:
    """单个页码在平面大纸上的拼版位置."""

    page: int                  # 页码 (1-based, 空白页用负数或 blank 标记)
    is_blank: bool
    side: str                  # "front" = A 面(正面印刷), "back" = B 面(反面印刷)
    col: int                   # 网格列 (从左到右, 0-based)
    row: int                   # 网格行 (从上到下, 0-based)
    head_angle_cw: float       # 从该印刷面正视图看, 页头相对纸面朝上方向的顺时针角
    head_direction: str        # 可读标签: up/down/left/right
    flat_right: tuple          # 平面上"页面向右"向量
    flat_head: tuple           # 平面上"页头"向量 (印刷面坐标系)


@dataclass
class FlatLayout:
    """一整张上机纸正反两面的平面拼版结果."""

    nx: int
    ny: int
    pages: int
    placements: list[PagePlacement]
    front_grid: list            # front_grid[row][col] = page 号 (0 表示无)
    back_grid: list
    fold_steps: list            # 供前端折叠动画
    animation: dict             # 关键帧表 (每道折每格的活动标志/轴/角/折痕)


def _angle_cw_from_up(vec: tuple[int, int]) -> float:
    """平面向量 -> 相对纸面朝上 (0,1) 的顺时针角度 (度).

    朝上 (0,1)->0; 朝右 (1,0)->90; 朝下 (0,-1)->180; 朝左 (-1,0)->270.
    """
    x, y = vec
    # 向量与 +y 轴的夹角: 顺时针测量
    deg = math.degrees(math.atan2(x, y))
    return deg % 360.0


def _head_label(angle: float) -> str:
    a = round(angle) % 360
    return {0: "up", 90: "right", 180: "down", 270: "left"}.get(a, f"{a}")


def build_flat_layout(scheme) -> FlatLayout:
    """根据折法方案生成平面拼版.

    正面 (front/A) 直接使用各 front face 的 flat_h;
    反面 (back/B) 从纸背正视时, 平面 x 轴视觉反转, 故视觉头向量取 (-hx, hy).
    """
    sig: FoldedSignature = fold_preview(scheme)
    nx, ny = scheme.nx, scheme.ny

    front_grid = [[0] * nx for _ in range(ny)]
    back_grid = [[0] * nx for _ in range(ny)]
    placements: list[PagePlacement] = []

    for page in range(1, scheme.pages + 1):
        cell, side = sig.page_locations[page]
        face = cell.front if side == "front" else cell.back

        if side == "front":
            hx, hy = face.flat_h
            visual_head = (hx, hy)
            front_grid[cell.row][cell.col] = page
        else:
            hx, hy = face.flat_h
            # 从纸背看: 纸面 x 反向, y 不变
            visual_head = (-hx, hy)
            back_grid[cell.row][cell.col] = page

        angle = _angle_cw_from_up(visual_head)
        placements.append(
            PagePlacement(
                page=page,
                is_blank=False,
                side=side,
                col=cell.col,
                row=cell.row,
                head_angle_cw=angle,
                head_direction=_head_label(angle),
                flat_right=tuple(face.flat_s),
                flat_head=tuple(face.flat_h),
            )
        )

    fold_steps = [
        {
            "axis": st.axis.value,
            "moving": st.moving,
            "direction": st.direction,
        }
        for st in scheme.steps
    ]
    animation = build_animation_keyframes(list(scheme.steps), scheme.nx, scheme.ny)

    return FlatLayout(
        nx=nx,
        ny=ny,
        pages=scheme.pages,
        placements=placements,
        front_grid=front_grid,
        back_grid=back_grid,
        fold_steps=fold_steps,
        animation=animation,
    )
