"""拼版编排服务: 工艺参数 -> 完整折手拼版方案 (含每帖正反面页码/头脚/爬移)."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import binding as binding_mod
from .binding import DEFAULTS, build_plan
from .layout import build_flat_layout
from .presets import get_scheme
from .press import PRESS_SHEETS, TRIM_SIZES, fit_signature, page_rect_mm


@dataclass
class ImposeRequest:
    """工艺员输入."""

    trim_size: str                       # 成品开本, 见 press.TRIM_SIZES
    content_pages: int                   # 成品页数
    press_sheet: str                     # 上机纸尺寸, 见 press.PRESS_SHEETS
    binding: str                         # saddle(骑马订) / perfect(胶订)
    fold_type: str = "right_angle"       # right_angle(垂直交叉折) / parallel(平行折)
    signature_pages: int = 16            # 目标帖容量 (4/8/16/32)
    params: dict = field(default_factory=dict)


class ImpositionService:
    def impose(self, req: ImposeRequest) -> dict:
        params = {**DEFAULTS, **(req.params or {})}

        # 1. 装订/帖序方案 (含补白、拆小帖、骑马订爬移)
        plan = build_plan(
            binding=req.binding,
            content_pages=req.content_pages,
            signature_pages=req.signature_pages,
            fold_type=req.fold_type,
            params=params,
        )

        # 2. 每帖: 取折法 -> 平面拼版 -> 机台适配 -> 全局页码/空白/毫米坐标
        signatures_out = []
        for sig in plan.signatures:
            scheme = get_scheme(req.fold_type, sig.pages)
            flat = build_flat_layout(scheme)
            fit = fit_signature(
                req.press_sheet, scheme.nx, scheme.ny, req.trim_size, params
            )
            if not fit.fits:
                raise ValueError(f"第 {sig.index + 1} 帖: {fit.error}")

            # 局部页码 -> 全局页码/空白
            global_map = {
                local: g for local, g in enumerate(sig.global_pages, start=1)
            }
            placements = []
            for pp in flat.placements:
                g = global_map[pp.page]
                rect = page_rect_mm(fit, pp.col, pp.row,
                                    bleed_mm=params["bleed_mm"])
                placements.append({
                    "local_page": pp.page,
                    "global_page": g,
                    "is_blank": g is None,
                    "side": pp.side,
                    "col": pp.col,
                    "row": pp.row,
                    "head_angle_cw": pp.head_angle_cw,
                    "head_direction": pp.head_direction,
                    "rect_mm": rect,
                    "creep_shift_mm": sig.creep_shift_mm,
                })

            # 正反面网格 (填全局页码, None=空白)
            def grid_to_global(grid):
                return [
                    [global_map.get(v) if v else None for v in row]
                    for row in grid
                ]

            signatures_out.append({
                "signature_index": sig.index,
                "pages": sig.pages,
                "is_remnant": sig.is_remnant,
                "creep_shift_mm": sig.creep_shift_mm,
                "fold": {
                    "type": req.fold_type,
                    "name": scheme.chinese_name,
                    "grid": [scheme.nx, scheme.ny],
                    "steps": flat.fold_steps,
                    "animation": flat.animation,
                },
                "press_fit": {
                    "sheet": req.press_sheet,
                    "sheet_mm": [fit.sheet_w, fit.sheet_h],
                    "cell_mm": [fit.trim_w, fit.trim_h],
                    "content_mm": [fit.content_w, fit.content_h],
                    "waste_mm": list(fit.waste_mm),
                    "gripper_mm": params["gripper_mm"],
                    "side_lay_mm": params["side_lay_mm"],
                    "bleed_mm": params["bleed_mm"],
                },
                "front_grid": grid_to_global(flat.front_grid),
                "back_grid": grid_to_global(flat.back_grid),
                "placements": placements,
            })

        return {
            "request": {
                "trim_size": req.trim_size,
                "content_pages": req.content_pages,
                "press_sheet": req.press_sheet,
                "binding": req.binding,
                "fold_type": req.fold_type,
                "signature_pages": req.signature_pages,
            },
            "summary": {
                "binding": plan.binding,
                "content_pages": plan.content_pages,
                "padded_pages": plan.padded_pages,
                "blank_pages": plan.blank_pages,
                "signature_count": len(plan.signatures),
                "signature_sizes": [s.pages for s in plan.signatures],
                "total_creep_mm": plan.total_creep_mm,
            },
            "warnings": plan.warnings,
            "signatures": signatures_out,
            "reference": {
                "press_sheets": list(PRESS_SHEETS.keys()),
                "trim_sizes": list(TRIM_SIZES.keys()),
            },
        }
