import unittest

from imposition.core import plan_job


def grid_map(signature, side):
    out = {}
    for p in signature["plates"][side]:
        out[(p["row"], p["col"])] = (p["page"], p["rotation"])
    return out


class CrossFoldHandbookCalibrationTests(unittest.TestCase):
    def test_cross16_single_signature_matches_handbook_map(self):
        result = plan_job({
            "pageCount": 16,
            "binding": "perfect",
            "fold": "cross",
            "signaturePages": 16,
            "sheetWidth": 889,
            "sheetHeight": 597,
        })
        self.assertTrue(result["ok"])
        sig = result["job"]["signatures"][0]
        self.assertEqual(sig["size"], 16)
        self.assertEqual(grid_map(sig, "A"), {
            (0, 0): (1, 180), (0, 1): (16, 180),
            (0, 2): (13, 180), (0, 3): (4, 180),
            (1, 0): (8, 0), (1, 1): (9, 0),
            (1, 2): (12, 0), (1, 3): (5, 0),
        })
        self.assertEqual(grid_map(sig, "B"), {
            (0, 0): (3, 180), (0, 1): (14, 180),
            (0, 2): (15, 180), (0, 3): (2, 180),
            (1, 0): (6, 0), (1, 1): (11, 0),
            (1, 2): (10, 0), (1, 3): (7, 0),
        })

    def test_saddle_32_two_cross16_nested_matches_outer_inner_handbook(self):
        result = plan_job({
            "pageCount": 32,
            "binding": "saddle",
            "fold": "cross",
            "signaturePages": 16,
            "sheetWidth": 889,
            "sheetHeight": 597,
            "paperThickness": 0.10,
        })
        self.assertTrue(result["ok"])
        outer, inner = result["job"]["signatures"]
        self.assertEqual(outer["role"], "外帖")
        self.assertEqual(inner["role"], "内帖")
        self.assertEqual(grid_map(outer, "A"), {
            (0, 0): (1, 180), (0, 1): (32, 180),
            (0, 2): (29, 180), (0, 3): (4, 180),
            (1, 0): (8, 0), (1, 1): (25, 0),
            (1, 2): (28, 0), (1, 3): (5, 0),
        })
        self.assertEqual(grid_map(outer, "B"), {
            (0, 0): (3, 180), (0, 1): (30, 180),
            (0, 2): (31, 180), (0, 3): (2, 180),
            (1, 0): (6, 0), (1, 1): (27, 0),
            (1, 2): (26, 0), (1, 3): (7, 0),
        })
        self.assertEqual(inner["pageLabel"], "9–24")
        self.assertEqual(grid_map(inner, "A"), {
            (0, 0): (9, 180), (0, 1): (24, 180),
            (0, 2): (21, 180), (0, 3): (12, 180),
            (1, 0): (16, 0), (1, 1): (17, 0),
            (1, 2): (20, 0), (1, 3): (13, 0),
        })
        self.assertEqual(grid_map(inner, "B"), {
            (0, 0): (11, 180), (0, 1): (22, 180),
            (0, 2): (23, 180), (0, 3): (10, 180),
            (1, 0): (14, 0), (1, 1): (19, 0),
            (1, 2): (18, 0), (1, 3): (15, 0),
        })
        self.assertGreater(inner["creep"]["shiftMm"], outer["creep"]["shiftMm"])

    def test_inner_signature_creep_offset_points_toward_spine(self):
        result = plan_job({
            "pageCount": 32,
            "binding": "saddle",
            "fold": "cross",
            "signaturePages": 16,
            "paperThickness": 0.10,
        })
        outer, inner = result["job"]["signatures"]
        for side in ("A", "B"):
            for p in outer["plates"][side]:
                self.assertEqual((p["contentOffsetX"], p["contentOffsetY"]), (0.0, 0.0))
            for p in inner["plates"][side]:
                sign_x = {0: 1, 1: -1, 2: 1, 3: -1}[p["col"]]
                self.assertAlmostEqual(p["contentOffsetX"], sign_x * 1.4, places=2)
                self.assertEqual(p["contentOffsetY"], 0.0)


