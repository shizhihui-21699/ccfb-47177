# -*- coding: utf-8 -*-
"""
拼版折手命令行工具
==================

在无浏览器/内网服务器环境下直接输出拼版结果（JSON 或可读文本表）。

示例：
    python3 cli.py --pages 64 --binding saddle --sig-size 16
    python3 cli.py --pages 40 --binding perfect --trim 16k --sheet 597x889 --text
    python3 cli.py --pages 24 --binding perfect --method parallel_accordion --text
"""

import argparse
import json

from imposition.service import calculate


def print_text(result: dict) -> None:
    inp, summ = result["inputs"], result["summary"]
    print("=" * 64)
    print(f" {inp['binding_label']} ｜ {inp['pages']} 页 ｜ {inp['method_label']}")
    print(f" 成品 {inp['trim_w']}×{inp['trim_h']}mm ｜ 上机纸 "
          f"{inp['sheet_w']}×{inp['sheet_h']}mm ｜ {inp['gsm']}g 纸厚{inp['paper_thickness']}mm")
    print(f" 凑版 {summ['padded_pages']} 页 ｜ {summ['signature_count']} 帖"
          f" ｜ 每帖爬移 {summ['creep_per_sig']}mm")
    print("=" * 64)
    for w in summ["warnings"]:
        print(" ⚠ " + w)
    for sig in result["signatures"]:
        imp = sig["imposition"]
        tag = "（小帖）" if sig["is_partial"] else ""
        print(f"\n— 第 {sig['index'] + 1} 帖 {sig['size']} 页 "
              f"{sig['fold_count']} 折{tag} 深度{sig['nesting_depth']} —")
        for note in sig["notes"]:
            print("   · " + note)
        print("  正面印版：")
        for row in imp["front_view"]:
            print("   " + " | ".join(
                f"{(c['book_page'] if c and not c['blank'] else '空')!s:>4}"
                f"({c['rotation'] if c else 0}°)" for c in row))
        print("  反面印版（镜像）：")
        for row in imp["back_view"]:
            print("   " + " | ".join(
                f"{(c['book_page'] if c and not c['blank'] else '空')!s:>4}"
                f"({c['rotation'] if c else 0}°)" for c in row))
        lay = sig["layout"]
        print(f"  上机：{'可装入' if lay['fit_ok'] else '装不下!'} "
              f"{'旋转90°' if lay['rotated_sheet'] else '原向'} 网格{lay['grid_w']}×{lay['grid_h']}")


def main():
    ap = argparse.ArgumentParser(description="书刊拼版折手 CLI")
    ap.add_argument("--pages", type=int, required=True, help="成品页数")
    ap.add_argument("--binding", default="perfect",
                    choices=["saddle", "perfect", "thread", "side"])
    ap.add_argument("--sig-size", type=int, default=16, choices=[4, 8, 16, 32])
    ap.add_argument("--method", default="right_angle",
                    choices=["right_angle", "parallel_accordion", "parallel_roll"])
    ap.add_argument("--trim", default="16k")
    ap.add_argument("--trim-w", type=float)
    ap.add_argument("--trim-h", type=float)
    ap.add_argument("--sheet", default="597x889")
    ap.add_argument("--sheet-w", type=float)
    ap.add_argument("--sheet-h", type=float)
    ap.add_argument("--gsm", type=float, default=80)
    ap.add_argument("--gutter", type=float, default=0)
    ap.add_argument("--spine-side", default="left", choices=["left", "right"])
    ap.add_argument("--text", action="store_true", help="输出可读文本而非 JSON")
    args = ap.parse_args()

    req = {
        "pages": args.pages, "binding": args.binding,
        "signature_size": args.sig_size, "method": args.method,
        "trim": args.trim, "sheet": args.sheet, "gsm": args.gsm,
        "gutter": args.gutter, "spine_side": args.spine_side,
    }
    if args.trim == "custom":
        req["trim_w"], req["trim_h"] = args.trim_w, args.trim_h
    if args.sheet == "custom":
        req["sheet_w"], req["sheet_h"] = args.sheet_w, args.sheet_h

    result = calculate(req)
    if args.text:
        print_text(result)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
