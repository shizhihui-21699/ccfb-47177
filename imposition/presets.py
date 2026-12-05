"""折法预设库.

合法的 moving/direction 组合由 folding.search_valid_scheme 按物理不变量
自动标定, 这里缓存结果并给工艺员可读的名称. 工艺上常见的帖容量:

* 垂直交叉折 (right-angle): 4/8/16/32 页一帖;
* 双平行折 (double-parallel): 4/8/16 页一帖 (风琴折/包心折类).
"""

from __future__ import annotations

from functools import lru_cache

from .folding import (
    Axis,
    FoldScheme,
    fold_signature,
    parallel_axes,
    right_angle_axes,
    search_valid_scheme,
)

# 常见设备默认帖容量 (页数). 交叉折最多 4 折 (32pp), 平行折最多 3 折 (16pp)
RIGHT_ANGLE_SIZES = (4, 8, 16, 32)
PARALLEL_SIZES = (4, 8, 16)


@lru_cache(maxsize=None)
def right_angle_scheme(pages: int) -> FoldScheme:
    """垂直交叉折预设. pages 为 2 的幂且 ∈ {4,8,16,32}."""
    folds = _pages_to_folds(pages)
    return search_valid_scheme(
        right_angle_axes(folds),
        name=f"right_angle_{pages}pp",
        chinese_name=f"垂直交叉折 {pages}页/帖",
    )


@lru_cache(maxsize=None)
def parallel_scheme(pages: int) -> FoldScheme:
    """平行折预设. pages 为 2 的幂且 ∈ {4,8,16}."""
    folds = _pages_to_folds(pages)
    return search_valid_scheme(
        parallel_axes(folds),
        name=f"parallel_{pages}pp",
        chinese_name=f"平行折 {pages}页/帖",
    )


def _pages_to_folds(pages: int) -> int:
    if pages < 4 or pages % 2:
        raise ValueError(f"帖页数必须是 ≥4 的偶数且为 2 的幂, 收到 {pages}")
    folds = 0
    p = pages
    while p > 1:
        if p % 2:
            raise ValueError(f"帖页数必须是 2 的幂, 收到 {pages}")
        p //= 2
        folds += 1
    # n 折 -> 2*2^n 页 (正反两面), 所以页数 = 2^(folds+1)
    return folds - 1


def get_scheme(fold_type: str, pages: int) -> FoldScheme:
    """按折法类型取预设. fold_type: 'right_angle' | 'parallel'."""
    if fold_type == "right_angle":
        return right_angle_scheme(pages)
    if fold_type == "parallel":
        return parallel_scheme(pages)
    raise ValueError(f"未知折法类型: {fold_type}")


def all_schemes() -> list[FoldScheme]:
    """全部可用预设, 供前端下拉."""
    out = [right_angle_scheme(p) for p in RIGHT_ANGLE_SIZES]
    out += [parallel_scheme(p) for p in PARALLEL_SIZES]
    return out


def fold_preview(scheme: FoldScheme):
    """重新折一遍并返回 FoldedSignature (含每格帧与页码映射), 供动画/校验."""
    return fold_signature(list(scheme.steps), scheme.nx, scheme.ny,
                          scheme.name, scheme.chinese_name)
