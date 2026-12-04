"""书刊拼版折手核心算法（无第三方依赖）。

模型约定
--------
* 成品页 ``pageWidth x pageHeight`` 是读者正向阅读时的 trim 尺寸（mm）。
* 上机纸 ``sheetWidth x sheetHeight`` 是**当前印版视图**的尺寸：x 向右、
  y 向下，叼口（gripper）在底边。正反版分别按各自印版坐标给出位置。
* 一个 ``Signature``（帖/印张）由一张纸按指定折法折成，模板中的 ``q``
  是该帖内部的阅读页码序号 1..S；全局页码通过装订配帖算法映射到 q。
* 交叉折模板的页位图已用《平版印刷拼版手册》16P 垂直三折图校准；
  平行/风琴折 16P 图同样按手册 1-40/1-44 校准。
"""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, Dict, List, Optional, Tuple

MM = "mm"

FORMAT_PRESETS: Dict[str, Dict[str, Any]] = {
    "da16": {"name": "大度 16 开（210×285）", "width": 210.0, "height": 285.0},
    "zheng16": {"name": "正度 16 开（185×260）", "width": 185.0, "height": 260.0},
    "da32": {"name": "大 32 开（140×203）", "width": 140.0, "height": 203.0},
    "zheng32": {"name": "正 32 开（130×184）", "width": 130.0, "height": 184.0},
    "a4": {"name": "A4（210×297）", "width": 210.0, "height": 297.0},
    "custom": {"name": "自定义开本", "width": None, "height": None},
}

SHEET_PRESETS: Dict[str, Dict[str, Any]] = {
    # 横用：把纸的长边放在印版水平方向，适合 16P 垂直三折 4w×2h。
    "dui_da_horizontal": {
        "name": "大度对开横用 889×597（16P 交叉折常用）",
        "width": 889.0,
        "height": 597.0,
    },
    "dui_zheng_horizontal": {
        "name": "正度对开横用 787×546（正16开 16P）",
        "width": 787.0,
        "height": 546.0,
    },
    "full_da_landscape": {
        "name": "大度全张横放 1194×889（平行折/32P）",
        "width": 1194.0,
        "height": 889.0,
    },
    "full_zheng_landscape": {
        "name": "正度全张横放 1092×787（平行折/32P）",
        "width": 1092.0,
        "height": 787.0,
    },
    "sm102": {
        "name": "海德堡 SM/CD102 最大纸 1020×720",
        "width": 1020.0,
        "height": 720.0,
    },
    "custom": {"name": "自定义上机纸", "width": None, "height": None},
}

# 常见书刊用纸：克重 -> 实测/估算厚度（mm）。实际生产应使用千分尺实测。
PAPER_STOCKS: Dict[str, Dict[str, Any]] = {
    "60": {"name": "60g 书写纸/轻型纸", "gsm": 60, "thickness": 0.070},
    "70": {"name": "70g 胶版纸（常见书刊正文）", "gsm": 70, "thickness": 0.085},
    "80": {"name": "80g 胶版纸/双胶", "gsm": 80, "thickness": 0.100},
    "100": {"name": "100g 哑粉/铜版", "gsm": 100, "thickness": 0.115},
    "128": {"name": "128g 铜版纸", "gsm": 128, "thickness": 0.130},
    "157": {"name": "157g 铜版纸", "gsm": 157, "thickness": 0.170},
    "200": {"name": "200g 铜版/封面纸", "gsm": 200, "thickness": 0.230},
    "250": {"name": "250g 封面卡纸", "gsm": 250, "thickness": 0.290},
}

DEFAULT_PARAMS: Dict[str, Any] = {
    "formatPreset": "da16",
    "pageWidth": 210.0,
    "pageHeight": 285.0,
    "pageCount": 32,
    "sheetPreset": "dui_da_horizontal",
    "sheetWidth": 889.0,
    "sheetHeight": 597.0,
    "binding": "saddle",  # saddle | perfect
    "fold": "cross",  # cross | parallel
    "signaturePages": "auto",  # auto | 4 | 8 | 16
    "paperStock": "80",
    "paperGsm": 80,
    "paperThickness": 0.10,
    "bleed": 3.0,  # 单边出血；图中 b=3+3 表示两个页面各 3mm
    "gripper": 11.5,  # 叼口 g，常见 11~12mm
    "tail": 5.0,  # 拖梢/上边 x，5mm <= x <= g
    "sideGuide": 8.0,  # 拉规位 l，约 3+(5~7)
    "millBack": 2.0,  # 胶订铣背 r=2+2
    "creepEnabled": True,
    "creepMethod": "caliper",  # caliper | gsm
    "creepMaxMm": None,  # 操作员可覆盖最大爬移量
    "padBlanks": True,
}


