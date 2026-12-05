"""装订与帖序: 胶订叠帖 / 骑马订套帖, 非整帖拆小帖, 骑马订爬移补偿."""

from __future__ import annotations

from dataclasses import dataclass, field

from .presets import get_scheme


# ---------------------------------------------------------------------------
# 工艺默认参数 (常见国产/进口对开/全开机取值, 可在请求中覆盖)
# ---------------------------------------------------------------------------

DEFAULTS = {
    # 纸张
    "gsm": 80.0,                  # 书刊内页常用克重 g/m²
    "thickness_mm": None,         # 单张纸厚; None 时按 gsm/1000 估算
    # 版面余量 (mm)
    "bleed_mm": 3.0,              # 出血
    "gripper_mm": 10.0,           # 叼口 (咬口)
    "side_lay_mm": 8.0,           # 侧规定位边
    "trim_mm": 3.0,               # 成品裁切余量
    # 骑马订
    "max_saddle_sheets": 10,      # 单套骑马订最多帖数 (再厚要改胶订/PUR)
    "creep_per_sheet_mm": None,   # 每帖爬移; None 时按纸厚自动算
    "creep_mode": "spine",        # spine=内帖向书脊移; outer_trim=外帖向书口补
    # 胶订
    "perfect_milling_mm": 2.5,    # 铣背深度
}


@dataclass
class Signature:
    """一帖 (一张上机纸折成)."""

    index: int                          # 帖序号, 0-based
    pages: int                          # 本帖容量 (4/8/16/32)
    fold_type: str                      # right_angle / parallel
    # 本帖局部页码 (1..pages) -> 全书页码; None 表示补的空白页
    global_pages: list                  # [global or None, ...], 长度 pages
    is_remnant: bool = False            # 是否拆出来的小帖
    creep_shift_mm: float = 0.0         # 骑马订爬移 (向书脊为正)
    flat_layout: object = None          # FlatLayout, 由 service 填充


@dataclass
class BindingPlan:
    """整本书的拼帖方案."""

    binding: str                        # saddle / perfect
    content_pages: int                  # 工艺员输入的实际页数
    padded_pages: int                   # 补白后总页数 (4 的倍数)
    blank_pages: int
    signatures: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    total_creep_mm: float = 0.0


def _round_up_multiple_of_4(n: int) -> int:
    return n if n % 4 == 0 else n + (4 - n % 4)


def _split_signature_sizes(total_pages: int, target: int) -> list[int]:
    """把 total_pages 拆成若干帖容量.

    优先用 target (2 的幂) 大帖; 余量 r (4 的倍数) 单独成小帖.
    若余量为 0 则全为大帖; 若余量 < target 且 ≥4, 末帖为小帖.
    """
    sizes = []
    remaining = total_pages
    while remaining >= target:
        sizes.append(target)
        remaining -= target
    if remaining > 0:
        # remaining 必为 4 的倍数; 拆成不小于 4 的 2 的幂小帖
        r = remaining
        p = 4
        while r > 0:
            # 取不超过 r 的最大 2 的幂 (>=4)
            cand = 4
            while cand * 2 <= r:
                cand *= 2
            sizes.append(cand)
            r -= cand
    return sizes


# ---------------------------------------------------------------------------
# 胶订 (叠帖): 帖与帖首尾相接
# ---------------------------------------------------------------------------

def plan_perfect(content_pages: int, target_signature_pages: int = 16,
                 fold_type: str = "right_angle",
                 params: dict | None = None) -> BindingPlan:
    """胶订/锁线胶订: 叠帖, 帖序顺序排列, 无爬移."""
    params = {**DEFAULTS, **(params or {})}
    padded = _round_up_multiple_of_4(content_pages)
    blank = padded - content_pages
    sizes = _split_signature_sizes(padded, target_signature_pages)

    plan = BindingPlan(
        binding="perfect",
        content_pages=content_pages,
        padded_pages=padded,
        blank_pages=blank,
    )
    cursor = 1
    for i, size in enumerate(sizes):
        get_scheme(fold_type, size)  # 校验该帖容量可折
        globals_ = []
        for local in range(1, size + 1):
            g = cursor if cursor <= content_pages else None
            globals_.append(g)
            cursor += 1
        plan.signatures.append(
            Signature(
                index=i,
                pages=size,
                fold_type=fold_type,
                global_pages=globals_,
                is_remnant=(size < target_signature_pages),
            )
        )
    if blank:
        plan.warnings.append(
            f"实际页数 {content_pages} 非 4 的倍数, 末尾补 {blank} 个空白页 (总页 {padded})"
        )
    if any(s.is_remnant for s in plan.signatures):
        plan.warnings.append(
            "存在非整帖, 已拆出小帖: " +
            ", ".join(f"第{s.index + 1}帖 {s.pages}页" for s in plan.signatures if s.is_remnant)
        )
    return plan


