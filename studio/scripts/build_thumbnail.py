#!/usr/bin/env python3
"""Build YouTube High-CTR 1280x720 JPEG thumbnails for Folded Systems episodes.

Deterministic, fail-fast Pillow pipeline:
- Parses `## 5. Thumbnail Overlay Guide` from `youtube-package.md` (with explicit CLI overrides).
- Resizes/crops 16:9 frame to exact 1280x720, applies gentle micro-contrast + sharpening.
- Applies a smooth upper-left dark slate scrim (#141822, <=72% alpha) leaving subject & bottom-right clean.
- Renders Folded Systems left brass bar (#C89B3C), optional pill badge, and 2 bold condensed uppercase lines.
- Outputs 1280x720 RGB JPEG (quality=95, subsampling=0, optimize=True) strictly <= 1,800,000 bytes.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import math
import os
from pathlib import Path
import re
from typing import Sequence

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

THUMB_SIZE = (1280, 720)
MAX_THUMB_BYTES = 1_800_000
JPEG_QUALITY = 95
JPEG_SUBSAMPLING = 0

PALETTE = {
    "cream": (246, 239, 224),   # #F6EFE0
    "amber": (240, 190, 76),    # #F0BE4C
    "brass": (200, 155, 60),    # #C89B3C
    "slate": (20, 24, 34),      # #141822
}

DEFAULT_FONT_PATHS: tuple[Path, ...] = (
    Path("C:/Windows/Fonts/bahnschrift.ttf"),
    Path("C:/Windows/Fonts/impact.ttf"),
    Path("C:/Windows/Fonts/segoeuib.ttf"),
)


@dataclass(frozen=True)
class ThumbnailOverlaySpec:
    line1: str
    line2: str
    pill: str | None = None


def load_font(
    size: int,
    weight: int = 700,
    width: int = 80,
    font_paths: Sequence[Path] | None = None,
) -> ImageFont.FreeTypeFont:
    """Load Bahnschrift Condensed Bold (weight/width axes) with Impact / Segoe UI Bold fallback."""
    candidates = list(font_paths) if font_paths is not None else list(DEFAULT_FONT_PATHS)
    for path in candidates:
        p = Path(path)
        if not p.is_file():
            continue
        font = ImageFont.truetype(str(p), size)
        try:
            axes = font.get_variation_axes() if hasattr(font, "get_variation_axes") else []
            if axes and len(axes) >= 2:
                w_clamped = max(axes[0]["minimum"], min(axes[0]["maximum"], weight))
                wd_clamped = max(axes[1]["minimum"], min(axes[1]["maximum"], width))
                font.set_variation_by_axes([w_clamped, wd_clamped])
        except Exception:
            pass
        return font
    joined = ", ".join(str(p) for p in candidates)
    raise FileNotFoundError(f"[build_thumbnail] No usable thumbnail font found among: {joined}")


def cover_resize(img: Image.Image, target_size: tuple[int, int] = THUMB_SIZE) -> Image.Image:
    """Center-crop and LANCZOS-resize RGB image to exact target_size without distortion."""
    rgb = img.convert("RGB")
    tw, th = target_size
    sw, sh = rgb.size
    if sw <= 0 or sh <= 0:
        raise ValueError(f"[build_thumbnail] Invalid source image dimensions: {sw}x{sh}")
    scale = max(tw / sw, th / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    return resized.crop((left, top, left + tw, top + th))


def _clean_hook_text(raw: str) -> str:
    text = raw.strip()
    # Remove trailing markdown notes like *(...)*
    text = re.sub(r"\s*\*+\([^)]*\)\*+\s*$", "", text).strip()
    # Unwrap bold/backticks/quotes repeatedly
    changed = True
    while changed and text:
        changed = False
        for left, right in (("**", "**"), ("__", "__"), ("`", "`"), ('"', '"'), ("'", "'"), ("*", "*")):
            if len(text) >= len(left) + len(right) and text.startswith(left) and text.endswith(right):
                text = text[len(left) : len(text) - len(right)].strip()
                changed = True
    text = re.sub(r"^\*+|\*+$", "", text).strip()
    text = re.sub(r"\s+", " ", text)
    return text.upper()


def _extract_section_5(md_text: str) -> str:
    match = re.search(r"(?m)^##\s+5\b.*$", md_text)
    if not match:
        return ""
    rest = md_text[match.end() :]
    next_heading = re.search(r"(?m)^##\s+\d+\b|^##\s+[^#\s]", rest)
    return rest[: next_heading.start()] if next_heading else rest


def _extract_labeled_value(line: str) -> str:
    # Prefer bold/backticked value after colon if present, e.g. Line 1 (...): **`ZERO PUMPS`**
    after_colon = line.split(":", 1)[1].strip() if ":" in line else line.strip()
    m = re.search(r"\*\*`([^`]+)`\*\*|`([^`]+)`|\*\*([^*]+)\*\*", after_colon)
    if m:
        chosen = next((g for g in m.groups() if g is not None), "")
        return _clean_hook_text(chosen)
    return _clean_hook_text(after_colon)


def parse_package_thumbnail_guide(package_path: Path) -> ThumbnailOverlaySpec:
    """Parse `## 5. Thumbnail Overlay Guide` from youtube-package.md into Line 1, Line 2, and optional Pill."""
    pkg = Path(package_path).expanduser().resolve()
    if not pkg.is_file():
        raise FileNotFoundError(f"[build_thumbnail] YouTube package file not found: {pkg}")
    text = pkg.read_text(encoding="utf-8-sig")
    sec5 = _extract_section_5(text)
    if not sec5.strip():
        raise ValueError(f"[build_thumbnail] Missing '## 5. Thumbnail Overlay Guide' section in {pkg}")

    line1 = ""
    line2 = ""
    pill: str | None = None

    for raw_line in sec5.splitlines():
        s = raw_line.strip()
        if not s:
            continue
        if not line1 and re.match(r"^[-*]?\s*(?:\*\*)?(?:Line\s*1|Variant\s*A)\b", s, flags=re.IGNORECASE):
            line1 = _extract_labeled_value(s)
            continue
        if not line2 and re.match(r"^[-*]?\s*(?:\*\*)?(?:Line\s*2|Variant\s*B)\b", s, flags=re.IGNORECASE):
            line2 = _extract_labeled_value(s)
            continue
        if pill is None and re.match(r"^[-*]?\s*(?:\*\*)?(?:Pill|Badge)\b", s, flags=re.IGNORECASE):
            val = _extract_labeled_value(s)
            if val:
                pill = val
            continue
        if pill is None and re.match(
            r"^[-*]?\s*(?:\*\*)?(?:Optional\s+Micro\s+Arrow\s*/\s*Callout|Callout)\b", s, flags=re.IGNORECASE
        ):
            after = s.split(":", 1)[1] if ":" in s else s
            # Look for explicit callout inside trailing (`TEXT`) or **`TEXT`**
            paren_backtick = re.findall(r"\(\s*`([^`]+)`\s*\)", after)
            if paren_backtick:
                pill = _clean_hook_text(paren_backtick[-1])
            else:
                bold_bt = re.search(r"\*\*`([^`]+)`\*\*", after)
                if bold_bt:
                    pill = _clean_hook_text(bold_bt.group(1))
                else:
                    upper_bt = [c for c in re.findall(r"`([^`]+)`", after) if c == c.upper() and any(ch.isalpha() for ch in c)]
                    if upper_bt:
                        pill = _clean_hook_text(upper_bt[-1])

    if not line1 and not line2:
        raise ValueError(
            f"[build_thumbnail] Could not extract Line 1 / Line 2 hook text from Section 5 of {pkg}"
        )
    return ThumbnailOverlaySpec(line1=line1, line2=line2, pill=pill or None)


def _create_upper_left_scrim(
    size: tuple[int, int],
    block_right: float,
    block_bottom: float,
    max_alpha: int = 184,
) -> Image.Image:
    """Create a smooth radial/elliptical upper-left #141822 scrim fading cleanly to 0 before center."""
    w, h = size
    # Build on 1/4 grid for speed + smooth upsampling (no NumPy dependency needed)
    gw, gh = max(64, w // 4), max(36, h // 4)
    ax = min(0.20, max(0.11, (block_right * 0.30) / w))
    ay = min(0.22, max(0.12, (block_bottom * 0.42) / h))
    # Ensure scrim reaches 0% cleanly before center subject (~x=0.58W, y=0.50H)
    rx = max(0.32, min(0.42, (block_right + 145.0) / w - ax))
    ry = max(0.24, min(0.34, (block_bottom + 125.0) / h - ay))

    alpha_bytes = bytearray(gw * gh)
    idx = 0
    for py in range(gh):
        ny = (py + 0.5) / gh
        dy = max(0.0, ny - ay) / ry
        dy2 = dy * dy
        for px in range(gw):
            nx = (px + 0.5) / gw
            dx = max(0.0, nx - ax) / rx
            r = math.sqrt(dx * dx + dy2)
            if r >= 1.0:
                alpha_bytes[idx] = 0
            elif r <= 0.0:
                alpha_bytes[idx] = max_alpha
            else:
                falloff = 0.5 * (1.0 + math.cos(math.pi * r))
                alpha_bytes[idx] = int(round(max_alpha * (falloff ** 1.15)))
            idx += 1

    mask = Image.frombytes("L", (gw, gh), bytes(alpha_bytes))
    mask = mask.resize((w, h), Image.Resampling.BICUBIC)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=14))
    scrim = Image.new("RGBA", (w, h), (*PALETTE["slate"], 0))
    scrim.putalpha(mask)
    return scrim