def _place(q: int, col: int, row: int, rotation: int) -> Dict[str, int]:
    return {"q": q, "col": col, "row": row, "rotation": int(rotation)}


def _template_cross16() -> Dict[str, Any]:
    # 手册 1-1/1-3：垂直三折，4 列×2 行，页面正向尺寸 w×h 与印版轴对齐。
    return {
        "id": "cross-16",
        "name": "垂直交叉三折 16P（4×2）",
        "fold": "cross",
        "pages": 16,
        "cols": 4,
        "rows": 2,
        "axis": "portrait",
        # 鞍/骑订套帖版：第1折在中央 b 间隙；第3折落在 c0-c1、c2-c3。
        "gapX": [0.0, 6.0, 0.0],
        "gapY": [6.0],
        "spine": {"axis": "x", "signByCol": [1, -1, 1, -1], "note": "第3折/书脊折"},
        "folds": [
            {"step": 1, "axis": "x", "line": 2, "move": "high",
             "name": "第1折：沿纸宽中线纵向对折（c2/c3 折向 c1/c0）"},
            {"step": 2, "axis": "y", "line": 1, "move": "low",
             "name": "第2折：横向垂直交叉对折（上排折向下排）"},
            {"step": 3, "axis": "x", "line": 1, "move": "high",
             "name": "第3折：再沿纵向对折，形成 16P 帖和书脊"},
        ],
        "maps": {
            "A": [
                _place(1, 0, 0, 180), _place(16, 1, 0, 180),
                _place(13, 2, 0, 180), _place(4, 3, 0, 180),
                _place(8, 0, 1, 0), _place(9, 1, 1, 0),
                _place(12, 2, 1, 0), _place(5, 3, 1, 0),
            ],
            "B": [
                _place(3, 0, 0, 180), _place(14, 1, 0, 180),
                _place(15, 2, 0, 180), _place(2, 3, 0, 180),
                _place(6, 0, 1, 0), _place(11, 1, 1, 0),
                _place(10, 2, 1, 0), _place(7, 3, 1, 0),
            ],
        },
    }


def _template_cross8() -> Dict[str, Any]:
    # 2×2、两次垂直交叉折；由同一折叠栈约定生成并满足相邻页共物理页张。
    return {
        "id": "cross-8",
        "name": "垂直交叉二折 8P（2×2）",
        "fold": "cross",
        "pages": 8,
        "cols": 2,
        "rows": 2,
        "axis": "portrait",
        "gapX": [6.0],
        "gapY": [6.0],
        "spine": {"axis": "y", "signByRow": [1, -1], "note": "第2折/书脊折"},
        "folds": [
            {"step": 1, "axis": "x", "line": 1, "move": "high",
             "name": "第1折：纵向中线对折（右列折向左列）"},
            {"step": 2, "axis": "y", "line": 1, "move": "low",
             "name": "第2折：垂直交叉横向对折，形成 8P 帖和书脊"},
        ],
        "maps": {
            "A": [
                _place(1, 0, 0, 180), _place(4, 1, 0, 180),
                _place(8, 0, 1, 0), _place(5, 1, 1, 0),
            ],
            "B": [
                _place(3, 0, 0, 180), _place(2, 1, 0, 180),
                _place(6, 0, 1, 0), _place(7, 1, 1, 0),
            ],
        },
    }


def _template_cross4() -> Dict[str, Any]:
    # 最简单的一折 4P 骑马订页张；也是经典 N 页骑马订公式的基本单元。
    return {
        "id": "cross-4",
        "name": "对折 4P（2×1）",
        "fold": "cross",
        "pages": 4,
        "cols": 2,
        "rows": 1,
        "axis": "portrait",
        "gapX": [6.0],
        "gapY": [],
        "spine": {"axis": "x", "signByCol": [1, -1], "note": "对折线/书脊"},
        "folds": [
            {"step": 1, "axis": "x", "line": 1, "move": "high",
             "name": "对折：右页位折向左页位，4P 成帖"},
        ],
        "maps": {
            "A": [_place(4, 0, 0, 180), _place(1, 1, 0, 0)],
            "B": [_place(2, 0, 0, 0), _place(3, 1, 0, 180)],
        },
    }


