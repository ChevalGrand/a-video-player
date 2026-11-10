"""对比两次 UI/OSD 基线，输出差异并按容差判定（P1 / P3 / P4 的验收闸门）

用法：
  python tools/baseline_compare.py --old debug/baseline/p0 --new debug/baseline/p1
  python tools/baseline_compare.py --old ... --new ... --text-height-px 1 --drift-px 2
  python tools/baseline_compare.py --old ... --new ... --strict-emoji   # emoji 必须清零

判定规则（默认）：
  - OSD 文字像素高度绝对变化 <= 1px          （P1 核心验收：字号不再随窗口缩放）
  - 同键场景之间文字高度跨度 <= 1px          （跨窗口/跨 DPI 一致性）
  - 标记位置漂移变化 <= 2px
  - 文字高度占比（height/osd_h）变化超过 5% 时仅告警（重构本就会改变占比语义）

退出码：0 全部通过；1 有超差项；2 输入缺失。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_rounds(tag_dir: Path) -> list[dict]:
    rounds = []
    for pattern in ("dpr*/baseline.json", "scale*/baseline.json"):
        for path in sorted(tag_dir.glob(pattern)):
            rounds.append(json.loads(path.read_text(encoding="utf-8")))
    if not rounds:
        legacy = tag_dir / "baseline.json"
        if legacy.exists():
            rounds.append(json.loads(legacy.read_text(encoding="utf-8")))
    return rounds


def index_scenes(rounds: list[dict]) -> dict[tuple[str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    for rnd in rounds:
        scale = rnd.get("dpr_target") or rnd.get("scale_requested") or "1.0"
        for scene in rnd.get("scenarios", []):
            if scene.get("skipped"):
                continue
            out[(scale, scene["id"])] = {"scene": scene, "round": rnd}
    return out


def scene_css_height(scene: dict) -> float | None:
    """CSS 归一化的探针文字高度（设备像素 ÷ DPR），用于跨视口/跨 DPI 比较。"""
    ruler = scene.get("ruler") or {}
    css = ruler.get("text_h_css_px")
    if css is not None:
        return float(css)
    px = ruler.get("text_h_px")
    if px is None:
        return None
    dpr = scene.get("device_pixel_ratio") or 1.0
    return float(px) / float(dpr)


def ui_summary(rounds: list[dict]) -> dict:
    per_scale: dict[str, dict] = {}
    for rnd in rounds:
        ui = rnd.get("ui") or {}
        themes = ui.get("themes") or {}
        ui_emoji = ui.get("ui_emoji") or {}
        per_scale[rnd.get("dpr_target") or rnd.get("scale_requested") or "1.0"] = {
            "emoji_buttons": {k: v.get("emoji_buttons") for k, v in themes.items()},
            "icon_buttons": {k: v.get("icon_buttons") for k, v in themes.items()},
            # UI 控件文本里的 emoji（P4 判据）；老基线没有该字段时退回全量计数
            "ui_emoji_total": (ui_emoji.get("total_lines") if ui_emoji
                               else (ui.get("emoji_scan") or {}).get("total_lines")),
            "emoji_scan_total": (ui.get("emoji_scan") or {}).get("total_lines"),
        }
    return per_scale


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UI/OSD 基线对比")
    parser.add_argument("--old", required=True, help="旧基线目录，如 debug/baseline/p0")
    parser.add_argument("--new", required=True, help="新基线目录，如 debug/baseline/p1")
    parser.add_argument("--text-height-px", type=float, default=1.0,
                        help="CSS 文字高度允许变化（默认 1.0px）")
    parser.add_argument("--mode", choices=("equivalence", "constant"), default="equivalence",
                        help="equivalence=与旧基线逐场景比较（默认）；"
                             "constant=只要求新基线内部 CSS 高度恒定（P1 验收用）")
    parser.add_argument("--expect-css-height", type=float, default=None,
                        help="附带断言：新基线 CSS 文字高度应等于该值（±text-height-px）")
    parser.add_argument("--spread-px", type=float, default=1.0,
                        help="跨场景文字高度允许跨度（默认 1.0px）")
    parser.add_argument("--drift-px", type=float, default=2.0,
                        help="标记位置允许漂移变化（默认 2.0px）")
    parser.add_argument("--strict-emoji", action="store_true",
                        help="要求新基线 emoji 计数为 0（P4 判定）")
    parser.add_argument("--json", dest="json_out", default=None,
                        help="差异明细写入指定 JSON 文件")
    args = parser.parse_args(argv)

    old_dir = (ROOT / args.old) if not Path(args.old).is_absolute() else Path(args.old)
    new_dir = (ROOT / args.new) if not Path(args.new).is_absolute() else Path(args.new)
    old_rounds, new_rounds = load_rounds(old_dir), load_rounds(new_dir)
    if not old_rounds or not new_rounds:
        print(f"[ERR] 基线缺失：old={old_dir} rounds={len(old_rounds)}，"
              f"new={new_dir} rounds={len(new_rounds)}", file=sys.stderr)
        return 2

    old_idx, new_idx = index_scenes(old_rounds), index_scenes(new_rounds)
    rows: list[dict] = []
    failures: list[str] = []

    for key in sorted(set(old_idx) & set(new_idx)):
        o, n = old_idx[key]["scene"], new_idx[key]["scene"]
        oruler, nruler = o.get("ruler") or {}, n.get("ruler") or {}
        oh, nh = scene_css_height(o), scene_css_height(n)
        oratio = oruler.get("text_h_over_osd_h")
        nratio = nruler.get("text_h_over_osd_h")
        deltas: list[float] = []

        d_h = (nh - oh) if (oh is not None and nh is not None) else None
        if d_h is not None:
            deltas.append(abs(d_h))
            # equivalence：逐场景与旧基线比；constant：新旧语义本就不同，只作信息
            if abs(d_h) > args.text_height_px and args.mode == "equivalence":
                failures.append(f"{key[0]}/{key[1]} 文字高度变化 {d_h:+.1f}px "
                                f"超过 ±{args.text_height_px}px")

        for name in ("TL", "BR"):
            om = (o.get("markers") or {}).get(name) or {}
            nm = (n.get("markers") or {}).get(name) or {}
            od, nd = om.get("drift_vs_osd_canvas"), nm.get("drift_vs_osd_canvas")
            if not (od and nd):
                continue
            dx, dy = nd[0] - od[0], nd[1] - od[1]
            deltas.append(max(abs(dx), abs(dy)))
            if max(abs(dx), abs(dy)) > args.drift_px and args.mode == "equivalence":
                failures.append(f"{key[0]}/{key[1]} 标记 {name} 漂移变化 "
                                f"({dx:+.1f},{dy:+.1f})px 超过 ±{args.drift_px}px")

        ratio_pct = None
        if oratio and nratio:
            ratio_pct = (nratio - oratio) / oratio * 100.0

        rows.append({
            "dpr": key[0], "id": key[1],
            "window_old": o.get("window_size"), "window_new": n.get("window_size"),
            "text_h_css_old": round(oh, 2) if oh is not None else None,
            "text_h_css_new": round(nh, 2) if nh is not None else None,
            "text_h_css_delta": round(d_h, 2) if d_h is not None else None,
            "text_h_px_old": oruler.get("text_h_px"),
            "text_h_px_new": nruler.get("text_h_px"),
            "ratio_old": oratio, "ratio_new": nratio,
            "ratio_change_pct": round(ratio_pct, 1) if ratio_pct is not None else None,
            "marker_inside_old": [o.get("markers", {}).get(k, {}).get("fully_inside")
                                  for k in ("TL", "BR")],
            "marker_inside_new": [n.get("markers", {}).get(k, {}).get("fully_inside")
                                  for k in ("TL", "BR")],
            "max_marker_delta_px": round(max(deltas), 1) if deltas else None,
        })

    # 跨场景一致性：同一份基线内部，CSS 归一化后的文字高度应有界
    for label, idx in (("old", old_idx), ("new", new_idx)):
        heights = [h for h in (scene_css_height(s["scene"]) for s in idx.values())
                   if h is not None]
        if not heights:
            continue
        spread = max(heights) - min(heights)
        print(f"[一致性/{label}] CSS 文字高度 {min(heights):.2f}–{max(heights):.2f}px "
              f"跨度 {spread:.2f}px")
        if label == "new" and spread > args.spread_px:
            failures.append(f"新基线跨场景 CSS 文字高度跨度 {spread:.2f}px "
                            f"超过 ±{args.spread_px}px")
        if label == "new" and args.expect_css_height is not None:
            for value in heights:
                if abs(value - args.expect_css_height) > args.text_height_px:
                    failures.append(f"新基线 CSS 文字高度 {value:.2f}px 偏离期望 "
                                    f"{args.expect_css_height}px 超过 ±{args.text_height_px}px")
                    break

    # UI 侧信息（emoji -> 图标迁移进度）
    old_ui, new_ui = ui_summary(old_rounds), ui_summary(new_rounds)
    print("\n[UI] emoji 按钮数 / 图标按钮数")
    for scale in sorted(set(old_ui) | set(new_ui)):
        print(f"  scale={scale}: old={old_ui.get(scale)} new={new_ui.get(scale)}")
    if args.strict_emoji:
        # 判据只看 UI 控件文本（OSD 文案按需求保留 emoji，不计入）
        leftovers = {s: v for s, v in new_ui.items()
                     if (v.get("ui_emoji_total") or 0) > 0
                     or any((c or 0) > 0 for c in (v.get("emoji_buttons") or {}).values())}
        if leftovers:
            failures.append(f"UI emoji 未清零: {leftovers}")

    print("\n=== 差异明细（CSS 归一化文字高度） ===")
    print(f"{'dpr':>5} {'id':>3} {'old':>7} {'new':>7} {'dh':>6} "
          f"{'px_old':>7} {'px_new':>7} {'drift':>6} {'inside':>9}")
    for row in rows:
        inside = f"{row['marker_inside_old']}->{row['marker_inside_new']}"
        print(f"{str(row['dpr']):>5} {row['id']:>3} {str(row['text_h_css_old']):>7} "
              f"{str(row['text_h_css_new']):>7} {str(row['text_h_css_delta']):>6} "
              f"{str(row['text_h_px_old']):>7} {str(row['text_h_px_new']):>7} "
              f"{str(row['max_marker_delta_px']):>6} {inside:>9}")

    if args.json_out:
        out = (ROOT / args.json_out) if not Path(args.json_out).is_absolute() else Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({
            "old": str(old_dir), "new": str(new_dir),
            "tolerances": {"text_height_px": args.text_height_px,
                           "spread_px": args.spread_px, "drift_px": args.drift_px,
                           "mode": args.mode,
                           "expect_css_height": args.expect_css_height},
            "rows": rows, "failures": failures,
            "ui": {"old": old_ui, "new": new_ui},
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[save] {out}")

    if failures:
        print("\n=== 超差 ===")
        for item in failures:
            print(" -", item)
        print(f"\n结论：FAIL（{len(failures)} 项超差）")
        return 1
    print(f"\n结论：PASS（{len(rows)} 个场景在容差内）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
