#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""video-cover / scripts/pack_covers.py

Deterministic post-processing and visual QA board generator for multi-platform video covers.

Responsibilities:
1. Validate aspect ratios of AI-recomposed cover images (fail fast on mismatched slots).
2. Center aspect-fit (zero stretching) + Lanczos high-quality resize (+ gentle sharpen on upscale)
   to exact delivery pixel dimensions:
     - 16x9    -> 1920x1080
     - 4x3     -> 1440x1080
     - 3x4     -> 1080x1440
     - 235x100 -> 2538x1080
     - 1x1     -> 1080x1080
3. Stitch WeChat Official Account composite strip `wechat_3618x1080.png` (left 2538x1080 + right
   1080x1080, fixed seam at X=2538) whenever both component slots exist in `--out-dir`.
4. Render a single visual QA contact sheet `qa_sheet.png` with:
     - Accurate per-slot safe-zone dashed guides
     - 3:4 bottom 15% mobile UI occlusion warning band
     - WeChat X=2538 seam indicator
     - 1:1 pixel-scale mobile feed thumbnail previews (including 88x88 WeChat share card)

Supports incremental single-slot reruns: passing only `--r1x1 fixed.png` updates `1x1.png`,
re-stitches `wechat_3618x1080.png`, and refreshes `qa_sheet.png` automatically.

Dependencies: Python 3.9+ stdlib + Pillow (PIL). Zero browser dependencies.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# --------------------------------------------------------------------------- #
# Specifications
# --------------------------------------------------------------------------- #

SLOT_SPECS: Dict[str, Tuple[int, int]] = {
    "16x9": (1920, 1080),
    "4x3": (1440, 1080),
    "3x4": (1080, 1440),
    "235x100": (2538, 1080),
    "1x1": (1080, 1080),
}

# Safe-zone margins as fractions: (left, top, right, bottom)
SAFE_MARGINS: Dict[str, Tuple[float, float, float, float]] = {
    "16x9": (0.06, 0.07, 0.06, 0.10),
    "4x3": (0.07, 0.07, 0.07, 0.08),
    "3x4": (0.08, 0.08, 0.08, 0.15),
    "235x100": (0.10, 0.08, 0.10, 0.08),
    "1x1": (0.10, 0.10, 0.10, 0.10),
}

WECHAT_SEAM_X = 2538
WECHAT_SIZE = (3618, 1080)
MAX_ASPECT_DRIFT = 0.12  # 12% guard against passing wrong orientation/ratio


# --------------------------------------------------------------------------- #
# Image helpers
# --------------------------------------------------------------------------- #


def to_rgb(im: Image.Image, bg: Tuple[int, int, int] = (0, 0, 0)) -> Image.Image:
    if im.mode == "RGBA":
        canvas = Image.new("RGB", im.size, bg)
        canvas.paste(im, (0, 0), im)
        return canvas
    if im.mode != "RGB":
        return im.convert("RGB")
    return im


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        # Windows
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\segoeui.ttf",
        # macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        # Linux
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def normalize_slot(
    src_path: Path,
    slot: str,
    dst_path: Path,
    *,
    sharpen: bool = True,
    max_drift: float = MAX_ASPECT_DRIFT,
) -> Dict[str, object]:
    if not src_path.exists():
        raise FileNotFoundError(f"[{slot}] source image not found: {src_path}")

    tw, th = SLOT_SPECS[slot]
    target_ratio = tw / th

    with Image.open(src_path) as raw:
        im = to_rgb(raw)
        sw, sh = im.size
        src_ratio = sw / sh
        drift = abs(src_ratio - target_ratio) / target_ratio

        if drift > max_drift:
            raise ValueError(
                f"[{slot}] aspect ratio mismatch: source is {sw}x{sh} ({src_ratio:.3f}), "
                f"expected ~{tw}x{th} ({target_ratio:.3f}), drift={drift:.1%} > {max_drift:.0%}. "
                "Please regenerate this slot in the correct aspect ratio instead of forcing a crop."
            )

        # Aspect-preserving center trim (usually 0-4px for tiny rounding differences)
        if src_ratio > target_ratio:
            new_w = max(1, round(sh * target_ratio))
            x0 = (sw - new_w) // 2
            im = im.crop((x0, 0, x0 + new_w, sh))
        elif src_ratio < target_ratio:
            new_h = max(1, round(sw / target_ratio))
            y0 = (sh - new_h) // 2
            im = im.crop((0, y0, sw, y0 + new_h))

        upscaled = im.width < tw or im.height < th
        out = im.resize((tw, th), Image.Resampling.LANCZOS)

        if sharpen and upscaled:
            out = out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=45, threshold=2))

        dst_path.parent.mkdir(parents=True, exist_ok=True)
        out.save(dst_path, format="PNG", optimize=True)

    return {
        "slot": slot,
        "source": str(src_path),
        "source_size": [sw, sh],
        "output": str(dst_path),
        "output_size": [tw, th],
        "aspect_drift_pct": round(drift * 100.0, 2),
        "upscaled": upscaled,
        "bytes": dst_path.stat().st_size,
    }


