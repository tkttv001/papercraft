"""Unit tests for studio/scripts/build_thumbnail.py, assemble_episode thumbnail hook, and archive_and_clean."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from studio.scripts import archive_and_clean  # noqa: E402
from studio.scripts import assemble_episode  # noqa: E402
from studio.scripts import build_thumbnail  # noqa: E402
from tools import upload_youtube  # noqa: E402


def _make_sample_frame(path: Path, size: tuple[int, int] = (1920, 1080)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    gw, gh = 160, 90
    grad = Image.new("RGB", (gw, gh))
    px = grad.load()
    for y in range(gh):
        for x in range(gw):
            r = int(160 + 70 * (x / max(1, gw - 1)))
            g = int(125 + 65 * (y / max(1, gh - 1)))
            b = int(75 + 60 * ((x + y) / max(1, gw + gh - 2)))
            px[x, y] = (r, g, b)
    grad.resize(size, Image.Resampling.BILINEAR).save(path, format="PNG")
    return path


def _write_sample_package(
    path: Path,
    *,
    thumb_ref: str = "output/thumbnail-16x9.jpg",
    line1: str = "ZERO PUMPS",
    line2: str = "30M LITERS/DAY",
    callout: str = "0.034% SLOPE",
    ep_slug: str = "s1e01-roman-aqueduct",
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""# YouTube Publishing Package: {ep_slug}

- **16:9 Master:** `output/{ep_slug}-1080p.mp4`
- **Subtitles:** `output/{ep_slug}.srt`
- **Thumbnail:** `{thumb_ref}`

## 1. High-CTR English Title Options (< 65 chars)

1. **How Roman Aqueducts Moved Water With Zero Pumps** *(50 chars)*

## 2. SEO Documentary Description

```text
Engineering documentary description.
```

## 4. English Tags / Keywords

`roman aqueduct,folded systems,civil engineering`

## 5. Thumbnail Overlay Guide (`{thumb_ref}`)

- **Base Still:** `frames/thumbnail.png`
- **Text Overlay (Top-Left Safe Zone):**
  - Line 1 (Cream White `#f6efe0`): **`{line1}`**
  - Line 2 (Warm Amber Brass `#e8b848`): **`{line2}`**
- **Optional Micro Arrow / Callout:** Clean thin cream arrow pointing toward the top channel (`{callout}`).
- **Keep Bottom-Right Clear:** Duration badge occupies bottom-right.

## 6. YouTube Shorts Subscriber Funnel Checklist

1. **Short 01 (`output/short01-test-9x16.mp4` — 40.0s):**
   - **Title:** `Short Title One #shorts`
   - **Related Video Link:** `{ep_slug}-1080p.mp4`
""",
        encoding="utf-8",
    )
    return path


