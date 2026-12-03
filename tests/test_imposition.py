# -*- coding: utf-8 -*-
"""
折页引擎与帖规划的正确性测试。

核心校验思想：
1. 经典 4 页单折帖必须还原标准 work-and-turn 版式；
2. 任何帖的局部页码 1..P 恰好各出现一次，且每叶两面一奇一偶；
3. 折后所有面板落在同一叠堆位置（说明真的折成了一沓）；
4. 骑马订 16 页 4 帖必须还原经典套帖 (1,16)/(2,15)... 嵌套；
5. 胶订页码顺序平铺；小帖拆分与补白正确；
6. 垂直交叉折与平行折产出不同页序；
7. 爬移量随嵌套深度线性、方向朝书脊。
"""

import math
import unittest

from imposition.fold import build_fold_plan, impose_signature, simulate_folds
from imposition.layout import fit_sheet
from imposition.planner import plan_signatures
from imposition.service import calculate


class FoldGeometryTests(unittest.TestCase):

    def test_grid_sizes(self):
        self.assertEqual(build_fold_plan(1, "right_angle")[:2], (2, 1))
        self.assertEqual(build_fold_plan(2, "right_angle")[:2], (2, 2))
        self.assertEqual(build_fold_plan(3, "right_angle")[:2], (4, 2))
        self.assertEqual(build_fold_plan(4, "right_angle")[:2], (4, 4))
        self.assertEqual(build_fold_plan(3, "parallel_roll")[:2], (8, 1))
        self.assertEqual(build_fold_plan(3, "parallel_accordion")[:2], (8, 1))

    def test_all_panels_collapse_to_one_stack(self):
        """折完后所有面板的平面坐标必须相同（一沓纸），z 各不相同。"""
        for folds in range(1, 5):
            W, H, steps, panels, _ = simulate_folds(folds, "right_angle")
            positions = {(p.px, p.py) for p in panels}
            self.assertEqual(len(positions), 1, f"{folds} 折后未收拢到同一叠堆")
            zs = sorted(p.z for p in panels)
            self.assertEqual(zs, list(range(W * H)), "叠堆层级必须连续无重复")

    def test_local_pages_complete_and_parity(self):
        for folds in range(1, 5):
            imp = impose_signature(folds)
            locals_ = sorted(p.local_page for p in imp.pages)
            P = 2 ** (folds + 1)
            self.assertEqual(locals_, list(range(1, P + 1)))
            # 每个平纸面格：正反两面各一页，局部页码一奇一偶
            by_cell = {}
            for pg in imp.pages:
                by_cell.setdefault((pg.gx, pg.gy), []).append(pg)
            for cell, pair in by_cell.items():
                self.assertEqual(len(pair), 2)
                sides = {p.side for p in pair}
                self.assertEqual(sides, {1, -1})
                parities = sorted(p.local_page % 2 for p in pair)
                self.assertEqual(parities, [0, 1])

    def test_four_page_canonical_layout(self):
        """
        经典 4 页单折帖（自翻版 work-and-turn，头对头）：
          正面印版：左 4 / 右 2
          反面印版（从纸背读，已镜像）：左 1 / 右 3
        字头：页 4、2 共版时页 4 倒头（180°）、页 2 正立；
              反面页 1 倒头、页 3 正立。
        """
        imp = impose_signature(1, "right_angle")
        front = [[c.local_page if c else None for c in row] for row in imp.front_view]
        back = [[c.local_page if c else None for c in row] for row in imp.back_view]
        # 奇槽固定在纸正面：正面印版 3|1，反面（纸背镜像视图）2|4
        self.assertEqual(front, [[3, 1]])
        self.assertEqual(back, [[2, 4]])
        rot = {p.local_page: p.rotation for p in imp.pages}
        # 头对头：两个正面槽（页1、3）正立；两个反面槽（页2、4）倒头
        self.assertEqual(rot[1], 0)
        self.assertEqual(rot[2], 180)
        self.assertEqual(rot[3], 0)
        self.assertEqual(rot[4], 180)

    def test_reading_order_after_folding(self):
        """
        物理翻叶校验：折后按叠堆自上而下取面板，每面板先读纸正面槽(奇页)
        再读反面槽(偶页)，所有折法都必须得到连续 1..N。
        """
        from imposition.fold import simulate_folds
        for folds in range(1, 5):
            for method in ("right_angle", "parallel_roll", "parallel_accordion"):
                W, H, _, panels, _ = simulate_folds(folds, method)
                imp = impose_signature(folds, method)
                slot = {(p.gx, p.gy, p.side): p for p in imp.pages}
                seq = []
                for panel in sorted(panels, key=lambda q: -q.z):
                    seq.append(slot[(panel.gx, panel.gy, 1)].local_page)
                    seq.append(slot[(panel.gx, panel.gy, -1)].local_page)
                self.assertEqual(
                    seq, list(range(1, 2 ** (folds + 1) + 1)),
                    f"{method} {folds}折翻叶页序错误")

    def test_rotation_is_pure_rotation(self):
        """每个槽位计算出的旋转角只能是 0/90/180/270。"""
        for folds in range(1, 5):
            imp = impose_signature(folds)
            for pg in imp.pages:
                self.assertIn(pg.rotation, (0, 90, 180, 270))

    def test_right_angle_vs_parallel_differ(self):
        """同样 3 折，垂直交叉折（4×2）与平行折（8×1）页序必须不同。"""
        ra = impose_signature(3, "right_angle")
        pr = impose_signature(3, "parallel_roll")
        ac = impose_signature(3, "parallel_accordion")
        ra_seq = [(p.gx, p.gy, p.side, p.local_page) for p in ra.pages]
        pr_seq = [(p.gx, p.gy, p.side, p.local_page) for p in pr.pages]
        ac_seq = [(p.gx, p.gy, p.side, p.local_page) for p in ac.pages]
        self.assertNotEqual(ra_seq, pr_seq)
        self.assertNotEqual(pr_seq, ac_seq)
        # 平行折只有一行
        self.assertEqual(pr.grid_h, 1)
        self.assertEqual(ra.grid_h, 2)

    def test_parallel_accordion_alternating_direction(self):
        """风琴折的折向必须交替，包心折必须同向。"""
        _, _, acc, _, _ = simulate_folds(3, "parallel_accordion")
        _, _, roll, _, _ = simulate_folds(3, "parallel_roll")
        self.assertEqual([s.toward for s in acc], [False, True, False])
        self.assertEqual([s.toward for s in roll], [False, False, False])


