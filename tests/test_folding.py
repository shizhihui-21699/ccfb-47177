"""折手引擎黄金版面与物理不变量测试. 运行: python3 -I -m pytest -q 或 python3 -I tests/test_folding.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from imposition.folding import fold_signature, FoldStep, Axis
from imposition.presets import right_angle_scheme, parallel_scheme, fold_preview
from imposition.layout import build_flat_layout


def _grids(scheme):
    flat = build_flat_layout(scheme)
    return flat.front_grid, flat.back_grid


def test_4pp_golden():
    """4pp 标准 work-and-turn: 正面 [1,4], 反面 [2,3]."""
    sc = right_angle_scheme(4)
    f, b = _grids(sc)
    assert f == [[1, 4]]
    assert b == [[2, 3]]


def test_8pp_right_angle_golden():
    """8pp 交叉折黄金版面."""
    sc = right_angle_scheme(8)
    f, b = _grids(sc)
    assert f == [[8, 5], [1, 4]]
    assert b == [[7, 6], [2, 3]]


def test_16pp_right_angle_golden():
    sc = right_angle_scheme(16)
    f, b = _grids(sc)
    # 每个页码恰好出现一次, 正反面各 8 个
    allp = [v for row in f + b for v in row]
    assert sorted(allp) == list(range(1, 17))
    # 头对头布局: 两行的页头方向相反
    flat = build_flat_layout(sc)
    heads = {(p.row, p.head_direction) for p in flat.placements}
    row_dirs = {}
    for row, d in heads:
        row_dirs.setdefault(row, set()).add(d)
    assert len(row_dirs) == 2


def test_32pp_all_pages_unique():
    sc = right_angle_scheme(32)
    f, b = _grids(sc)
    allp = [v for row in f + b for v in row]
    assert sorted(allp) == list(range(1, 33))


def test_parallel_differs_from_right_angle():
    """平行折与交叉折页序必须不同 (核心工艺差异)."""
    ra_f, _ = _grids(right_angle_scheme(8))
    par_f, par_b = _grids(parallel_scheme(8))
    assert ra_f != par_f
    # 平行折 8pp: 正面全偶、反面全奇, 一字长条 (与交叉折的 2x2 头对头布局不同)
    assert par_f == [[2, 4, 6, 8]]
    assert par_b == [[1, 3, 5, 7]]


def test_parallel_16pp_unique():
    sc = parallel_scheme(16)
    f, b = _grids(sc)
    allp = [v for row in f + b for v in row]
    assert sorted(allp) == list(range(1, 17))


def test_no_duplicate_pages_any_scheme():
    for pp in (4, 8, 16, 32):
        sc = right_angle_scheme(pp)
        f, b = _grids(sc)
        allp = [v for row in f + b for v in row]
        assert len(allp) == pp
        assert len(set(allp)) == pp
    for pp in (4, 8, 16):
        sc = parallel_scheme(pp)
        f, b = _grids(sc)
        allp = [v for row in f + b for v in row]
        assert sorted(allp) == list(range(1, pp + 1))


def test_head_angles_are_cardinal():
    """头脚朝向只能是 0/90/180/270."""
    for pp in (4, 8, 16, 32):
        flat = build_flat_layout(right_angle_scheme(pp))
        for p in flat.placements:
            assert p.head_angle_cw in (0.0, 90.0, 180.0, 270.0)


def test_fold_steps_recorded_for_animation():
    sc = right_angle_scheme(16)
    sig = fold_preview(sc)
    for c in sig.cells:
        assert len(c.moved_at_steps) == len(sc.steps)
        assert all(isinstance(m, bool) for m in c.moved_at_steps)
    # 每道折恰好一半的格被移动
    for i in range(len(sc.steps)):
        moved = sum(1 for c in sig.cells if c.moved_at_steps[i])
        assert moved == len(sig.cells) // 2


def test_animation_keyframes_half_cells_each_fold():
    """每道折恰好移动当前一半的格, 且关键帧数 = 折数+1."""
    from imposition.folding import build_animation_keyframes
    for pp in (4, 8, 16, 32):
        sc = right_angle_scheme(pp)
        anim = build_animation_keyframes(list(sc.steps), sc.nx, sc.ny)
        assert len(anim["keyframes"]) == len(sc.steps) + 1
        total_cells = sc.nx * sc.ny
        for kf in anim["keyframes"][1:]:
            assert sum(1 for d in kf if d["moved"]) == total_cells // 2
            for d in kf:
                if d["moved"]:
                    assert d["angle"] in (180, -180)
                    assert d["axis"] in ("vertical", "horizontal")


def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {fn.__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    return failed


if __name__ == "__main__":
    sys.exit(1 if _run_all() else 0)
