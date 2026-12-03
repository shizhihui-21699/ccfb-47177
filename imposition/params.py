# -*- coding: utf-8 -*-
"""
印刷工艺参数库（按常见国产/进口对开、四开单张纸胶印机经验取值）
单位均为毫米。实际生产以本厂设备说明书与施工单为准。
"""

# 常见成品开本（宽 × 高），竖开本
TRIM_SIZES = {
    "A4": {"w": 210, "h": 297, "label": "A4（大16开近似）"},
    "A5": {"w": 148, "h": 210, "label": "A5（大32开近似）"},
    "16k": {"w": 185, "h": 260, "label": "正16开 185×260"},
    "32k": {"w": 130, "h": 185, "label": "正32开 130×185"},
    "big16k": {"w": 210, "h": 285, "label": "大16开 210×285"},
    "big32k": {"w": 140, "h": 203, "label": "大32开 140×203"},
    "24k": {"w": 170, "h": 240, "label": "24开 170×240"},
    "custom": {"w": None, "h": None, "label": "自定义"},
}

# 常见上机纸（全张/对开/四开），短边 × 长边
PRESS_SHEETS = {
    "787x1092": {"w": 787, "h": 1092, "label": "正度全张 787×1092"},
    "889x1194": {"w": 889, "h": 1194, "label": "大度全张 889×1194"},
    "597x889":  {"w": 597, "h": 889,  "label": "大度对开 597×889"},
    "546x787":  {"w": 546, "h": 787,  "label": "正度对开 546×787"},
    "444x597":  {"w": 444, "h": 597,  "label": "大度四开 444×597"},
    "393x546":  {"w": 393, "h": 546,  "label": "正度四开 393×546"},
    "custom":   {"w": None, "h": None, "label": "自定义"},
}

# 常见纸张克重 → 单张厚度（mm）。厚度 ≈ 克重 / (密度×1000)，
# 胶版纸密度约 1.1~1.2，铜版纸约 1.2~1.3；此处取车间常用经验值。
PAPER_THICKNESS = {
    60:  0.060,   # 轻型书写纸
    70:  0.075,   # 双胶纸 70g
    80:  0.085,   # 双胶纸 80g
    100: 0.095,   # 双胶/轻涂 100g
    105: 0.090,   # 铜版 105g
    128: 0.110,   # 铜版 128g
    157: 0.135,   # 铜版 157g
    200: 0.175,   # 铜版 200g
    250: 0.220,   # 铜版/白卡 250g
    300: 0.280,   # 白卡 300g
}

# 折页机单帖最大折数的经验限制（普通栅栏/刀式混合折页机）
MAX_FOLDS_BY_GSM = [
    (0, 120, 4),    # 薄纸最多 4 折（32 页帖）
    (120, 200, 3),  # 中等厚度最多 3 折（16 页帖）
    (200, 999, 2),  # 厚纸最多 2 折（8 页帖）
]

# 单张纸胶印机常见余量（mm）
PRESS_MARGINS = {
    "gripper": 10.0,        # 咬口（前规叼纸边）
    "side_lay": 6.0,        # 侧规边
    "tail": 8.0,            # 拖梢
    "trim_min": 3.0,        # 最小出血/裁切口
    "gutter": 0.0,          # 成品拼版默认不留中缝（共刀切），精装/锁线可设 3~6mm
}

# 装订方式元数据
BINDINGS = {
    "saddle":  {"label": "骑马订", "nested": True},
    "perfect": {"label": "无线胶订", "nested": False},
    "thread":  {"label": "锁线胶订", "nested": False},
    "side":    {"label": "平订/铁丝订", "nested": False},
}

FOLD_METHODS = {
    "right_angle":        {"label": "垂直交叉折（书刊主流）"},
    "parallel_accordion": {"label": "平行风琴折（折页/地图/拉页）"},
    "parallel_roll":      {"label": "平行包心折（卷心折）"},
}


def paper_thickness(gsm: float) -> float:
    """按克重取纸厚，表中没有就线性插值/外推。"""
    keys = sorted(PAPER_THICKNESS)
    if gsm in PAPER_THICKNESS:
        return PAPER_THICKNESS[gsm]
    for lo, hi in zip(keys, keys[1:]):
        if lo < gsm < hi:
            t0, t1 = PAPER_THICKNESS[lo], PAPER_THICKNESS[hi]
            return round(t0 + (t1 - t0) * (gsm - lo) / (hi - lo), 3)
    # 外推：按约 0.0009 mm/(g/m²) 的平均斜率
    base = PAPER_THICKNESS[keys[0]] if gsm < keys[0] else PAPER_THICKNESS[keys[-1]]
    k0 = keys[0] if gsm < keys[0] else keys[-1]
    return round(base + 0.0009 * (gsm - k0), 3)


def max_folds(gsm: float) -> int:
    for lo, hi, n in MAX_FOLDS_BY_GSM:
        if lo <= gsm < hi:
            return n
    return 3