class PlannerTests(unittest.TestCase):

    def test_saddle_16_four_sigs_classic_nesting(self):
        """
        16 页骑马订、4 页/帖：经典嵌套。
        每个帖的叶片携带（前侧奇数页，后侧偶数页）：
          帖0: (1,16),(2,15)  帖1: (3,14),(4,13)
          帖2: (5,12),(6,11)  帖3: (7,10),(8,9)
        book_pages 下标=局部槽位（奇槽=纸正面/前侧，偶槽=纸反面/后侧）。
        """
        plan = plan_signatures(16, "saddle", base_signature_size=4)
        self.assertEqual(len(plan.signatures), 4)
        # 标准套帖公式 g(d,j)=d+j·K：外帖含 (1,16) 与 (9,8)
        expected = [
            [None, 1, 16, 9, 8],
            [None, 3, 14, 11, 6],
            [None, 5, 12, 13, 4],
            [None, 7, 10, 15, 2],
        ]
        for sig, exp in zip(plan.signatures, expected):
            self.assertEqual(sig.book_pages, exp)
        # 深度
        self.assertEqual([s.nesting_depth for s in plan.signatures], [0, 1, 2, 3])
        # 最外帖首叶拿全书首页与末页
        self.assertEqual(plan.signatures[0].book_pages[1], 1)
        self.assertEqual(plan.signatures[0].book_pages[2], 16)

    def test_saddle_32_two_16_sigs(self):
        """32 页骑马订两个 16 页帖：标准套帖公式 g=d+j·K。"""
        plan = plan_signatures(32, "saddle", base_signature_size=16)
        outer = plan.signatures[0].book_pages
        inner = plan.signatures[1].book_pages
        # 外帖首叶（j=0, d=0 → g=0）：前侧页 1、后侧页 32
        self.assertEqual(outer[1], 1)
        self.assertEqual(outer[2], 32)
        # 内帖首叶（j=0, d=1 → g=1）：前侧页 3、后侧页 30
        self.assertEqual(inner[1], 3)
        self.assertEqual(inner[2], 30)
        # 外帖次叶（j=1, d=0 → g=2）：前侧页 5
        self.assertEqual(outer[3], 5)
        # 全书 1..32 每个非空白页恰好出现一次
        seen = [p for s in plan.signatures for p in s.book_pages[1:]]
        self.assertEqual(sorted(p for p in seen if p), list(range(1, 33)))

    def test_perfect_consecutive(self):
        """胶订 40 页 16 页帖：16+16+8，页码连续平铺。"""
        plan = plan_signatures(40, "perfect", base_signature_size=16)
        sizes = [s.size for s in plan.signatures]
        self.assertEqual(sizes, [16, 16, 8])
        seen = [p for s in plan.signatures for p in s.book_pages[1:]]
        self.assertEqual(sorted(p for p in seen if p), list(range(1, 41)))
        self.assertTrue(plan.signatures[-1].is_partial)

    def test_blank_padding(self):
        """18 页凑到 20 页：两个空白页（19、20）标注为 None。"""
        plan = plan_signatures(18, "perfect", base_signature_size=16)
        self.assertEqual(plan.padded_pages, 20)
        blanks = sum(s.blank_count for s in plan.signatures)
        self.assertEqual(blanks, 2)
        self.assertTrue(any("补" in w for w in plan.warnings))

    def test_saddle_partial_sig_goes_inner(self):
        """骑马订 20 页 16 页帖：零头 4 页必须是最内帖。"""
        plan = plan_signatures(20, "saddle", base_signature_size=16)
        sizes = [s.size for s in plan.signatures]
        self.assertEqual(sizes, [16, 4])
        self.assertEqual(plan.signatures[-1].nesting_depth, 1)
        self.assertTrue(plan.signatures[-1].is_partial)
        seen = [p for s in plan.signatures for p in s.book_pages[1:]]
        self.assertEqual(sorted(p for p in seen if p), list(range(1, 21)))

    def test_creep_increases_with_depth(self):
        plan = plan_signatures(32, "saddle", base_signature_size=8,
                               paper_thickness=0.1)
        self.assertAlmostEqual(plan.creep_per_sig, 0.1)
        for sig in plan.signatures:
            for pg in sig.imposed.pages:
                if sig.nesting_depth == 0:
                    self.assertEqual(pg.creep_dx, 0.0)
                else:
                    # 书脊在左：位移为负（向左），大小 = 深度×每帖爬移
                    self.assertAlmostEqual(pg.creep_dx,
                                           -0.1 * sig.nesting_depth)

    def test_all_bindings_cover_all_pages(self):
        for binding in ("perfect", "thread", "side", "saddle"):
            plan = plan_signatures(48, binding, base_signature_size=16)
            seen = [p for s in plan.signatures for p in s.book_pages[1:]]
            self.assertEqual(sorted(p for p in seen if p),
                             list(range(1, 49)), binding)

    def test_saddle_leaf_pair_sums_to_P_plus_1(self):
        """
        套帖铁律：每个物理叶片正反两面的页码之和恒等于 P+1。
        对多种帖数/帖大小组合校验，覆盖整帖与小帖混合。
        """
        for total, base in ((16, 4), (32, 16), (64, 16), (20, 16), (40, 8)):
            plan = plan_signatures(total, "saddle", base_signature_size=base)
            P = plan.padded_pages
            for sig in plan.signatures:
                leaf = {}
                for pg in sig.imposed.pages:
                    if pg.book_page is not None:
                        leaf.setdefault((pg.gx, pg.gy), []).append(pg.book_page)
                for pair in leaf.values():
                    self.assertEqual(len(pair), 2)
                    self.assertEqual(sum(pair), P + 1,
                                     f"{total}页 帖{sig.index} 叶配对和错误")
                # 每帖非空白页码也应完整覆盖该帖应得页集
            allp = [p for s in plan.signatures for p in s.book_pages[1:] if p]
            self.assertEqual(sorted(allp), list(range(1, total + 1)))