def stitch_wechat(out_dir: Path, prefix: str = "") -> Optional[Dict[str, object]]:
    left_path = out_dir / f"{prefix}235x100.png"
    right_path = out_dir / f"{prefix}1x1.png"
    if not (left_path.exists() and right_path.exists()):
        return None

    with Image.open(left_path) as lim, Image.open(right_path) as rim:
        left_rgb = to_rgb(lim)
        right_rgb = to_rgb(rim)
        if left_rgb.size != SLOT_SPECS["235x100"]:
            raise ValueError(f"[wechat] left image size {left_rgb.size} != {SLOT_SPECS['235x100']}")
        if right_rgb.size != SLOT_SPECS["1x1"]:
            raise ValueError(f"[wechat] right image size {right_rgb.size} != {SLOT_SPECS['1x1']}")

        canvas = Image.new("RGB", WECHAT_SIZE, (0, 0, 0))
        canvas.paste(left_rgb, (0, 0))
        canvas.paste(right_rgb, (WECHAT_SEAM_X, 0))

        wechat_path = out_dir / f"{prefix}wechat_3618x1080.png"
        canvas.save(wechat_path, format="PNG", optimize=True)

    return {
        "slot": "wechat",
        "output": str(wechat_path),
        "output_size": list(WECHAT_SIZE),
        "seam_x": WECHAT_SEAM_X,
        "bytes": wechat_path.stat().st_size,
    }


# --------------------------------------------------------------------------- #
# QA Contact Sheet
# --------------------------------------------------------------------------- #


def draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    color: Tuple[int, int, int, int],
    width: int = 2,
    dash: int = 10,
    gap: int = 6,
) -> None:
    x0, y0, x1, y1 = box
    step = dash + gap
    for x in range(x0, x1, step):
        draw.line([(x, y0), (min(x + dash, x1), y0)], fill=color, width=width)
        draw.line([(x, y1), (min(x + dash, x1), y1)], fill=color, width=width)
    for y in range(y0, y1, step):
        draw.line([(x0, y), (x0, min(y + dash, y1))], fill=color, width=width)
        draw.line([(x1, y), (x1, min(y + dash, y1))], fill=color, width=width)