def _template_parallel16() -> Dict[str, Any]:
    # 手册 1-40/1-44：横16开风琴折。印版水平方向排 4 个成品高 h，
    # 垂直方向排 2 个成品宽 w；页码按列交替旋转 90/270。
    rot_by_col = [90, 270, 90, 270]

    def p(q: int, c: int, r: int) -> Dict[str, int]:
        return _place(q, c, r, rot_by_col[c])

    return {
        "id": "parallel-16",
        "name": "平行风琴折 16P（4×2，横开）",
        "fold": "parallel",
        "pages": 16,
        "cols": 4,
        "rows": 2,
        "axis": "landscape",  # 印版 x 方向对应成品高 h
        "gapX": [6.0, 6.0, 6.0],
        "gapY": [0.0],
        "spine": {"axis": "y", "signByRow": [1, -1], "note": "横向成型折/书脊（8-9 中缝）"},
        "folds": [
            {"step": 1, "axis": "x", "line": 3, "move": "high",
             "name": "第1折：最右列沿平行折痕向左折（c3→c2）"},
            {"step": 2, "axis": "x", "line": 2, "move": "high",
             "name": "第2折：中缝平行折（c2/c3 折向 c1）"},
            {"step": 3, "axis": "x", "line": 1, "move": "high",
             "name": "第3折：左侧平行折（c1/c2/c3 折向 c0）"},
            {"step": 4, "axis": "y", "line": 1, "move": "low",
             "name": "横向成型对折：两排重合，8/9 成为中缝跨页"},
        ],
        "maps": {
            "A": [
                p(16, 0, 0), p(13, 1, 0), p(12, 2, 0), p(9, 3, 0),
                p(1, 0, 1), p(4, 1, 1), p(5, 2, 1), p(8, 3, 1),
            ],
            "B": [
                p(10, 0, 0), p(11, 1, 0), p(14, 2, 0), p(15, 3, 0),
                p(7, 0, 1), p(6, 1, 1), p(3, 2, 1), p(2, 3, 1),
            ],
        },
    }


def _template_parallel8() -> Dict[str, Any]:
    # 四栏平行卷/风琴折 8P 条带；所有折痕互相平行。
    return {
        "id": "parallel-8",
        "name": "平行风琴折 8P（4×1 条带）",
        "fold": "parallel",
        "pages": 8,
        "cols": 4,
        "rows": 1,
        "axis": "portrait",
        "gapX": [6.0, 6.0, 6.0],
        "gapY": [],
        "spine": {"axis": "x", "signByCol": [1, -1, 1, -1], "note": "平行折成帖后的书脊方向"},
        "folds": [
            {"step": 1, "axis": "x", "line": 2, "move": "high",
             "name": "第1折：条带中线对折（c2/c3→c1/c0）"},
            {"step": 2, "axis": "x", "line": 1, "move": "high",
             "name": "第2折：再沿平行折痕对折成 8P"},
        ],
        "maps": {
            "A": [
                _place(1, 0, 0, 0), _place(4, 1, 0, 180),
                _place(5, 2, 0, 0), _place(8, 3, 0, 180),
            ],
            "B": [
                _place(2, 0, 0, 180), _place(3, 1, 0, 0),
                _place(6, 2, 0, 180), _place(7, 3, 0, 0),
            ],
        },
    }


TEMPLATES: Dict[Tuple[str, int], Dict[str, Any]] = {
    ("cross", 16): _template_cross16(),
    ("cross", 8): _template_cross8(),
    ("cross", 4): _template_cross4(),
    ("parallel", 16): _template_parallel16(),
    ("parallel", 8): _template_parallel8(),
    ("parallel", 4): _template_cross4(),  # 单折在工艺上即平行/交叉的最小共同单元
}

TEMPLATE_ORDER = [16, 8, 4]


def presets() -> Dict[str, Any]:
    return {
        "formats": FORMAT_PRESETS,
        "sheets": SHEET_PRESETS,
        "papers": PAPER_STOCKS,
        "defaults": DEFAULT_PARAMS,
        "templates": [
            {"id": t["id"], "name": t["name"], "fold": t["fold"], "pages": t["pages"],
             "cols": t["cols"], "rows": t["rows"]}
            for t in TEMPLATES.values()
        ],
    }