def _fit_display_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: float,
    start_size: int = 88,
    min_size: int = 52,
    weight: int = 700,
    width: int = 80,
    font_paths: Sequence[Path] | None = None,
) -> tuple[ImageFont.FreeTypeFont, int]:
    if not text:
        return load_font(start_size, weight=weight, width=width, font_paths=font_paths), start_size
    for sz in range(start_size, min_size - 1, -2):
        font = load_font(sz, weight=weight, width=width, font_paths=font_paths)
        stroke_w = max(2, round(sz * 0.042))
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_w)
        if (bbox[2] - bbox[0]) <= max_width:
            return font, sz
    return load_font(min_size, weight=weight, width=width, font_paths=font_paths), min_size


def _measure_cap_metrics(
    draw: ImageDraw.ImageDraw,
    font: ImageFont.FreeTypeFont,
    stroke_w: int,
) -> tuple[int, int]:
    """Return (cap_top_offset, cap_height) using uppercase 'H' so lines align evenly."""
    bbox = draw.textbbox((0, 0), "H", font=font, stroke_width=stroke_w)
    return bbox[1], max(1, bbox[3] - bbox[1])


def render_thumbnail(
    input_path: Path,
    output_path: Path,
    line1: str,
    line2: str,
    pill: str | None = None,
    *,
    font_paths: Sequence[Path] | None = None,
) -> dict[str, object]:
    """Render High-CTR 1280x720 RGB JPEG thumbnail and assert strict YouTube size compliance."""
    src = Path(input_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"[build_thumbnail] Input thumbnail source not found: {src}")
    if src.stat().st_size <= 0:
        raise ValueError(f"[build_thumbnail] Input thumbnail source is empty (0 bytes): {src}")

    clean_l1 = _clean_hook_text(line1)
    clean_l2 = _clean_hook_text(line2)
    clean_pill = _clean_hook_text(pill) if pill and pill.strip() else None
    if not clean_l1 and not clean_l2:
        raise ValueError("[build_thumbnail] At least one hook line (line1/line2) must be non-empty.")

    with Image.open(src) as opened:
        base = cover_resize(opened, THUMB_SIZE)

    # High-CTR papercraft micro-contrast & gentle edge crispness
    base = ImageEnhance.Contrast(base).enhance(1.10)
    base = ImageEnhance.Color(base).enhance(1.08)
    base = base.filter(ImageFilter.UnsharpMask(radius=1.2, percent=65, threshold=3))

    measure_draw = ImageDraw.Draw(base)
    bar_x = 46
    bar_w = 10
    text_x = bar_x + bar_w + 18  # 74
    max_text_w = 556.0            # text_x + max_text_w = 630 (< 640 left half)

    # Fit pill badge (if present)
    pill_font: ImageFont.FreeTypeFont | None = None
    pill_box_w = 0
    pill_box_h = 0
    pill_pad_x = 14
    pill_pad_y = 7
    if clean_pill:
        pill_font, _ = _fit_display_font(
            measure_draw,
            clean_pill,
            max_width=max_text_w - 2 * pill_pad_x,
            start_size=25,
            min_size=16,
            weight=700,
            width=90,
            font_paths=font_paths,
        )
        p_cap_top, p_cap_h = _measure_cap_metrics(measure_draw, pill_font, stroke_w=0)
        p_bb = measure_draw.textbbox((0, 0), clean_pill, font=pill_font)
        pill_box_w = int(math.ceil((p_bb[2] - p_bb[0]) + 2 * pill_pad_x))
        pill_box_h = int(math.ceil(p_cap_h + 2 * pill_pad_y))

    # Fit headline lines while keeping Line 1 & Line 2 cohesive in size
    f1, sz1 = _fit_display_font(measure_draw, clean_l1, max_text_w, start_size=88, font_paths=font_paths)
    f2, sz2 = _fit_display_font(measure_draw, clean_l2, max_text_w, start_size=88, font_paths=font_paths)
    if clean_l1 and clean_l2:
        # Keep sizes within 6pt of each other for visual unity
        if sz1 > sz2 + 6:
            sz1 = sz2 + 6
            f1 = load_font(sz1, weight=700, width=80, font_paths=font_paths)
        elif sz2 > sz1 + 6:
            sz2 = sz1 + 6
            f2 = load_font(sz2, weight=700, width=80, font_paths=font_paths)

    sw1 = max(2, round(sz1 * 0.042))
    sw2 = max(2, round(sz2 * 0.042))

    # Compute exact vertical stack coordinates in upper-left quadrant
    stack_top = 32
    cur_y = stack_top
    pill_rect: tuple[int, int, int, int] | None = None
    pill_text_pos: tuple[int, int] | None = None
    if clean_pill and pill_font is not None:
        p_cap_top, _ = _measure_cap_metrics(measure_draw, pill_font, stroke_w=0)
        p_bb = measure_draw.textbbox((0, 0), clean_pill, font=pill_font)
        pill_rect = (text_x, cur_y, text_x + pill_box_w, cur_y + pill_box_h)
        pill_text_pos = (text_x + pill_pad_x - p_bb[0], cur_y + pill_pad_y - p_cap_top)
        cur_y += pill_box_h + 10

    line_placements: list[tuple[str, ImageFont.FreeTypeFont, int, tuple[int, int, int, int], int, int]] = []
    max_line_right = text_x + pill_box_w
    for idx, (txt, font, stroke_w, color) in enumerate((
        (clean_l1, f1, sw1, (*PALETTE["cream"], 255)),
        (clean_l2, f2, sw2, (*PALETTE["amber"], 255)),
    )):
        if not txt:
            continue
        cap_top, cap_h = _measure_cap_metrics(measure_draw, font, stroke_w=stroke_w)
        bb = measure_draw.textbbox((0, 0), txt, font=font, stroke_width=stroke_w)
        draw_x = text_x - bb[0]
        draw_y = cur_y - cap_top
        line_placements.append((txt, font, stroke_w, color, draw_x, draw_y))
        max_line_right = max(max_line_right, draw_x + bb[2])
        # Respect slight descenders (e.g. comma in '1,000 YEARS') before next line
        visual_bottom = max(cur_y + cap_h, draw_y + bb[3])
        cur_y = visual_bottom + (8 if idx == 0 and clean_l2 else 0)
    stack_bottom = cur_y
    if line_placements:
        last_txt, last_font, last_sw, _, _, last_dy = line_placements[-1]
        _, last_cap_h = _measure_cap_metrics(measure_draw, last_font, stroke_w=last_sw)
        last_cap_top, _ = _measure_cap_metrics(measure_draw, last_font, stroke_w=last_sw)
        stack_bottom = max(stack_bottom, last_dy + last_cap_top + last_cap_h)

    # 1. Smooth dark slate radial scrim behind text block
    scrim = _create_upper_left_scrim(THUMB_SIZE, float(max_line_right), float(stack_bottom))
    composed = Image.alpha_composite(base.convert("RGBA"), scrim)

    # 2. Soft drop shadow layer (left brass bar + pill + display text)
    shadow_layer = Image.new("RGBA", THUMB_SIZE, (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow_layer)
    s_draw.rounded_rectangle(
        (bar_x + 2, stack_top + 4, bar_x + bar_w + 2, stack_bottom + 4),
        radius=3,
        fill=(*PALETTE["slate"], 210),
    )
    if pill_rect is not None:
        s_draw.rounded_rectangle(
            (pill_rect[0] + 2, pill_rect[1] + 4, pill_rect[2] + 2, pill_rect[3] + 4),
            radius=8,
            fill=(*PALETTE["slate"], 190),
        )
    for txt, font, stroke_w, _, dx, dy in line_placements:
        s_draw.text(
            (dx + 2, dy + 6),
            txt,
            font=font,
            fill=(*PALETTE["slate"], 220),
            stroke_width=stroke_w,
            stroke_fill=(*PALETTE["slate"], 220),
        )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=4))
    composed = Image.alpha_composite(composed, shadow_layer)

    # 3. Foreground graphics layer: Folded Systems brass bar, pill badge, crisp stroked typography
    fg = Image.new("RGBA", THUMB_SIZE, (0, 0, 0, 0))
    fg_draw = ImageDraw.Draw(fg)
    fg_draw.rounded_rectangle(
        (bar_x, stack_top, bar_x + bar_w, stack_bottom),
        radius=3,
        fill=(*PALETTE["brass"], 255),
    )

    if pill_rect is not None and pill_text_pos is not None and pill_font is not None and clean_pill:
        fg_draw.rounded_rectangle(
            pill_rect,
            radius=8,
            fill=(*PALETTE["slate"], 230),
            outline=(*PALETTE["brass"], 245),
            width=2,
        )
        fg_draw.text(pill_text_pos, clean_pill, font=pill_font, fill=(*PALETTE["cream"], 255))

    for txt, font, stroke_w, color, dx, dy in line_placements:
        fg_draw.text(
            (dx, dy),
            txt,
            font=font,
            fill=color,
            stroke_width=stroke_w,
            stroke_fill=(*PALETTE["slate"], 248),
        )

    final_rgb = Image.alpha_composite(composed, fg).convert("RGB")
    if final_rgb.size != THUMB_SIZE:
        raise RuntimeError(f"[build_thumbnail] Output size mismatch: {final_rgb.size} != {THUMB_SIZE}")

    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out.with_suffix(".tmp.jpg")
    try:
        final_rgb.save(
            tmp_out,
            format="JPEG",
            quality=JPEG_QUALITY,
            subsampling=JPEG_SUBSAMPLING,
            optimize=True,
        )
        os.replace(tmp_out, out)
    finally:
        if tmp_out.exists():
            try:
                tmp_out.unlink()
            except OSError:
                pass

    if not out.is_file():
        raise RuntimeError(f"[build_thumbnail] Output file was not created: {out}")
    size_bytes = out.stat().st_size
    if size_bytes <= 0 or size_bytes > MAX_THUMB_BYTES:
        raise RuntimeError(
            f"[build_thumbnail] Thumbnail size {size_bytes} bytes violates strict limit (1..{MAX_THUMB_BYTES}): {out}"
        )

    return {
        "output": str(out),
        "width": final_rgb.size[0],
        "height": final_rgb.size[1],
        "bytes": size_bytes,
        "line1": clean_l1,
        "line2": clean_l2,
        "pill": clean_pill,
    }