def apply_safe_overlay(im: Image.Image, slot: str) -> Image.Image:
    base = im.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = base.size

    if slot == "wechat":
        seam = round(w * (WECHAT_SEAM_X / WECHAT_SIZE[0]))
        # Left 2.35:1 safe box
        lm, tm, rm, bm = SAFE_MARGINS["235x100"]
        draw_dashed_rect(
            draw,
            (round(seam * lm), round(h * tm), round(seam * (1 - rm)), round(h * (1 - bm))),
            (34, 197, 94, 220),
            width=2,
        )
        # Right 1:1 safe box
        rw = w - seam
        lm2, tm2, rm2, bm2 = SAFE_MARGINS["1x1"]
        draw_dashed_rect(
            draw,
            (
                seam + round(rw * lm2),
                round(h * tm2),
                seam + round(rw * (1 - rm2)),
                round(h * (1 - bm2)),
            ),
            (34, 197, 94, 220),
            width=2,
        )
        # Seam line
        draw.line([(seam, 0), (seam, h)], fill=(56, 189, 248, 235), width=3)
    else:
        lm, tm, rm, bm = SAFE_MARGINS[slot]
        if slot == "3x4":
            # Bottom 15% mobile UI occlusion warning band
            band_y = round(h * (1.0 - bm))
            draw.rectangle([(0, band_y), (w, h)], fill=(239, 68, 68, 72))
            draw.line([(0, band_y), (w, band_y)], fill=(239, 68, 68, 220), width=2)
        draw_dashed_rect(
            draw,
            (round(w * lm), round(h * tm), round(w * (1 - rm)), round(h * (1 - bm))),
            (34, 197, 94, 220),
            width=2,
        )

    return Image.alpha_composite(base, overlay).convert("RGB")


