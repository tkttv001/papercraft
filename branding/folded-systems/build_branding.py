"""Build YouTube channel branding assets and verification previews for Folded Systems."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent.parent
PREVIEW_DIR = REPO_ROOT / ".upload-debug" / "branding-preview"

# Palette matched to studio/packs/systems-pack.js (SYSTEMS_PALETTE)
PALETTE = {
    "stock": (244, 237, 224),          # #f4ede0 warm cardstock
    "cream": (239, 228, 206),          # #efe4ce limestone cream
    "ground_light": (220, 214, 198),   # #dcd6c6 drafting light
    "blueprint_blue": (53, 80, 112),   # #355070 blueprint blue
    "canal_turquoise": (78, 124, 133), # #4e7c85 canal turquoise
    "terracotta": (184, 93, 67),       # #b85d43 terracotta brick
    "brass": (200, 155, 60),           # #c89b3c drafting brass
    "brass_light": (223, 186, 100),    # #dfba64 lit brass
    "ink": (35, 39, 51),               # #232733 blueprint ink
}

AVATAR_SIZE = (1024, 1024)
# avatar_base.png has a ~41px dark picture-frame border on all 4 sides; crop cleanly inside it.
AVATAR_BORDER_CROP_PX = 44

BANNER_SIZE = (2560, 1440)
SAFE_X0, SAFE_Y0, SAFE_X1, SAFE_Y1 = 507, 508, 2053, 931  # YouTube 1546x423 safe zone
BANNER_MAX_BYTES = 5_500_000
AVATAR_MAX_BYTES = 4_000_000

EYEBROW_TEXT = "URBAN PLANNING  \u00b7  ENGINEERING  \u00b7  MINIATURE SYSTEMS"
TITLE_TEXT = "FOLDED SYSTEMS"
SUBTITLE_TEXT = "How Cities & The World Work \u2014 In Miniature"


def load_font(size: int, weight: int = 400, width: int = 100) -> ImageFont.FreeTypeFont:
    """Load Bahnschrift variable font (fallback to Segoe UI Bold/Regular)."""
    bahn = Path("C:/Windows/Fonts/bahnschrift.ttf")
    if bahn.exists():
        font = ImageFont.truetype(str(bahn), size)
        try:
            font.set_variation_by_axes([weight, width])
        except Exception:
            pass
        return font
    fallback = Path("C:/Windows/Fonts/segoeuib.ttf" if weight >= 600 else "C:/Windows/Fonts/segoeui.ttf")
    if not fallback.exists():
        raise FileNotFoundError(f"Required Windows vector fonts not found ({bahn}, {fallback})")
    return ImageFont.truetype(str(fallback), size)


def cover_resize(img: Image.Image, target_size: Tuple[int, int]) -> Image.Image:
    """Center-crop and resize RGB image to exact target_size without distortion."""
    img = img.convert("RGB")
    tw, th = target_size
    sw, sh = img.size
    scale = max(tw / sw, th / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    return resized.crop((left, top, left + tw, top + th))


def measure_tracked_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, tracking: float) -> float:
    glyph_widths = [draw.textlength(ch, font=font) for ch in text]
    return sum(glyph_widths) + tracking * max(0, len(text) - 1)


def draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    center_xy: Tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: Tuple[int, int, int, int],
    tracking: float = 0.0,
    shadow_fill: Tuple[int, int, int, int] | None = None,
    shadow_offset: Tuple[int, int] = (0, 3),
) -> Tuple[int, int, int, int]:
    """Draw horizontally centered text with uniform letter tracking and optional soft shadow."""
    glyph_widths = [draw.textlength(ch, font=font) for ch in text]
    total_w = sum(glyph_widths) + tracking * max(0, len(text) - 1)
    cx, cy = center_xy
    x = cx - total_w / 2.0

    bbox = draw.textbbox((0, 0), text, font=font)
    text_h = bbox[3] - bbox[1]
    y = cy - text_h / 2.0 - bbox[1]

    if shadow_fill is not None:
        sx = x + shadow_offset[0]
        sy = y + shadow_offset[1]
        for ch, gw in zip(text, glyph_widths):
            draw.text((sx, sy), ch, font=font, fill=shadow_fill)
            sx += gw + tracking

    cur_x = x
    for ch, gw in zip(text, glyph_widths):
        draw.text((cur_x, y), ch, font=font, fill=fill)
        cur_x += gw + tracking

    return (int(round(x)), int(round(cy - text_h / 2.0)), int(round(x + total_w)), int(round(cy + text_h / 2.0)))


def build_avatar(base_path: Path, out_path: Path) -> Path:
    """Build 1024x1024 YouTube avatar from generated papercraft emblem photo."""
    if not base_path.exists():
        raise FileNotFoundError(f"Missing avatar base image: {base_path}")

    raw = Image.open(base_path).convert("RGB")
    rw, rh = raw.size
    crop_px = int(round(min(rw, rh) * (AVATAR_BORDER_CROP_PX / 1024.0)))
    cropped = raw.crop((crop_px, crop_px, rw - crop_px, rh - crop_px))

    img = cover_resize(cropped, AVATAR_SIZE)
    img = ImageEnhance.Contrast(img).enhance(1.04)
    img = ImageEnhance.Sharpness(img).enhance(1.06)

    # Subtle radial corner darkening so the centered brass ring & aqueduct pop cleanly inside circular crops
    rgba = img.convert("RGBA")
    mask = Image.new("L", AVATAR_SIZE, 255)
    ImageDraw.Draw(mask).ellipse((96, 96, 928, 928), fill=0)
    mask = mask.filter(ImageFilter.GaussianBlur(72))
    dark_rim = Image.new("RGBA", AVATAR_SIZE, (*PALETTE["ink"], 68))
    rgba = Image.composite(Image.alpha_composite(rgba, dark_rim), rgba, mask)

    final_rgb = rgba.convert("RGB")
    final_rgb.save(out_path, format="PNG", optimize=True, compress_level=9)
    size_bytes = out_path.stat().st_size
    if size_bytes >= AVATAR_MAX_BYTES:
        raise RuntimeError(f"avatar.png exceeds 4 MB cap: {size_bytes} bytes")
    return out_path


def _create_soft_plate_mask(size: Tuple[int, int]) -> Image.Image:
    """Create a seamless elliptical contrast wash strictly behind the center typography."""
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    # Soft radial ellipse centered at (1335, 692) so it fades cleanly without horizontal seams
    draw.ellipse((865, 510, 1805, 874), fill=118)
    return mask.filter(ImageFilter.GaussianBlur(84))


def build_banner(base_path: Path, out_path: Path) -> Path:
    """Build 2560x1440 YouTube channel banner with typography strictly inside 1546x423 safe zone."""
    if not base_path.exists():
        raise FileNotFoundError(f"Missing banner base image: {base_path}")

    base = cover_resize(Image.open(base_path), BANNER_SIZE).convert("RGBA")

    # Subtle seamless radial contrast wash behind center typography (zero edges, zero windmill/crane overlap)
    plate_mask = _create_soft_plate_mask(BANNER_SIZE)
    plate_tint = Image.new("RGBA", BANNER_SIZE, (22, 28, 40, 210))
    tinted = Image.composite(Image.alpha_composite(base, plate_tint), base, plate_mask)

    overlay = Image.new("RGBA", BANNER_SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Visually centered in the open blueprint-slate gap between windmill (x<=888) and gantry crane (x>=1844)
    # while staying tightly centered inside YouTube's 1546x423 safe zone (507..2053, 508..931).
    cx = 1335.0
    cy = 694.0

    eyebrow_font = load_font(22, weight=600, width=95)
    title_font = load_font(96, weight=700, width=100)
    subtitle_font = load_font(34, weight=400, width=100)

    eyebrow_w = measure_tracked_width(draw, EYEBROW_TEXT, eyebrow_font, 2.8)
    title_w = measure_tracked_width(draw, TITLE_TEXT, title_font, 6.0)

    # Drafting-brass architectural frame strictly clear of windmill blades (left) and crane hook (right)
    half_frame = max(title_w / 2.0 + 46.0, eyebrow_w / 2.0 + 62.0)
    rule_x0 = max(898.0, cx - half_frame)
    rule_x1 = min(1772.0, cx + half_frame)
    top_y = 552.0
    bot_y = 840.0

    brass_rule = (*PALETTE["brass"], 220)
    brass_subtle = (*PALETTE["brass_light"], 140)

    # Top rule splits cleanly around eyebrow; bottom rule has a subtle center drafting diamond
    eyebrow_gap = eyebrow_w / 2.0 + 20.0
    draw.line([(rule_x0, top_y), (cx - eyebrow_gap, top_y)], fill=brass_rule, width=2)
    draw.line([(cx + eyebrow_gap, top_y), (rule_x1, top_y)], fill=brass_rule, width=2)
    draw.line([(rule_x0, bot_y), (cx - 16, bot_y)], fill=brass_rule, width=2)
    draw.line([(cx + 16, bot_y), (rule_x1, bot_y)], fill=brass_rule, width=2)

    # Precision drafting L-ticks at corners
    tick = 18
    for rx, sgnx in ((rule_x0, 1), (rule_x1, -1)):
        draw.line([(rx, top_y), (rx, top_y + tick)], fill=brass_rule, width=2)
        draw.line([(rx, bot_y - tick), (rx, bot_y)], fill=brass_rule, width=2)
        draw.line([(rx + 8 * sgnx, top_y + 8), (rx + 26 * sgnx, top_y + 8)], fill=brass_subtle, width=1)
        draw.line([(rx + 8 * sgnx, bot_y - 8), (rx + 26 * sgnx, bot_y - 8)], fill=brass_subtle, width=1)

    draw.polygon(
        [(cx, bot_y - 6), (cx + 7, bot_y), (cx, bot_y + 6), (cx - 7, bot_y)],
        fill=(*PALETTE["brass_light"], 240),
    )

    # Eyebrow
    draw_tracked_text(
        draw,
        (cx, top_y),
        EYEBROW_TEXT,
        eyebrow_font,
        fill=(*PALETTE["brass_light"], 255),
        tracking=2.8,
        shadow_fill=(18, 22, 30, 210),
        shadow_offset=(0, 2),
    )

    # Main title
    draw_tracked_text(
        draw,
        (cx, cy - 20),
        TITLE_TEXT,
        title_font,
        fill=(*PALETTE["stock"], 255),
        tracking=6.0,
        shadow_fill=(16, 20, 28, 225),
        shadow_offset=(0, 5),
    )

    # Subtitle
    draw_tracked_text(
        draw,
        (cx, cy + 72),
        SUBTITLE_TEXT,
        subtitle_font,
        fill=(*PALETTE["cream"], 250),
        tracking=1.1,
        shadow_fill=(16, 20, 28, 210),
        shadow_offset=(0, 3),
    )

    composed = Image.alpha_composite(tinted, overlay).convert("RGB")
    composed.save(out_path, format="PNG", optimize=True, compress_level=9)

    if out_path.stat().st_size > BANNER_MAX_BYTES:
        smoothed = composed.filter(ImageFilter.GaussianBlur(radius=0.35))
        smoothed.save(out_path, format="PNG", optimize=True, compress_level=9)
    if out_path.stat().st_size > BANNER_MAX_BYTES:
        jpg_path = out_path.with_suffix(".jpg")
        composed.save(jpg_path, format="JPEG", quality=94, subsampling=0, optimize=True)
        return jpg_path

    return out_path


def build_avatar_preview(avatar_path: Path, out_path: Path) -> Path:
    """Create circular-crop + 48x48 legibility preview image."""
    img = Image.open(avatar_path).convert("RGBA")
    canvas = Image.new("RGBA", (1560, 720), (*PALETTE["ink"], 255))
    draw = ImageDraw.Draw(canvas)
    title_f = load_font(24, weight=600)
    label_f = load_font(20, weight=400)

    draw.text((48, 32), "AVATAR CIRCULAR CROP & 48PX LEGIBILITY PREVIEW", font=title_f, fill=(*PALETTE["brass_light"], 255))

    # Left: 512x512 square with circular crop guide
    sq = img.resize((512, 512), Image.Resampling.LANCZOS)
    canvas.paste(sq, (48, 96))
    draw.ellipse((48, 96, 560, 608), outline=(*PALETTE["brass_light"], 230), width=3)
    draw.text((48, 628), "Square 1024x1024 (circle guide)", font=label_f, fill=(*PALETTE["cream"], 230))

    # Middle: 512x512 circular crop on YouTube dark card
    mask_512 = Image.new("L", (512, 512), 0)
    ImageDraw.Draw(mask_512).ellipse((0, 0, 511, 511), fill=255)
    circ_512 = Image.new("RGBA", (512, 512), (15, 15, 15, 255))
    circ_512.paste(sq, (0, 0), mask_512)
    canvas.paste(circ_512, (612, 96))
    draw.text((612, 628), "Circular Crop (YouTube Profile)", font=label_f, fill=(*PALETTE["cream"], 230))

    # Right: Small sizes (160px, 88px, 48px) on white & dark surfaces
    draw.rounded_rectangle((1176, 96, 1512, 340), radius=18, fill=(248, 248, 248, 255))
    draw.rounded_rectangle((1176, 364, 1512, 608), radius=18, fill=(15, 15, 15, 255))

    for idx, sz in enumerate((160, 88, 48)):
        m = Image.new("L", (sz, sz), 0)
        ImageDraw.Draw(m).ellipse((0, 0, sz - 1, sz - 1), fill=255)
        thumb = img.resize((sz, sz), Image.Resampling.LANCZOS)
        x_pos = 1200 + (0 if idx == 0 else 184 if idx == 1 else 210)
        y_light = 136 if idx == 0 else 136 if idx == 1 else 256
        y_dark = 404 if idx == 0 else 404 if idx == 1 else 524
        canvas.paste(thumb, (x_pos, y_light), m)
        canvas.paste(thumb, (x_pos, y_dark), m)

    draw.text((1176, 628), "160px / 88px / 48px (Light & Dark)", font=label_f, fill=(*PALETTE["cream"], 230))
    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def _draw_dashed_rect(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    color: Tuple[int, int, int, int],
    width: int = 4,
    dash: int = 24,
    gap: int = 16,
) -> None:
    x0, y0, x1, y1 = box
    for x in range(x0, x1, dash + gap):
        draw.line([(x, y0), (min(x + dash, x1), y0)], fill=color, width=width)
        draw.line([(x, y1), (min(x + dash, x1), y1)], fill=color, width=width)
    for y in range(y0, y1, dash + gap):
        draw.line([(x0, y), (x0, min(y + dash, y1))], fill=color, width=width)
        draw.line([(x1, y), (x1, min(y + dash, y1))], fill=color, width=width)


def build_banner_preview(banner_path: Path, out_path: Path) -> Path:
    """Overlay YouTube TV / Desktop / Mobile Safe Zone dashed guides on banner."""
    img = Image.open(banner_path).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    label_f = load_font(30, weight=700)

    # TV Full (2560x1440)
    _draw_dashed_rect(draw, (8, 8, 2551, 1431), (78, 124, 133, 240), width=6)
    draw.rectangle((24, 20, 480, 72), fill=(35, 39, 51, 210))
    draw.text((38, 28), "TV FULL: 2560 x 1440", font=label_f, fill=(244, 237, 224, 255))

    # Desktop strip (2560x423 -> y: 508..931)
    _draw_dashed_rect(draw, (6, SAFE_Y0, 2553, SAFE_Y1), (223, 186, 100, 245), width=5)
    draw.rectangle((24, SAFE_Y0 + 14, 520, SAFE_Y0 + 66), fill=(35, 39, 51, 215))
    draw.text((38, SAFE_Y0 + 22), "DESKTOP MAX: 2560 x 423", font=label_f, fill=(223, 186, 100, 255))

    # Mobile/All-Device Safe Zone (1546x423 -> x: 507..2053, y: 508..931)
    _draw_dashed_rect(draw, (SAFE_X0, SAFE_Y0, SAFE_X1, SAFE_Y1), (255, 110, 80, 255), width=6, dash=20, gap=12)
    draw.rectangle((SAFE_X0 + 16, SAFE_Y0 - 62, SAFE_X0 + 610, SAFE_Y0 - 10), fill=(184, 93, 67, 235))
    draw.text((SAFE_X0 + 30, SAFE_Y0 - 54), "SAFE ZONE (ALL DEVICES): 1546 x 423", font=label_f, fill=(255, 255, 255, 255))

    composed = Image.alpha_composite(img, overlay).convert("RGB")
    composed.save(out_path, format="PNG", optimize=True)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Folded Systems YouTube branding assets.")
    parser.add_argument("--avatar-base", type=Path, default=BASE_DIR / "avatar-base.png")
    parser.add_argument("--banner-base", type=Path, default=BASE_DIR / "banner-base.png")
    parser.add_argument("--preview-dir", type=Path, default=PREVIEW_DIR)
    args = parser.parse_args()

    args.preview_dir.mkdir(parents=True, exist_ok=True)
    avatar_out = build_avatar(args.avatar_base, BASE_DIR / "avatar.png")
    banner_out = build_banner(args.banner_base, BASE_DIR / "banner.png")

    avatar_preview = build_avatar_preview(avatar_out, args.preview_dir / "avatar_circle_preview.png")
    banner_preview = build_banner_preview(banner_out, args.preview_dir / "banner_safezone_preview.png")

    for label, p in (
        ("avatar", avatar_out),
        ("banner", banner_out),
        ("avatar_preview", avatar_preview),
        ("banner_preview", banner_preview),
    ):
        with Image.open(p) as im:
            mb = p.stat().st_size / (1024 * 1024)
            print(f"{label}: {p} | {im.size[0]}x{im.size[1]} | {im.mode} | {mb:.2f} MB ({p.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
