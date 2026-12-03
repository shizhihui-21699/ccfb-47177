# -*- coding: utf-8 -*-
"""
书帖规划器
==========

根据装订方式把全书页码分配到各个书帖：

* 胶订 perfect / 锁线 thread / 平订 side：叠帖。各帖独立，页码顺序平铺，
  帖与帖在书脊处铣背（胶订）或穿线（锁线）连成书芯。
* 骑马订 saddle：套帖。所有帖从外到内嵌套，最外帖放全书最前与最后的页码，
  页码在帖间“嵌套”。
* 页数不是整帖倍数时拆小帖：骑马订小帖在最内侧，胶订小帖在末尾；
  不足 4 的倍数部分补空白页（印版上仍占位，标注 blank）。
* 骑马订计算爬移 creep：内帖整体向书脊方向平移，补偿折后书口外涨。

骑马订页码映射的严格推导
------------------------
K 个帖嵌套，帖 d 自身有 L_d 个叶片（=页数/2）。所有帖按“外→内”嵌套后，
书口处全局叶片(leaf)的物理顺序按层级交替：
  层级 0：帖0, 帖1, ..., 帖K-1（外半，顺序）
  层级 1：帖K-1, ..., 帖1, 帖0（内半，反序）
  层级 2：帖0, 帖1, ...（再顺序）……
叶片数少的小帖在自身层级耗尽后自然退出。
全局第 g 个叶片（0 起）携带书页 (2g+1, 2g+2)。
例：16 页 4 个 4 页帖 → 帖0={1,2,15,16}，帖1={3,4,13,14}，
帖2={5,6,11,12}，帖3={7,8,9,10}，与经典套帖版式一致。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .fold import SignatureImposition, impose_signature


@dataclass
class SignaturePlan:
    index: int                       # 从 0 开始
    size: int                        # 本帖页数（含空白页），必为 4 的倍数
    fold_count: int
    nesting_depth: int               # 套帖深度：0=最外帖（骑马订用）
    imposed: Optional[SignatureImposition] = None
    book_pages: List[Optional[int]] = field(default_factory=list)  # 下标=局部页码
    is_partial: bool = False
    blank_count: int = 0
    notes: List[str] = field(default_factory=list)


@dataclass
class ImpositionPlan:
    binding: str
    total_pages: int
    padded_pages: int
    base_signature_size: int
    signatures: List[SignaturePlan]
    creep_per_sig: float
    warnings: List[str] = field(default_factory=list)


def _folds_for(size: int) -> int:
    """
    帖页数 → 折数。f 折帖每面 2^f 个面板、正反两面共 2^(f+1) 页：
    4→1 折, 8→2 折, 16→3 折, 32→4 折, 64→5 折。
    """
    n = size.bit_length() - 1          # n = log2(size)，页数 = 2^n
    if (1 << n) != size or n < 2:
        raise ValueError(f"书帖页数必须是 4/8/16/32/64，收到 {size}")
    return n - 1


def plan_signatures(total_pages: int,
                    binding: str,
                    base_signature_size: int = 16,
                    method: str = "right_angle",
                    paper_thickness: float = 0.08,
                    spine_side: str = "left") -> ImpositionPlan:
    """
    规划全书书帖并完成每个帖的折页落版。

    total_pages:          全书成品页数（不足整帖自动补空白页凑 4 的倍数）
    binding:              saddle=骑马订, perfect=胶订, side=平订, thread=锁线
    base_signature_size:  标准整帖页数，常见 16（3 折）/ 32（4 折）/ 8（2 折）
    method:               right_angle / parallel_accordion / parallel_roll
    paper_thickness:      单张纸厚度 mm，用于骑马订爬移
    spine_side:           书脊侧 left/right，决定爬移方向
    """
    warnings: List[str] = []
    if total_pages <= 0:
        raise ValueError("页数必须为正整数")
    if base_signature_size not in (4, 8, 16, 32, 64):
        raise ValueError("整帖页数应为 4/8/16/32/64")
    if binding not in ("saddle", "perfect", "side", "thread"):
        raise ValueError("装订方式应为 saddle/perfect/side/thread")

    padded = ((total_pages + 3) // 4) * 4
    blank_total = padded - total_pages
    if blank_total:
        warnings.append(
            f"成品 {total_pages} 页不是 4 的倍数，补 {blank_total} 个空白页凑版（按 {padded} 页排）")

    full_sigs, remainder = divmod(padded, base_signature_size)

    # ---- 拆帖 ---------------------------------------------------------------
    if binding == "saddle":
        # 小帖在最内侧：序列按“内→外”记录，后面统一反转
        sizes_inner_first = ([remainder] if remainder else []) \
            + [base_signature_size] * full_sigs
        if remainder:
            warnings.append(
                f"骑马订：零头 {remainder} 页拆为最内侧小帖（{_folds_for(remainder)} 折）")
        sizes_outer_first = list(reversed(sizes_inner_first))
    else:
        sizes_outer_first = [base_signature_size] * full_sigs
        if remainder:
            sizes_outer_first.append(remainder)
            warnings.append(
                f"{binding}：零头 {remainder} 页作为末尾小帖（{_folds_for(remainder)} 折），"
                "也可改做插页/搭帖处理")

    # ---- 骑马订爬移工艺参数 -------------------------------------------------
    if binding == "saddle":
        creep_per_sig = paper_thickness       # 每内一帖补偿约一张纸厚
        if len(sizes_outer_first) > 6:
            warnings.append(
                f"骑马订 {len(sizes_outer_first)} 帖偏多，书脊易鼓泡；"
                "一般 96 页以上建议改锁线或胶订")
        total_creep = creep_per_sig * (len(sizes_outer_first) - 1)
        if total_creep > 2.0:
            warnings.append(
                f"累计爬移 {total_creep:.2f}mm 较大，内帖书口裁切量需打样复核")
    else:
        creep_per_sig = 0.0

    # ---- 局部页码 → 全书页码 映射 -------------------------------------------
    if binding == "saddle":
        leaf_map = _saddle_leaf_stream(sizes_outer_first)   # (深度, panel序号) -> 全局叶g
        plans: List[SignaturePlan] = []
        for depth, sz in enumerate(sizes_outer_first):
            book: List[Optional[int]] = [None] * (sz + 1)
            # 每个 panel = 一个物理叶 = 两个槽位：奇槽(纸正面)放前侧页，
            # 偶槽(纸反面)放后侧页。全局叶 g 携带 (2g+1, padded-2g)。
            for j in range(sz // 2):
                g = leaf_map[(depth, j)]
                front_page = 2 * g + 1
                back_page = padded - 2 * g
                book[2 * j + 1] = front_page if front_page <= total_pages else None
                book[2 * j + 2] = back_page if back_page <= total_pages else None
            plans.append(_build_sig(depth, sz, binding, method, creep_per_sig,
                                    spine_side, book, base_signature_size))
    else:
        plans = []
        cursor = 1
        for idx, sz in enumerate(sizes_outer_first):
            book = [None] + [cursor + k if cursor + k <= total_pages else None
                             for k in range(sz)]
            plans.append(_build_sig(0, sz, binding, method, 0.0,
                                    spine_side, book, base_signature_size))
            cursor += sz

    return ImpositionPlan(
        binding=binding, total_pages=total_pages, padded_pages=padded,
        base_signature_size=base_signature_size, signatures=plans,
        creep_per_sig=creep_per_sig, warnings=warnings)


def _saddle_leaf_stream(sizes_outer_first: List[int]) -> Dict[tuple, int]:
    """
    套帖嵌套后的物理叶流（等长帖与小帖统一处理），
    返回 {(帖d, 帖内panel序号j): 全局叶g}，g 连续覆盖 0..G-1。

    一帖 f 折有 2^f 个 panel，折后每个 panel 即叠堆中的一个物理叶（正反两面），
    故帖 d 的叶数 L_d = 页数/2。嵌套按叶位置 j 从书口向书心分层：同一层内，
    各帖按外→内（d 递增）出现；叶数不足的小帖在 j≥L_d 后缺席。
    全局第 g 叶携带前侧页 2g+1、后侧页 padded-2g。

    等长 K 帖时退化为闭式 g(d,j)=d+j·K（印刷业标准套帖公式）：
    16 页 4 帖 → (1,16)(3,14)(5,12)(7,10)(9,8)(11,6)(13,4)(15,2)；
    小帖（如 16 页外帖 + 4 页内帖）按实际出现顺序连续编号，不越界、不重号。
    """
    leaf_counts = [sz // 2 for sz in sizes_outer_first]
    K = len(sizes_outer_first)
    stream: List[tuple] = []
    for j in range(max(leaf_counts)):
        for d in range(K):
            if j < leaf_counts[d]:
                stream.append((d, j))
    return {key: g for g, key in enumerate(stream)}


def _build_sig(depth: int, size: int, binding: str, method: str,
               creep_per_sig: float, spine_side: str,
               book_pages: List[Optional[int]],
               base_size: int) -> SignaturePlan:
    folds = _folds_for(size)
    imposed = impose_signature(
        folds, method=method,
        creep_inner_index=depth,
        creep_per_sig=creep_per_sig,
        spine_side=spine_side)
    for pg in imposed.pages:
        pg.book_page = book_pages[pg.local_page]

    notes: List[str] = []
    is_partial = size != base_size
    if is_partial:
        notes.append(f"小帖 {size} 页（{folds} 折），折页机需换规矩或手工折")
    if binding == "saddle" and depth:
        notes.append(f"套帖深度 {depth}，爬移向书脊 {creep_per_sig * depth:.2f}mm")

    return SignaturePlan(
        index=depth, size=size, fold_count=folds, nesting_depth=depth,
        imposed=imposed, book_pages=book_pages, is_partial=is_partial,
        blank_count=sum(1 for x in book_pages[1:] if x is None),
        notes=notes)