# ---------------------------------------------------------------------------
# 骑马订 (套帖): 页码嵌套, 外帖包内帖
# ---------------------------------------------------------------------------

def plan_saddle(content_pages: int, signature_pages: int = 16,
                fold_type: str = "right_angle",
                params: dict | None = None) -> BindingPlan:
    """骑马订: 套帖. 每帖局部页 1..S 映射到全书嵌套页码, 并做爬移补偿.

    通用嵌套规则 (P=总页, S=帖容量, K=帖数, 第 k 帖 k=0 为最外帖):
    每帖局部页 p (1..S), 令 q=p-1:
      偶数局部页位置 (q 偶): global = 2*k + (q//2)*2*K + 1
      奇数局部页位置 (q 奇): global = P - 2*k - (q//2)*2*K
    该式保证每个全局页恰好出现一次, 且外帖页码小、内帖页码大 (套帖).
    """
    params = {**DEFAULTS, **(params or {})}
    padded = _round_up_multiple_of_4(content_pages)
    blank = padded - content_pages

    if padded % signature_pages != 0:
        # 骑马订要求总页数能被帖容量整除; 否则调整 (报错提示改帖容或胶订)
        raise ValueError(
            f"骑马订总页数 {padded} 不能被帖容量 {signature_pages} 整除; "
            "请调整帖容量或改用胶订"
        )
    n_sig = padded // signature_pages
    if n_sig > params["max_saddle_sheets"]:
        raise ValueError(
            f"骑马订帖数 {n_sig} 超过设备上限 {params['max_saddle_sheets']}, "
            "请改用胶订/PUR 或增大帖容量"
        )

    thickness = params["thickness_mm"] or params["gsm"] / 1000.0
    if params["creep_per_sheet_mm"] is not None:
        creep_per = params["creep_per_sheet_mm"]
    else:
        # 经验值: 每往里一帖, 书口多出约 1 个纸厚 (整帖厚度的位移)
        creep_per = thickness

    plan = BindingPlan(
        binding="saddle",
        content_pages=content_pages,
        padded_pages=padded,
        blank_pages=blank,
    )
    for k in range(n_sig):
        globals_ = []
        for p in range(1, signature_pages + 1):
            q = p - 1
            if q % 2 == 0:
                g = 2 * k + (q // 2) * 2 * n_sig + 1
            else:
                g = padded - 2 * k - (q // 2) * 2 * n_sig
            globals_.append(g if g <= content_pages else None)
        # 爬移: 最外帖 k=0 位移最大, 最内帖 k=n_sig-1 为 0
        shift = (n_sig - 1 - k) * creep_per
        if params["creep_mode"] == "outer_trim":
            shift = -shift  # 外帖向书口补偿时符号相反
        plan.signatures.append(
            Signature(
                index=k,
                pages=signature_pages,
                fold_type=fold_type,
                global_pages=globals_,
                creep_shift_mm=round(shift, 4),
            )
        )
        plan.total_creep_mm += shift
    plan.total_creep_mm = round(plan.total_creep_mm, 4)

    if blank:
        plan.warnings.append(
            f"实际页数 {content_pages} 非 4 的倍数, 末尾补 {blank} 个空白页 (总页 {padded})"
        )
    plan.warnings.append(
        f"骑马订爬移: 纸厚 {thickness:.4f}mm/张, 每帖 {creep_per:.4f}mm, "
        f"最外帖累计补偿 {plan.signatures[0].creep_shift_mm:.4f}mm "
        f"({'向书脊移' if params['creep_mode'] == 'spine' else '外帖向书口补'})"
    )
    return plan


def build_plan(binding: str, content_pages: int, signature_pages: int,
               fold_type: str = "right_angle", params: dict | None = None) -> BindingPlan:
    if binding == "saddle":
        return plan_saddle(content_pages, signature_pages, fold_type, params)
    if binding == "perfect":
        return plan_perfect(content_pages, signature_pages, fold_type, params)
    raise ValueError(f"未知装订方式: {binding}")
