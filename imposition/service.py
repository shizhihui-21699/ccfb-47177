# -*- coding: utf-8 -*-
"""
应用服务层：把工艺输入 → 帖规划 → 折页落版 → 上机纸布局 串成一次计算，
并输出前端可直接消费的 JSON 结构（全部使用内置类型，可直接 json.dumps）。
"""

from typing import Optional

from .fold import SignatureImposition
from .layout import SheetLayout, fit_sheet
from .params import (BINDINGS, FOLD_METHODS, PRESS_MARGINS, PRESS_SHEETS,
                     TRIM_SIZES, max_folds, paper_thickness)
from .planner import ImpositionPlan, plan_signatures


def _page_json(pg):
    return {
        "local_page": pg.local_page,
        "book_page": pg.book_page,
        "gx": pg.gx, "gy": pg.gy,
        "side": "front" if pg.side == 1 else "back",
        "rotation": pg.rotation,
        "blank": pg.book_page is None,
        "creep_dx": round(pg.creep_dx, 3),
        "creep_dy": round(pg.creep_dy, 3),
    }


def _view_json(view):
    out = []
    for row in view:
        out.append([None if cell is None else _page_json(cell) for cell in row])
    return out


def _imposition_json(imp: SignatureImposition):
    return {
        "folds": imp.folds,
        "grid_w": imp.grid_w,
        "grid_h": imp.grid_h,
        "fold_log": imp.fold_log,
        "fold_axes": imp.fold_axes,
        "front_view": _view_json(imp.front_view),
        "back_view": _view_json(imp.back_view),
        "snapshots": imp.snapshots,
        "pages": [_page_json(p) for p in imp.pages],
    }


def _layout_json(layout: SheetLayout):
    def plate(plate_obj):
        return {
            "side": "front" if plate_obj.side == 1 else "back",
            "sheet_w": round(plate_obj.sheet_w, 2),
            "sheet_h": round(plate_obj.sheet_h, 2),
            "rotated_sheet": plate_obj.rotated_sheet,
            "cells": [{
                "book_page": c.book_page,
                "local_page": c.local_page,
                "col": c.col, "row": c.row,
                "x": round(c.x, 2), "y": round(c.y, 2),
                "w": round(c.w, 2), "h": round(c.h, 2),
                "rotation": c.rotation,
                "blank": c.blank,
                "creep_dx": round(c.creep_dx, 3),
            } for c in plate_obj.cells],
        }
    return {
        "signature_index": layout.signature_index,
        "trim_w": layout.trim_w, "trim_h": layout.trim_h,
        "grid_w": layout.grid_w, "grid_h": layout.grid_h,
        "rotated_sheet": layout.rotated_sheet,
        "origin_x": round(layout.origin_x, 2),
        "origin_y": round(layout.origin_y, 2),
        "fit_ok": layout.fit_ok,
        "fit_messages": layout.fit_messages,
        "front": plate(layout.front),
        "back": plate(layout.back),
    }


def calculate(req: dict) -> dict:
    """
    请求字段：
      trim: 预设 key 或 'custom'；trim_w/trim_h 自定义尺寸
      pages: 成品页数
      sheet: 上机纸预设 key 或 custom；sheet_w/sheet_h
      binding: saddle/perfect/side/thread
      signature_size: 整帖页数 4/8/16/32
      method: right_angle/parallel_accordion/parallel_roll
      gsm: 纸张克重（决定纸厚与折数上限）
      gutter: 中缝 mm（默认 0）
      spine_side: left/right
    """
    # ---- 解析尺寸 -----------------------------------------------------------
    trim_key = req.get("trim", "16k")
    if trim_key == "custom":
        trim_w = float(req["trim_w"])
        trim_h = float(req["trim_h"])
    else:
        t = TRIM_SIZES[trim_key]
        trim_w, trim_h = float(t["w"]), float(t["h"])

    sheet_key = req.get("sheet", "597x889")
    if sheet_key == "custom":
        sheet_w = float(req["sheet_w"])
        sheet_h = float(req["sheet_h"])
    else:
        s = PRESS_SHEETS[sheet_key]
        sheet_w, sheet_h = float(s["w"]), float(s["h"])

    pages = int(req["pages"])
    binding = req.get("binding", "perfect")
    sig_size = int(req.get("signature_size", 16))
    method = req.get("method", "right_angle")
    gsm = float(req.get("gsm", 80))
    gutter = float(req.get("gutter", 0.0))
    spine_side = req.get("spine_side", "left")

    thickness = paper_thickness(gsm)
    warnings = []
    fold_cap = max_folds(gsm)               # 该纸允许的最大折数
    need_folds = sig_size.bit_length() - 2  # 帖页数 → 折数（16 页=3 折）
    if need_folds > fold_cap:
        warnings.append(
            f"{gsm:g}g 纸张偏厚，折页机单帖建议不超过 {2 ** (fold_cap + 1)} 页（{fold_cap} 折），"
            f"当前 {sig_size} 页帖需减帖或改用手工/刀式折")

    # ---- 规划 + 折页 --------------------------------------------------------
    plan: ImpositionPlan = plan_signatures(
        total_pages=pages, binding=binding,
        base_signature_size=sig_size, method=method,
        paper_thickness=thickness, spine_side=spine_side)

    # ---- 每帖上机布局 -------------------------------------------------------
    sig_json = []
    for i, sig in enumerate(plan.signatures):
        layout = fit_sheet(sig.imposed, i, trim_w, trim_h,
                           sheet_w, sheet_h, gutter=gutter)
        sig_json.append({
            "index": i,
            "size": sig.size,
            "fold_count": sig.fold_count,
            "nesting_depth": sig.nesting_depth,
            "is_partial": sig.is_partial,
            "blank_count": sig.blank_count,
            "notes": sig.notes,
            "book_pages": sig.book_pages,
            "imposition": _imposition_json(sig.imposed),
            "layout": _layout_json(layout),
        })

    all_warnings = warnings + plan.warnings
    # 版面适配警告汇总
    for sj in sig_json:
        all_warnings.extend(
            f"第{sj['index'] + 1}帖：{m}" for m in sj["layout"]["fit_messages"]
            if not sj["layout"]["fit_ok"])

    return {
        "ok": True,
        "inputs": {
            "trim_w": trim_w, "trim_h": trim_h,
            "sheet_w": sheet_w, "sheet_h": sheet_h,
            "pages": pages, "binding": binding,
            "binding_label": BINDINGS[binding]["label"],
            "signature_size": sig_size,
            "method": method,
            "method_label": FOLD_METHODS[method]["label"],
            "gsm": gsm, "paper_thickness": thickness,
            "gutter": gutter, "spine_side": spine_side,
            "margins": PRESS_MARGINS,
        },
        "summary": {
            "padded_pages": plan.padded_pages,
            "signature_count": len(plan.signatures),
            "creep_per_sig": round(plan.creep_per_sig, 3),
            "warnings": all_warnings,
        },
        "signatures": sig_json,
    }


def presets_payload() -> dict:
    """前端下拉框所需的静态预设数据。"""
    from .params import PAPER_THICKNESS
    return {
        "trim": TRIM_SIZES,
        "sheet": PRESS_SHEETS,
        "binding": BINDINGS,
        "method": FOLD_METHODS,
        "paper_thickness": {str(k): v for k, v in PAPER_THICKNESS.items()},
        "margins": PRESS_MARGINS,
    }