class TestThumbnailBuilder(unittest.TestCase):
    def test_render_1280x720_rgb_jpeg_under_1_8mb_and_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _make_sample_frame(root / "raw.png", (1920, 1080))
            out_a = root / "thumb_a.jpg"
            out_b = root / "thumb_b.jpg"

            res_a = build_thumbnail.render_thumbnail(
                src, out_a, "1,000 YEARS", "ON WOOD", "NO CONCRETE · NO ROT"
            )
            res_b = build_thumbnail.render_thumbnail(
                src, out_b, "1,000 YEARS", "ON WOOD", "NO CONCRETE · NO ROT"
            )

            self.assertTrue(out_a.is_file())
            self.assertEqual(res_a["width"], 1280)
            self.assertEqual(res_a["height"], 720)
            self.assertLessEqual(res_a["bytes"], build_thumbnail.MAX_THUMB_BYTES)
            self.assertGreater(res_a["bytes"], 10_000)
            self.assertEqual(out_a.read_bytes(), out_b.read_bytes())
            self.assertEqual(res_a["bytes"], res_b["bytes"])

            with Image.open(out_a) as im:
                self.assertEqual(im.format, "JPEG")
                self.assertEqual(im.size, (1280, 720))
                self.assertEqual(im.mode, "RGB")

            # Verify upper-left corner is darkened by scrim while bottom-right stays bright
            with Image.open(out_a) as im:
                tl_pixel = im.getpixel((12, 12))
                br_pixel = im.getpixel((1200, 680))
                self.assertLess(sum(tl_pixel), sum(br_pixel))

    def test_section5_parser_and_cli_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = _make_sample_frame(root / "frames" / "thumbnail.png", (1600, 1000))
            (root / "output").mkdir(parents=True, exist_ok=True)
            pkg = _write_sample_package(
                root / "youtube-package.md",
                line1="26M MOUNTAIN CLIMB",
                line2="NO PUMPS",
                callout="GRAVITY FUEL",
            )

            spec = build_thumbnail.parse_package_thumbnail_guide(pkg)
            self.assertEqual(spec.line1, "26M MOUNTAIN CLIMB")
            self.assertEqual(spec.line2, "NO PUMPS")
            self.assertEqual(spec.pill, "GRAVITY FUEL")

            # CLI run via --ep auto-discovers frames/thumbnail.png, youtube-package.md, output/thumbnail-16x9.jpg
            # and honors explicit --line1 / --pill overrides
            out_jpg = root / "output" / "thumbnail-16x9.jpg"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "studio" / "scripts" / "build_thumbnail.py"),
                    "--ep",
                    str(root),
                    "--line1",
                    "26M CLIMB",
                    "--pill",
                    "50,000-TON SHIPS",
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("L1='26M CLIMB'", proc.stdout)
            self.assertIn("L2='NO PUMPS'", proc.stdout)
            self.assertIn("PILL='50,000-TON SHIPS'", proc.stdout)
            self.assertTrue(out_jpg.is_file())
            self.assertLessEqual(out_jpg.stat().st_size, build_thumbnail.MAX_THUMB_BYTES)

            # Empty --pill omits pill cleanly
            out_no_pill = root / "output" / "no_pill.jpg"
            proc2 = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "studio" / "scripts" / "build_thumbnail.py"),
                    "--input",
                    str(src),
                    "--output",
                    str(out_no_pill),
                    "--package",
                    str(pkg),
                    "--pill",
                    "",
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("PILL=None", proc2.stdout)
            self.assertTrue(out_no_pill.is_file())

    def test_font_fallback_and_fail_fast_errors(self) -> None:
        # Fallback to segoeuib / impact when bahnschrift missing
        font = build_thumbnail.load_font(
            48,
            font_paths=[
                Path("C:/Windows/Fonts/does_not_exist_bahn.ttf"),
                Path("C:/Windows/Fonts/impact.ttf"),
                Path("C:/Windows/Fonts/segoeuib.ttf"),
            ],
        )
        self.assertIsNotNone(font)

        with self.assertRaises(FileNotFoundError):
            build_thumbnail.load_font(48, font_paths=[Path("C:/Windows/Fonts/no_such_font_123.ttf")])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                build_thumbnail.render_thumbnail(root / "missing.png", root / "out.jpg", "A", "B")

            bad_pkg = root / "youtube-package.md"
            bad_pkg.write_text("# No Section 5\n\n## 1. Titles\n1. **Test**\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                build_thumbnail.parse_package_thumbnail_guide(bad_pkg)

    def test_archive_and_clean_accepts_jpg_and_png_and_validates_package_ref(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ep_dir = root / "studio" / "episodes" / "s1e04-venice-lagoon"
            out_dir = ep_dir / "output"
            out_dir.mkdir(parents=True)
            (out_dir / "s1e04-venice-lagoon-1080p.mp4").write_bytes(b"mp4-bytes")
            (out_dir / "s1e04-venice-lagoon.srt").write_bytes(b"1\n00:00:00,000 --> 00:00:01,000\nHi\n")
            _make_sample_frame(out_dir / "thumbnail-raw.png", (640, 360))
            _write_sample_package(ep_dir / "youtube-package.md", thumb_ref="output/thumbnail-16x9.jpg", ep_slug="s1e04-venice-lagoon")

            # Package references output/thumbnail-16x9.jpg which does not exist yet -> fail-fast!
            with self.assertRaises(RuntimeError):
                archive_and_clean.collect_deliverables(str(ep_dir))

            # Build the actual 1280x720 JPG -> collect_deliverables & archive_and_clean succeed
            build_thumbnail.render_thumbnail(
                out_dir / "thumbnail-raw.png",
                out_dir / "thumbnail-16x9.jpg",
                "1,000 YEARS",
                "ON WOOD",
                "NO CONCRETE · NO ROT",
            )
            deliverables = archive_and_clean.collect_deliverables(str(ep_dir))
            names = [Path(p).name for p in deliverables]
            self.assertIn("thumbnail-16x9.jpg", names)
            self.assertIn("thumbnail-raw.png", names)

            exports_root = root / "exports"
            dest_dir, verified = archive_and_clean.archive_and_clean(str(ep_dir), str(exports_root))
            self.assertFalse(ep_dir.exists())
            dest_names = {name for name, _ in verified}
            self.assertIn("thumbnail-16x9.jpg", dest_names)
            self.assertIn("thumbnail-raw.png", dest_names)
            self.assertTrue((Path(dest_dir) / "thumbnail-16x9.jpg").is_file())

            # upload_youtube.py package parser resolves the archived JPG cleanly
            job = upload_youtube.parse_youtube_package(str(Path(dest_dir) / "youtube-package.md"), asset="main")
            self.assertIsNotNone(job.thumbnail_path)
            self.assertEqual(job.thumbnail_path.name, "thumbnail-16x9.jpg")
            self.assertLessEqual(job.thumbnail_path.stat().st_size, build_thumbnail.MAX_THUMB_BYTES)

    def test_assemble_episode_capture_stills_builds_jpg_when_package_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ep_dir = Path(tmp) / "ep"
            (ep_dir / "frames").mkdir(parents=True)
            _write_sample_package(ep_dir / "youtube-package.md", thumb_ref="output/thumbnail-16x9.jpg")
            timing = {"chapters": [], "shorts": []}

            def _fake_run_checked(cmd, _desc, capture_output=False):
                cmd_str = " ".join(str(x) for x in cmd)
                if "capture.py" in cmd_str:
                    _make_sample_frame(ep_dir / "frames" / "thumbnail.png", (1920, 1080))
                elif "build_thumbnail.py" in cmd_str:
                    out_idx = cmd.index("--output") + 1
                    in_idx = cmd.index("--input") + 1
                    pkg_idx = cmd.index("--package") + 1
                    spec = build_thumbnail.parse_package_thumbnail_guide(Path(cmd[pkg_idx]))
                    build_thumbnail.render_thumbnail(
                        Path(cmd[in_idx]), Path(cmd[out_idx]), spec.line1, spec.line2, spec.pill
                    )
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with mock.patch.object(assemble_episode, "run_checked", side_effect=_fake_run_checked):
                assemble_episode.capture_stills(str(ep_dir), "studio/episodes/ep", timing, workers=1)

            self.assertTrue((ep_dir / "frames" / "thumbnail.png").is_file())
            self.assertTrue((ep_dir / "output" / "thumbnail-raw.png").is_file())
            self.assertTrue((ep_dir / "output" / "thumbnail-16x9.jpg").is_file())
            with Image.open(ep_dir / "output" / "thumbnail-16x9.jpg") as im:
                self.assertEqual(im.size, (1280, 720))

    def test_backfilled_exports_packages_resolve_valid_jpg_thumbnails(self) -> None:
        for ep in ("s1e01-roman-aqueduct", "s1e02-panama-canal", "s1e03-dutch-polders"):
            ep_dir = REPO_ROOT / "exports" / ep
            pkg_path = ep_dir / "youtube-package.md"
            if not pkg_path.is_file():
                continue
            job = upload_youtube.parse_youtube_package(str(pkg_path), asset="main")
            self.assertIsNotNone(job.thumbnail_path)
            self.assertEqual(job.thumbnail_path.name, "thumbnail-16x9.jpg")
            self.assertTrue(job.thumbnail_path.is_file())
            self.assertLessEqual(job.thumbnail_path.stat().st_size, build_thumbnail.MAX_THUMB_BYTES)
            self.assertTrue((ep_dir / "thumbnail-raw.png").is_file())
            with Image.open(job.thumbnail_path) as im:
                self.assertEqual(im.size, (1280, 720))
                self.assertEqual(im.mode, "RGB")


if __name__ == "__main__":
    unittest.main()