def resolve_ep_paths(
    ep_dir: Path | None,
    input_path: Path | None,
    output_path: Path | None,
    package_path: Path | None,
) -> tuple[Path, Path, Path | None]:
    """Resolve input image, output JPG, and optional youtube-package.md from CLI args / --ep."""
    ep = ep_dir.expanduser().resolve() if ep_dir else None
    if ep is not None and not ep.is_dir():
        raise FileNotFoundError(f"[build_thumbnail] Episode directory not found: {ep}")

    resolved_in = input_path.expanduser().resolve() if input_path else None
    if resolved_in is None:
        if ep is None:
            raise ValueError("[build_thumbnail] Specify --input or --ep.")
        for rel in (
            "frames/thumbnail.png",
            "thumbnail-raw.png",
            "output/thumbnail-raw.png",
            "thumbnail-16x9.png",
            "output/thumbnail-16x9.png",
        ):
            cand = ep / rel
            if cand.is_file():
                resolved_in = cand
                break
        if resolved_in is None:
            raise FileNotFoundError(f"[build_thumbnail] Could not find raw thumbnail PNG in episode dir: {ep}")

    resolved_out = output_path.expanduser().resolve() if output_path else None
    if resolved_out is None:
        if ep is None:
            raise ValueError("[build_thumbnail] Specify --output or --ep.")
        if (ep / "output").is_dir():
            resolved_out = ep / "output" / "thumbnail-16x9.jpg"
        else:
            resolved_out = ep / "thumbnail-16x9.jpg"

    resolved_pkg = package_path.expanduser().resolve() if package_path else None
    if resolved_pkg is None and ep is not None:
        cand_pkg = ep / "youtube-package.md"
        if cand_pkg.is_file():
            resolved_pkg = cand_pkg

    return resolved_in, resolved_out, resolved_pkg


