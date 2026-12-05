"""装订/帖序/爬移/机台适配测试."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from imposition import ImpositionService, ImposeRequest
from imposition.binding import plan_perfect, plan_saddle
from imposition.press import fit_signature
from imposition.binding import DEFAULTS

svc = ImpositionService()


def test_perfect_stacked_signatures_sequential():
    """胶订叠帖: 全局页码连续, 帖间首尾相接."""
    plan = plan_perfect(32, 16)
    allg = [g for s in plan.signatures for g in s.global_pages]
    assert allg == list(range(1, 33))
    assert [s.pages for s in plan.signatures] == [16, 16]
    assert all(s.creep_shift_mm == 0 for s in plan.signatures)


def test_perfect_remnant_small_signature():
    """非整帖: 40 页 = 16+16+8, 末帖标记为小帖."""
    plan = plan_perfect(40, 16)
    assert [s.pages for s in plan.signatures] == [16, 16, 8]
    assert plan.signatures[-1].is_remnant is True
    allg = [g for s in plan.signatures for g in s.global_pages]
    assert allg == list(range(1, 41))


def test_blank_padding_multiple_of_4():
    plan = plan_perfect(10, 8)
    assert plan.padded_pages == 12
    assert plan.blank_pages == 2
    allg = [g for s in plan.signatures for g in s.global_pages if g is not None]
    assert allg == list(range(1, 11))


def test_saddle_nested_no_duplicates():
    """骑马订套帖: 多帖页码嵌套且全书唯一连续."""
    for pages, sig_pp in ((32, 16), (48, 16), (24, 8), (16, 16)):
        plan = plan_saddle(pages, sig_pp)
        allg = sorted(g for s in plan.signatures for g in s.global_pages)
        assert allg == list(range(1, pages + 1)), pages


def test_saddle_outer_inner_page_nesting():
    """骑马订最外帖含首尾页 (1 和末页), 内帖页码居中."""
    plan = plan_saddle(32, 16)
    outer = plan.signatures[0].global_pages
    inner = plan.signatures[1].global_pages
    assert 1 in outer and 32 in outer
    assert 1 not in inner and 32 not in inner


def test_saddle_creep_outer_most_inner_zero():
    """爬移: 最外帖补偿最大, 最内帖为 0, 线性递减."""
    plan = plan_saddle(48, 16, params={"gsm": 100})  # 纸厚 0.1
    shifts = [s.creep_shift_mm for s in plan.signatures]
    assert shifts[-1] == 0.0
    assert shifts[0] > shifts[1] > shifts[2] == 0.0
    assert abs(shifts[0] - 0.2) < 1e-9
    assert abs(shifts[1] - 0.1) < 1e-9


def test_saddle_too_many_signatures_raises():
    try:
        plan_saddle(160, 16, params={"max_saddle_sheets": 8})
    except ValueError:
        return
    raise AssertionError("帖数超上限应抛 ValueError")


def test_saddle_indivisible_raises():
    try:
        plan_saddle(20, 16)  # 20 不能被 16 整除
    except ValueError:
        return
    raise AssertionError("总页不能被帖容量整除应抛 ValueError")


def test_press_fit_fits_and_oversize_rejected():
    # 16pp 交叉折 4x2, 大度对开应能容纳 (自动旋转)
    fit = fit_signature("大度对开", 4, 2, "大16开", DEFAULTS)
    assert fit.fits is True
    # A4 小纸排 16pp 必然超界
    small = fit_signature("A4", 4, 2, "大16开", DEFAULTS)
    assert small.fits is False
    assert small.error


def test_service_end_to_end_structure():
    r = svc.impose(ImposeRequest("大16开", 32, "大度对开", "saddle", signature_pages=16))
    assert r["summary"]["signature_count"] == 2
    for s in r["signatures"]:
        assert len(s["placements"]) == 16
        assert s["fold"]["steps"]
        for p in s["placements"]:
            assert "rect_mm" in p and "head_angle_cw" in p
            assert p["head_angle_cw"] in (0.0, 90.0, 180.0, 270.0)


def test_creep_propagated_to_placements():
    r = svc.impose(ImposeRequest("大16开", 32, "大度对开", "saddle",
                                 signature_pages=16, params={"gsm": 100}))
    outer_shifts = {p["creep_shift_mm"] for p in r["signatures"][0]["placements"]}
    assert outer_shifts == {0.1}
    inner_shifts = {p["creep_shift_mm"] for p in r["signatures"][1]["placements"]}
    assert inner_shifts == {0.0}


def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:
            failed += 1
            print(f"FAIL {fn.__name__}: {type(e).__name__} {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    return failed


if __name__ == "__main__":
    sys.exit(1 if _run_all() else 0)