def build_qa_sheet(out_dir: Path, prefix: str = "") -> Path:
    bg_color = (15, 23, 42)  # #0f172a
    border_color = (51, 65, 85)
    text_main = (241, 245, 249)
    text_sub = (148, 163, 184)

    font_title = load_font(24)
    font_sec = load_font(18)
    font_cap = load_font(14)

    board_w = 1800
    pad = 36
    gap = 28

    p16 = out_dir / f"{prefix}16x9.png"
    p43 = out_dir / f"{prefix}4x3.png"
    p34 = out_dir / f"{prefix}3x4.png"
    p11 = out_dir / f"{prefix}1x1.png"
    pwx = out_dir / f"{prefix}wechat_3618x1080.png"

    # Row 1: 16x9 (w=720, h=405) | 4x3 (w=540, h=405) | 3x4 (w=304, h=405)
    row1_items = []
    for slot, path, disp_size, label in [
        ("16x9", p16, (720, 405), "16:9 | 1920x1080 | Bilibili / YouTube"),
        ("4x3", p43, (540, 405), "4:3 | 1440x1080 | Horizontal Feed"),
        ("3x4", p34, (304, 405), "3:4 | 1080x1440 | Vertical (Red=15% UI)"),
    ]:
        if path.exists():
            with Image.open(path) as im:
                thumb = to_rgb(im).resize(disp_size, Image.Resampling.LANCZOS)
            thumb = apply_safe_overlay(thumb, slot)
            row1_items.append((thumb, label))

    # Row 2: WeChat 3618x1080 (scaled to w=1620, h=484)
    row2_img = None
    row2_label = "WeChat Composite | 3618x1080 (Left 2538x1080 + Right 1080x1080 | Cyan Seam X=2538)"
    if pwx.exists():
        with Image.open(pwx) as im:
            row2_img = apply_safe_overlay(
                to_rgb(im).resize((1620, 484), Image.Resampling.LANCZOS), "wechat"
            )

    # Row 3: Real-scale mobile feed thumbnails (1:1 CSS/feed pixel simulation)
    thumb_items = []
    for path, disp_size, label in [
        (p16, (240, 135), "16:9 @ 240px (Bilibili Card)"),
        (p43, (200, 150), "4:3 @ 200px (Feed Card)"),
        (p34, (180, 240), "3:4 @ 180px (2-Col Vertical)"),
        (p11, (88, 88), "1:1 @ 88px (WeChat Share)"),
    ]:
        if path.exists():
            with Image.open(path) as im:
                thumb_items.append((to_rgb(im).resize(disp_size, Image.Resampling.LANCZOS), label))

    # Compute dynamic height
    y = pad + 64
    row1_y = y
    if row1_items:
        y += 405 + 36 + gap
    row2_y = y
    if row2_img is not None:
        y += 484 + 36 + gap
    row3_y = y
    if thumb_items:
        y += 38 + 240 + 36 + pad
    else:
        y += pad

    canvas = Image.new("RGB", (board_w, max(600, y)), bg_color)
    draw = ImageDraw.Draw(canvas)

    draw.text((pad, pad), "VIDEO COVER QA SHEET", fill=text_main, font=font_title)
    draw.text(
        (pad, pad + 32),
        "Green dashed = Safe Zone | Red band (3:4) = 15% Bottom Platform UI | Cyan line = WeChat Seam X=2538",
        fill=text_sub,
        font=font_cap,
    )

    if row1_items:
        x = pad
        for img, label in row1_items:
            canvas.paste(img, (x, row1_y))
            draw.rectangle(
                [(x - 1, row1_y - 1), (x + img.width, row1_y + img.height)],
                outline=border_color,
                width=1,
            )
            draw.text((x, row1_y + img.height + 8), label, fill=text_sub, font=font_cap)
            x += img.width + gap

    if row2_img is not None:
        canvas.paste(row2_img, (pad, row2_y))
        draw.rectangle(
            [(pad - 1, row2_y - 1), (pad + row2_img.width, row2_y + row2_img.height)],
            outline=border_color,
            width=1,
        )
        draw.text((pad, row2_y + row2_img.height + 8), row2_label, fill=text_sub, font=font_cap)

    if thumb_items:
        draw.line([(pad, row3_y - 10), (board_w - pad, row3_y - 10)], fill=border_color, width=1)
        draw.text(
            (pad, row3_y),
            "MOBILE FEED THUMBNAILS (1:1 Pixel Simulation - Title must remain legible at small scale)",
            fill=text_main,
            font=font_sec,
        )
        tx = pad
        ty = row3_y + 34
        for img, label in thumb_items:
            canvas.paste(img, (tx, ty))
            draw.rectangle(
                [(tx - 1, ty - 1), (tx + img.width, ty + img.height)],
                outline=border_color,
                width=1,
            )
            draw.text((tx, ty + img.height + 8), label, fill=text_sub, font=font_cap)
            tx += max(img.width, 220) + 40

    qa_path = out_dir / f"{prefix}qa_sheet.png"
    canvas.save(qa_path, format="PNG", optimize=True)
    return qa_path


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Normalize multi-ratio video covers, stitch WeChat 3618x1080 composite, and build QA sheet."
    )
    p.add_argument("--out-dir", required=True, help="Output directory for final deliverables")
    p.add_argument("--r16x9", help="Source image for 16:9 (1920x1080)")
    p.add_argument("--r4x3", help="Source image for 4:3 (1440x1080)")
    p.add_argument("--r3x4", help="Source image for 3:4 (1080x1440)")
    p.add_argument("--r235x100", help="Source image for 2.35:1 (2538x1080)")
    p.add_argument("--r1x1", help="Source image for 1:1 (1080x1080)")
    p.add_argument("--prefix", default="", help="Optional filename prefix (e.g. 'ep01_')")
    p.add_argument("--no-sharpen", action="store_true", help="Disable subtle sharpen on upscale")
    p.add_argument(
        "--max-drift",
        type=float,
        default=MAX_ASPECT_DRIFT,
        help="Max allowed relative aspect ratio drift before erroring (default: 0.12)",
    )
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = args.prefix

    inputs = {
        "16x9": args.r16x9,
        "4x3": args.r4x3,
        "3x4": args.r3x4,
        "235x100": args.r235x100,
        "1x1": args.r1x1,
    }

    provided = {k: Path(v).resolve() for k, v in inputs.items() if v}
    if not provided:
        print("Error: provide at least one slot image (--r16x9 / --r4x3 / --r3x4 / --r235x100 / --r1x1).", file=sys.stderr)
        return 2

    report: Dict[str, object] = {"out_dir": str(out_dir), "slots": {}, "wechat": None, "qa_sheet": None}

    try:
        for slot, src in provided.items():
            dst = out_dir / f"{prefix}{slot}.png"
            report["slots"][slot] = normalize_slot(
                src,
                slot,
                dst,
                sharpen=not args.no_sharpen,
                max_drift=args.max_drift,
            )

        report["wechat"] = stitch_wechat(out_dir, prefix=prefix)
        qa_path = build_qa_sheet(out_dir, prefix=prefix)
        report["qa_sheet"] = str(qa_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