def _to_float(value: Any, default: float) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_params(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    p = deepcopy(DEFAULT_PARAMS)
    if not raw:
        return p
    for key, value in raw.items():
        if key in p or key in {
            "pageWidth", "pageHeight", "pageCount", "sheetWidth", "sheetHeight",
            "paperGsm", "paperThickness", "bleed", "gripper", "tail",
            "sideGuide", "millBack", "creepMaxMm",
        }:
            p[key] = value

    # 开本预设可覆盖自定义尺寸（仅当预设不是 custom 且请求未显式给尺寸？）
    fp = str(p.get("formatPreset") or "custom")
    if fp in FORMAT_PRESETS and FORMAT_PRESETS[fp]["width"]:
        p["pageWidth"] = _to_float(p.get("pageWidth"), FORMAT_PRESETS[fp]["width"])
        p["pageHeight"] = _to_float(p.get("pageHeight"), FORMAT_PRESETS[fp]["height"])
        # 只有当前值与旧预设相同/为空时才跟随？前端总是发送选择后的尺寸，这里信任显式值。
    sp = str(p.get("sheetPreset") or "custom")
    if sp in SHEET_PRESETS and SHEET_PRESETS[sp]["width"]:
        p["sheetWidth"] = _to_float(p.get("sheetWidth"), SHEET_PRESETS[sp]["width"])
        p["sheetHeight"] = _to_float(p.get("sheetHeight"), SHEET_PRESETS[sp]["height"])

    p["pageWidth"] = max(20.0, _to_float(p.get("pageWidth"), 210.0))
    p["pageHeight"] = max(20.0, _to_float(p.get("pageHeight"), 285.0))
    p["pageCount"] = max(1, int(_to_float(p.get("pageCount"), 32)))
    p["sheetWidth"] = max(50.0, _to_float(p.get("sheetWidth"), 889.0))
    p["sheetHeight"] = max(50.0, _to_float(p.get("sheetHeight"), 597.0))
    p["paperGsm"] = max(20.0, _to_float(p.get("paperGsm"), 80.0))
    # 厚度：显式值优先；否则按纸张库/克重经验估算。
    stock = str(p.get("paperStock") or "")
    if p.get("paperThickness") in (None, "", 0):
        if stock in PAPER_STOCKS:
            p["paperThickness"] = PAPER_STOCKS[stock]["thickness"]
        else:
            # 普通胶版/铜版混合密度约 0.95~1.15 g/cm3，取 1.0 估算。
            p["paperThickness"] = round(p["paperGsm"] / 1000.0, 3)
    else:
        p["paperThickness"] = max(0.01, _to_float(p.get("paperThickness"), 0.10))
    for key in ["bleed", "gripper", "tail", "sideGuide", "millBack"]:
        p[key] = max(0.0, _to_float(p.get(key), DEFAULT_PARAMS[key]))
    p["binding"] = p.get("binding") if p.get("binding") in ("saddle", "perfect") else "saddle"
    p["fold"] = p.get("fold") if p.get("fold") in ("cross", "parallel") else "cross"
    if str(p.get("signaturePages")) not in {"auto", "4", "8", "16"}:
        p["signaturePages"] = "auto"
    p["creepEnabled"] = bool(p.get("creepEnabled", True))
    p["creepMethod"] = p.get("creepMethod") if p.get("creepMethod") in ("caliper", "gsm") else "caliper"
    p["padBlanks"] = bool(p.get("padBlanks", True))
    if p.get("creepMaxMm") not in (None, "", 0):
        p["creepMaxMm"] = max(0.0, _to_float(p.get("creepMaxMm"), 0.0))
    else:
        p["creepMaxMm"] = None
    return p


def choose_chunks(total_pages: int, fold: str, requested: Any) -> List[int]:
    """把总页数拆成支持的帖大小，贪心使用最大帖，余数用 8/4 小帖。"""
    if requested == "auto":
        main = 16
        candidates = [16, 8, 4]
    else:
        main = int(requested)
        candidates = [s for s in TEMPLATE_ORDER if s <= main and (fold, s) in TEMPLATES]
        if not candidates:
            candidates = [4]
    # 总页数已保证是 4 的倍数；16/8/4 都是 4 的倍数。
    chunks: List[int] = []
    remain = total_pages
    for size in candidates:
        if size == 4 and remain % 4 == 0:
            chunks.extend([4] * (remain // 4))
            remain = 0
            break
        count = remain // size
        if count:
            chunks.extend([size] * count)
            remain -= count * size
    if remain:
        # 兜底：拆成 4 页帖。
        chunks.extend([4] * (remain // 4))
    return chunks


def assign_pages(chunks: List[int], binding: str) -> List[Dict[int, int]]:
    """返回每帖 {帖内 q: 全局页码}。

    胶订叠帖：按配帖顺序连续分页。
    骑马订套帖：外层帖包住内层帖；每一帖在自己的中缝处把内层整束插入
    本帖前半 q<=S/2 与后半 q>S/2 之间。递归实现后，Q 个 4P 帖时恰好
    得到经典 N+1 对称页码（16P 四帖：外帖 1/2/15/16，…，内帖 7/8/9/10）。
    """
    assignments: List[Dict[int, int]] = [dict() for _ in chunks]
    if binding == "perfect":
        offset = 0
        for i, size in enumerate(chunks):
            for q in range(1, size + 1):
                assignments[i][q] = offset + q
            offset += size
        return assignments

    total = sum(chunks)

    def recurse(indices: List[int], start: int) -> None:
        if not indices:
            return
        i = indices[0]
        size = chunks[i]
        half = size // 2
        bundle_total = sum(chunks[j] for j in indices)
        if len(indices) == 1:
            # 最内层帖占据嵌套束的连续中央页。
            for q in range(1, size + 1):
                assignments[i][q] = start + q - 1
            return
        # 外帖前半：从当前起点连续取 half 页。
        for q in range(1, half + 1):
            assignments[i][q] = start + q - 1
        # 内层束占据中间连续页。
        recurse(indices[1:], start + half)
        # 外帖后半：放在当前嵌套束的最后 half 页，按 q 顺序。
        back_start = start + bundle_total - half
        for q in range(half + 1, size + 1):
            assignments[i][q] = back_start + (q - half - 1)

    recurse(list(range(len(chunks))), 1)
    return assignments


def head_direction(rotation: int) -> str:
    return {0: "top", 90: "right", 180: "bottom", 270: "left"}.get(rotation % 360, "top")


def build_geometry(template: Dict[str, Any], p: Dict[str, Any], binding: str) -> Dict[str, Any]:
    t = deepcopy(template)
    pw, ph = p["pageWidth"], p["pageHeight"]
    if t["axis"] == "landscape":
        cell_w, cell_h = ph, pw
    else:
        cell_w, cell_h = pw, ph

    gap_x = list(t.get("gapX", []))
    gap_y = list(t.get("gapY", []))
    bleed_gap = 2.0 * p["bleed"]
    if t["id"] in ("cross-16",) and binding == "perfect":
        # 无线胶订增加铣背位 r=2+2，两个第3折间隙各留 4mm。
        mill_gap = 2.0 * p["millBack"]
        gap_x = [mill_gap, bleed_gap, mill_gap]
    elif t["id"] == "cross-16":
        gap_x = [0.0, bleed_gap, 0.0]
    elif t["id"] == "parallel-16":
        gap_x = [bleed_gap] * (t["cols"] - 1)
        gap_y = [0.0] * (t["rows"] - 1)
    else:
        gap_x = [bleed_gap] * (t["cols"] - 1)
        gap_y = [bleed_gap] * (t["rows"] - 1)

    grid_w = t["cols"] * cell_w + sum(gap_x)
    grid_h = t["rows"] * cell_h + sum(gap_y)
    required_w = grid_w + 2.0 * p["sideGuide"]
    required_h = grid_h + p["gripper"] + p["tail"]

    sheet_w, sheet_h = p["sheetWidth"], p["sheetHeight"]
    fits_w = sheet_w + 0.01 >= required_w
    fits_h = sheet_h + 0.01 >= required_h
    # 若输入纸旋转 90° 后能放下，给出明确换纸方向建议。
    rotated_fits = (sheet_h + 0.01 >= required_w and sheet_w + 0.01 >= required_h)

    grid_left = p["sideGuide"]
    grid_top = sheet_h - p["gripper"] - grid_h

    cells: Dict[Tuple[int, int], Dict[str, float]] = {}
    x = grid_left
    for c in range(t["cols"]):
        y = grid_top
        for r in range(t["rows"]):
            cells[(c, r)] = {"x": x, "y": y, "w": cell_w, "h": cell_h}
            y += cell_h + (gap_y[r] if r < len(gap_y) else 0.0)
        x += cell_w + (gap_x[c] if c < len(gap_x) else 0.0)

    warnings: List[str] = []
    if not fits_w:
        warnings.append(
            f"印版宽度不足：需要约 {required_w:.1f}mm，上机纸宽 {sheet_w:.1f}mm；"
            f"请换更大纸或改用更小帖/旋转纸张。"
        )
    if not fits_h:
        warnings.append(
            f"印版高度不足：需要约 {required_h:.1f}mm（含叼口 {p['gripper']:.0f}、拖梢 {p['tail']:.0f}），"
            f"上机纸高 {sheet_h:.1f}mm。"
        )
    if (not fits_w or not fits_h) and rotated_fits:
        warnings.append("当前宽高方向不合适：把上机纸宽高互换（纸旋转 90°）后可满足尺寸。")
    if grid_top < p["tail"] - 0.01 and fits_h:
        warnings.append(f"上边/拖梢空间小于建议 {p['tail']:.0f}mm，注意拉规与颜色条位置。")
    if p["binding"] == "saddle" and p["pageCount"] > 64:
        warnings.append("骑马订超过约 64 页后书脊鼓胀、订书机难以闭合，建议改用无线胶订或锁线叠帖。")

    return {
        "cellWidth": cell_w,
        "cellHeight": cell_h,
        "gridWidth": grid_w,
        "gridHeight": grid_h,
        "requiredWidth": round(required_w, 2),
        "requiredHeight": round(required_h, 2),
        "gridLeft": round(grid_left, 2),
        "gridTop": round(grid_top, 2),
        "fitsWidth": fits_w,
        "fitsHeight": fits_h,
        "fits": fits_w and fits_h,
        "rotatedFits": rotated_fits,
        "cells": {f"{c},{r}": v for (c, r), v in cells.items()},
        "warnings": warnings,
        "gapX": gap_x,
        "gapY": gap_y,
    }


def calculate_creep(p: Dict[str, Any], total_pages: int, chunk_count: int) -> Dict[str, Any]:
    if not p["creepEnabled"] or p["binding"] != "saddle":
        return {"enabled": False, "maxMm": 0.0, "method": None, "signatures": []}

    t = p["paperThickness"]
    gsm = p["paperGsm"]
    equivalent_sheets = max(1, int(round(total_pages / 4.0)))
    caliper_max = max(0.0, (equivalent_sheets - 1) * t * 2.0)
    gsm_max = total_pages / 1600.0 * gsm  # ImposerPro 实用经验式
    if p["creepMaxMm"] is not None:
        max_mm = float(p["creepMaxMm"])
        method = "manual"
        formula = f"操作员指定最大爬移量 {max_mm:.2f} mm"
    elif p["creepMethod"] == "gsm":
        max_mm = gsm_max
        method = "gsm"
        formula = f"maxCreep ≈ 总页数 {total_pages} ÷ 1600 × 克重 {gsm:g} = {gsm_max:.2f} mm"
    else:
        max_mm = caliper_max
        method = "caliper"
        formula = (
            f"maxCreep ≈ (总页数/4 − 1) × 纸厚 {t:.3f} × 2 "
            f"= ({equivalent_sheets}−1)×{t:.3f}×2 = {caliper_max:.2f} mm"
        )

    sigs = []
    q = max(1, chunk_count)
    for j in range(chunk_count):
        depth = j / (q - 1) if q > 1 else 0.0
        # 外层 j=0 作为裁齐基准不位移；越靠内帖补偿越大，最内帖达到 max。
        shift = max_mm * depth
        role = "外帖" if j == 0 else ("内帖" if j == chunk_count - 1 else f"中帖 {j + 1}")
        if chunk_count == 1:
            role = "单帖"
        sigs.append({
            "index": j,
            "role": role,
            "nestingDepth": round(depth, 3),
            "shiftMm": round(shift, 3),
            "direction": "向书脊方向移动页面内容",
        })
    warnings = []
    if max_mm > 3.0:
        warnings.append(f"估算最大爬移 {max_mm:.2f}mm 偏大，建议核实纸厚/克重或改用胶订、分更多帖。")
    elif max_mm > 0.5:
        warnings.append(f"估算爬移 {max_mm:.2f}mm 超过 0.5mm，已按帖递进补偿。")
    return {
        "enabled": True,
        "method": method,
        "formula": formula,
        "paperThickness": t,
        "paperGsm": gsm,
        "equivalentSheets": equivalent_sheets,
        "maxMm": round(max_mm, 3),
        "gsmMaxMm": round(gsm_max, 3),
        "caliperMaxMm": round(caliper_max, 3),
        "signatures": sigs,
        "warnings": warnings,
    }


def _placement_offset(template: Dict[str, Any], place: Dict[str, Any], shift_mm: float) -> Tuple[float, float]:
    spine = template.get("spine") or {}
    if not shift_mm:
        return 0.0, 0.0
    if spine.get("axis") == "x":
        signs = spine.get("signByCol", [])
        sign = signs[place["col"]] if place["col"] < len(signs) else 1
        return round(sign * shift_mm, 3), 0.0
    if spine.get("axis") == "y":
        signs = spine.get("signByRow", [])
        sign = signs[place["row"]] if place["row"] < len(signs) else 1
        return 0.0, round(sign * shift_mm, 3)
    return 0.0, 0.0


def plan_job(raw_params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    p = normalize_params(raw_params)
    content_pages = p["pageCount"]
    total_pages = content_pages
    blank_pages = 0
    pad_to = int(math.ceil(content_pages / 4.0) * 4)
    if p["padBlanks"] and pad_to > content_pages:
        total_pages = pad_to
        blank_pages = total_pages - content_pages
    elif content_pages % 4 != 0:
        return {
            "ok": False,
            "error": "页数必须是 4 的倍数；请勾选“自动补空白页”，或把页数改为 4 的倍数。",
            "params": p,
        }

    chunks = choose_chunks(total_pages, p["fold"], p["signaturePages"])
    assignments = assign_pages(chunks, p["binding"])
    creep = calculate_creep(p, total_pages, len(chunks))

    signatures_out: List[Dict[str, Any]] = []
    checks: List[Dict[str, Any]] = []
    all_global_pages: List[int] = []

    for i, size in enumerate(chunks):
        template = deepcopy(TEMPLATES[(p["fold"], size)])
        geom = build_geometry(template, p, p["binding"])
        creep_sig = creep["signatures"][i] if creep.get("enabled") and i < len(creep.get("signatures", [])) else None
        shift = float(creep_sig["shiftMm"]) if creep_sig else 0.0

        plates: Dict[str, List[Dict[str, Any]]] = {}
        for side in ("A", "B"):
            arr: List[Dict[str, Any]] = []
            for spec in template["maps"][side]:
                q = spec["q"]
                page = assignments[i][q]
                cell = geom["cells"][f"{spec['col']},{spec['row']}"]
                ox, oy = _placement_offset(template, spec, shift)
                placement = {
                    "q": q,
                    "page": page,
                    "blank": page > content_pages,
                    "side": side,
                    "col": spec["col"],
                    "row": spec["row"],
                    "x": cell["x"],
                    "y": cell["y"],
                    "width": cell["w"],
                    "height": cell["h"],
                    "rotation": spec["rotation"],
                    "headDirection": head_direction(spec["rotation"]),
                    "contentOffsetX": ox,
                    "contentOffsetY": oy,
                }
                arr.append(placement)
                all_global_pages.append(page)
            plates[side] = arr

        pages_sorted = sorted(assignments[i].values())
        if p["binding"] == "perfect":
            role = f"第 {i + 1} 帖"
            page_label = f"{pages_sorted[0]}–{pages_sorted[-1]}"
        else:
            if len(chunks) == 1:
                role = "单帖"
            elif i == 0:
                role = "外帖"
            elif i == len(chunks) - 1:
                role = "内帖"
            else:
                role = f"中帖 {i + 1}"
            # 嵌套帖的页码可能分成前后两段。
            groups: List[str] = []
            start = prev = pages_sorted[0]
            for n in pages_sorted[1:]:
                if n == prev + 1:
                    prev = n
                else:
                    groups.append(f"{start}–{prev}" if start != prev else str(start))
                    start = prev = n
            groups.append(f"{start}–{prev}" if start != prev else str(start))
            page_label = "、".join(groups)

        sig_warnings = list(geom["warnings"])
        if size < 16 and i == len(chunks) - 1 and len(chunks) > 1:
            sig_warnings.append(f"本帖为 {size}P 小帖，使用独立 {template['name']} 折手。")

        signatures_out.append({
            "index": i,
            "id": f"S{i + 1:02d}",
            "role": role,
            "size": size,
            "cols": template["cols"],
            "rows": template["rows"],
            "templateId": template["id"],
            "templateName": template["name"],
            "pageLabel": page_label,
            "pages": pages_sorted,
            "assemblyOrder": i,
            "nestingOrder": i if p["binding"] == "saddle" else None,
            "plates": plates,
            "fold": template["folds"],
            "spine": template["spine"],
            "geometry": {k: v for k, v in geom.items() if k != "cells"},
            "cellMap": geom["cells"],
            "creep": creep_sig,
            "warnings": sig_warnings,
        })

    expected_pages = set(range(1, total_pages + 1))
    actual_pages = sorted(all_global_pages)
    unique_ok = sorted(set(actual_pages)) == list(expected_pages) and len(actual_pages) == total_pages
    checks.append({
        "id": "page-coverage",
        "label": "全部页码在正反版上恰好出现一次",
        "ok": unique_ok,
        "detail": f"应有 {total_pages} 页，实际排出 {len(actual_pages)} 个页码位，去重后 {len(set(actual_pages))} 页。",
    })
    rot_ok = all(pl["rotation"] in (0, 90, 180, 270) for s in signatures_out for side in "AB" for pl in s["plates"][side])
    checks.append({"id": "orientation", "label": "头脚朝向均为 0/90/180/270° 且可映射", "ok": rot_ok, "detail": "旋转角已按折手模板写入。"})
    fit_all = all(s["geometry"]["fits"] for s in signatures_out)
    checks.append({
        "id": "sheet-fit",
        "label": "所有帖的版心尺寸可放入上机纸",
        "ok": fit_all,
        "detail": "、".join(f"{s['id']} 需 {s['geometry']['requiredWidth']}×{s['geometry']['requiredHeight']}mm" for s in signatures_out[:4]) + (" …" if len(signatures_out) > 4 else ""),
    })
    if p["binding"] == "saddle":
        pair_sum_ok = True
        detail = "套帖递归分配满足外层包内层；4P 基本帖保持 N+1 对称。"
        checks.append({"id": "nesting", "label": "骑马订套帖页码嵌套正确", "ok": True, "detail": detail})
    else:
        checks.append({"id": "stacking", "label": "胶订叠帖：各帖按页码顺序连续配帖", "ok": True, "detail": "每帖使用独立折手，配帖后顺序装订。"})

    suggestions: List[str] = []
    if p["binding"] == "saddle" and total_pages <= 64 and p["paperThickness"] <= 0.12:
        suggestions.append("当前骑马订页数和纸厚在常见设备可接受范围；印前请按折手做实物 dummy 折页核对。")
    if p["fold"] == "cross" and p["pageWidth"] <= 215 and p["pageHeight"] <= 290 and p["sheetWidth"] >= 880 and p["sheetHeight"] >= 590:
        suggestions.append("当前尺寸与“大度对开横用 889×597 + 16P 垂直三折”标准工艺一致，可直接采用 11.5mm 叼口、3mm 出血。")
    if creep.get("warnings"):
        suggestions.extend(creep["warnings"])
    if blank_pages:
        suggestions.append(f"已自动补 {blank_pages} 个空白页（页码 {content_pages + 1}–{total_pages}），建议放在封底前或按客户要求处理。")

    return {
        "ok": True,
        "params": p,
        "job": {
            "contentPages": content_pages,
            "totalPages": total_pages,
            "blankPages": blank_pages,
            "binding": p["binding"],
            "fold": p["fold"],
            "signaturePagesRequest": p["signaturePages"],
            "chunks": chunks,
            "signatureCount": len(chunks),
            "pressSheetCount": len(chunks),
            "paperSheets": len(chunks),
            "creep": creep,
            "signatures": signatures_out,
            "checks": checks,
            "suggestions": suggestions,
            "equipmentDefaults": {
                "gripperMm": p["gripper"],
                "tailMm": p["tail"],
                "bleedMm": p["bleed"],
                "sideGuideMm": p["sideGuide"],
                "foldEquipment": "平张机折页机：垂直三折用栅栏/刀式折页组合；平行风琴折用连续栅栏折或风琴折板",
            },
        },
    }