def build_from_args(args: argparse.Namespace) -> dict[str, object]:
    in_path, out_path, pkg_path = resolve_ep_paths(args.ep, args.input, args.output, args.package)

    parsed: ThumbnailOverlaySpec | None = None
    if pkg_path is not None:
        parsed = parse_package_thumbnail_guide(pkg_path)

    line1 = args.line1 if args.line1 is not None else (parsed.line1 if parsed else None)
    line2 = args.line2 if args.line2 is not None else (parsed.line2 if parsed else None)
    pill = args.pill if args.pill is not None else (parsed.pill if parsed else None)

    if not line1 and not line2:
        raise ValueError(
            "[build_thumbnail] Missing hook text: provide --package <youtube-package.md> with Section 5 "
            "or explicit --line1 / --line2."
        )

    return render_thumbnail(in_path, out_path, line1 or "", line2 or "", pill)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ep", type=Path, help="Episode or export directory (auto-discovers input, output, youtube-package.md)")
    parser.add_argument("--input", type=Path, help="Source raw 16:9 image (PNG/JPG)")
    parser.add_argument("--output", type=Path, help="Destination 1280x720 JPEG path")
    parser.add_argument("--package", type=Path, help="youtube-package.md containing `## 5. Thumbnail Overlay Guide`")
    parser.add_argument("--line1", help="Override Line 1 hook text (uppercase cream #F6EFE0)")
    parser.add_argument("--line2", help="Override Line 2 hook text (uppercase amber #F0BE4C)")
    parser.add_argument("--pill", help="Override optional callout pill text (pass empty string to omit)")
    args = parser.parse_args()

    res = build_from_args(args)
    kb = res["bytes"] / 1024.0
    print(
        f"[build_thumbnail] OK {res['output']} | {res['width']}x{res['height']} | "
        f"{kb:.1f} KB ({res['bytes']} bytes) | L1={res['line1']!r} L2={res['line2']!r} PILL={res['pill']!r}"
    )


if __name__ == "__main__":
    main()