class SaddleClassicFormulaTests(unittest.TestCase):
    def test_16_pages_four_4p_sheets_match_printer_spreads(self):
        result = plan_job({
            "pageCount": 16,
            "binding": "saddle",
            "fold": "cross",
            "signaturePages": 4,
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["job"]["chunks"], [4, 4, 4, 4])
        expected_a = [
            {(0, 0): (16, 180), (0, 1): (1, 0)},
            {(0, 0): (14, 180), (0, 1): (3, 0)},
            {(0, 0): (12, 180), (0, 1): (5, 0)},
            {(0, 0): (10, 180), (0, 1): (7, 0)},
        ]
        expected_b = [
            {(0, 0): (2, 0), (0, 1): (15, 180)},
            {(0, 0): (4, 0), (0, 1): (13, 180)},
            {(0, 0): (6, 0), (0, 1): (11, 180)},
            {(0, 0): (8, 0), (0, 1): (9, 180)},
        ]
        for i, sig in enumerate(result["job"]["signatures"]):
            self.assertEqual(grid_map(sig, "A"), expected_a[i])
            self.assertEqual(grid_map(sig, "B"), expected_b[i])

    def test_page_coverage_always_complete(self):
        for binding in ("saddle", "perfect"):
            for pages in (4, 8, 12, 16, 24, 32, 72, 200):
                result = plan_job({
                    "pageCount": pages,
                    "binding": binding,
                    "fold": "cross",
                    "signaturePages": "auto",
                })
                self.assertTrue(result["ok"], (binding, pages, result.get("error")))
                pages_placed = [
                    p["page"]
                    for sig in result["job"]["signatures"]
                    for side in ("A", "B")
                    for p in sig["plates"][side]
                ]
                total = result["job"]["totalPages"]
                self.assertEqual(sorted(pages_placed), list(range(1, total + 1)), (binding, pages))
                self.assertTrue(all(check["ok"] for check in result["job"]["checks"]))


class SignatureSplitAndBindingTests(unittest.TestCase):
    def test_perfect_200_uses_twelve_16_and_one_8(self):
        result = plan_job({"pageCount": 200, "binding": "perfect", "fold": "cross"})
        self.assertEqual(result["job"]["chunks"], [16] * 12 + [8])
        self.assertEqual(len(result["job"]["signatures"]), 13)
        self.assertEqual(result["job"]["signatures"][0]["pageLabel"], "1–16")
        self.assertEqual(result["job"]["signatures"][-1]["pageLabel"], "193–200")
        self.assertEqual(result["job"]["signatures"][-1]["templateId"], "cross-8")

    def test_odd_page_count_pads_to_multiple_of_four(self):
        result = plan_job({"pageCount": 201, "binding": "perfect", "fold": "cross"})
        self.assertEqual(result["job"]["totalPages"], 204)
        self.assertEqual(result["job"]["blankPages"], 3)
        blank_pages = [
            p["page"]
            for sig in result["job"]["signatures"]
            for side in ("A", "B")
            for p in sig["plates"][side]
            if p["blank"]
        ]
        self.assertEqual(sorted(blank_pages), [202, 203, 204])

    def test_no_pad_odd_page_returns_422_style_error(self):
        result = plan_job({"pageCount": 201, "padBlanks": False})
        self.assertFalse(result["ok"])
        self.assertIn("4 的倍数", result["error"])

    def test_parallel16_map_and_rotations(self):
        result = plan_job({
            "pageCount": 16,
            "binding": "saddle",
            "fold": "parallel",
            "signaturePages": 16,
            "sheetWidth": 1194,
            "sheetHeight": 889,
        })
        self.assertTrue(result["ok"])
        sig = result["job"]["signatures"][0]
        self.assertTrue(sig["geometry"]["fits"])
        self.assertEqual(grid_map(sig, "A"), {
            (0, 0): (16, 90), (0, 1): (13, 270),
            (0, 2): (12, 90), (0, 3): (9, 270),
            (1, 0): (1, 90), (1, 1): (4, 270),
            (1, 2): (5, 90), (1, 3): (8, 270),
        })
        self.assertEqual(grid_map(sig, "B"), {
            (0, 0): (10, 90), (0, 1): (11, 270),
            (0, 2): (14, 90), (0, 3): (15, 270),
            (1, 0): (7, 90), (1, 1): (6, 270),
            (1, 2): (3, 90), (1, 3): (2, 270),
        })

    def test_fit_warning_for_too_small_sheet(self):
        result = plan_job({
            "pageCount": 16,
            "binding": "perfect",
            "fold": "cross",
            "signaturePages": 16,
            "sheetWidth": 400,
            "sheetHeight": 300,
        })
        self.assertTrue(result["ok"])
        self.assertFalse(result["job"]["signatures"][0]["geometry"]["fits"])
        self.assertTrue(result["job"]["checks"][2]["ok"] is False)


if __name__ == "__main__":
    unittest.main()