class LayoutAndServiceTests(unittest.TestCase):

    def test_fit_sheet_ok(self):
        imp = impose_signature(3)  # 16 页 4×2
        layout = fit_sheet(imp, 0, 185, 260, 597, 889)
        self.assertTrue(layout.fit_ok, layout.fit_messages)
        self.assertEqual(len(layout.front.cells), 8)
        self.assertEqual(len(layout.back.cells), 8)

    def test_fit_sheet_too_small(self):
        imp = impose_signature(4)  # 32 页 4×4
        layout = fit_sheet(imp, 0, 210, 297, 393, 546)  # 小四开纸装不下
        self.assertFalse(layout.fit_ok)

    def test_service_end_to_end(self):
        result = calculate({
            "trim": "16k", "pages": 64, "sheet": "597x889",
            "binding": "saddle", "signature_size": 16,
            "method": "right_angle", "gsm": 80,
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["summary"]["signature_count"], 4)
        sig0 = result["signatures"][0]
        self.assertIn("imposition", sig0)
        self.assertIn("layout", sig0)
        # 快照帧数 = 折数
        self.assertEqual(len(sig0["imposition"]["snapshots"]),
                         sig0["imposition"]["folds"])

    def test_service_custom_size(self):
        result = calculate({
            "trim": "custom", "trim_w": 140, "trim_h": 203,
            "pages": 24, "sheet": "custom", "sheet_w": 546, "sheet_h": 787,
            "binding": "perfect", "signature_size": 8,
            "method": "parallel_accordion", "gsm": 100,
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["inputs"]["trim_w"], 140.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
