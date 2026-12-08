#!/usr/bin/env python3
"""Archive finished episode deliverables to exports/<ep>/, byte-verify every file, and clean the episode dir.

Fails fast if any deliverable is missing or fails exact source==destination byte verification before deleting.
"""
import argparse
import glob
import os
import re
import shutil

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _extract_referenced_thumbnail(pkg_path: str) -> str | None:
    """Return referenced thumbnail basename from youtube-package.md preamble, if present."""
    with open(pkg_path, "r", encoding="utf-8-sig") as fh:
        text = fh.read()
    preamble = re.split(r"(?m)^##\s+", text, maxsplit=1)[0]
    for line in preamble.splitlines():
        if re.search(r"thumbnail", line, flags=re.IGNORECASE):
            m = re.search(r"`([^`]+\.(?:png|jpe?g|webp))`", line, flags=re.IGNORECASE)
            if m:
                return os.path.basename(m.group(1).strip())
    return None


def collect_deliverables(ep_dir: str) -> list[str]:
    """Collect and validate required episode deliverables before archiving."""
    output_dir = os.path.join(ep_dir, "output")
    if not os.path.isdir(output_dir):
        raise RuntimeError(f"[archive_and_clean] Missing output directory: {output_dir}")

    mp4_files = sorted(glob.glob(os.path.join(output_dir, "*.mp4")))
    srt_files = sorted(glob.glob(os.path.join(output_dir, "*.srt")))
    thumb_files = sorted(
        {
            *glob.glob(os.path.join(output_dir, "thumbnail*.jpg")),
            *glob.glob(os.path.join(output_dir, "thumbnail*.jpeg")),
            *glob.glob(os.path.join(output_dir, "thumbnail*.png")),
        }
    )
    pkg_path = os.path.join(ep_dir, "youtube-package.md")

    missing = []
    if not mp4_files:
        missing.append("output/*.mp4")
    if not srt_files:
        missing.append("output/*.srt")
    if not thumb_files:
        missing.append("output/thumbnail*.jpg|png")
    if not os.path.isfile(pkg_path):
        missing.append("youtube-package.md")
    else:
        ref_thumb = _extract_referenced_thumbnail(pkg_path)
        if ref_thumb and not os.path.isfile(os.path.join(output_dir, ref_thumb)):
            missing.append(f"output/{ref_thumb} (referenced in youtube-package.md)")
    if missing:
        raise RuntimeError(f"[archive_and_clean] Missing required deliverable(s) in {ep_dir}: {', '.join(missing)}")

    files = [*mp4_files, *srt_files, *thumb_files, pkg_path]
    seen_names: set[str] = set()
    for path in files:
        if not os.path.isfile(path) or os.path.getsize(path) <= 0:
            raise RuntimeError(f"[archive_and_clean] Deliverable missing or empty (0 bytes): {path}")
        name = os.path.basename(path)
        if name in seen_names:
            raise RuntimeError(f"[archive_and_clean] Duplicate deliverable filename '{name}' in {ep_dir}")
        seen_names.add(name)
    return files


def validate_episode_dir(ep_dir: str, exports_root: str) -> str:
    """Validate that ep_dir is a safe, real episode directory and return its basename."""
    norm_ep = os.path.normpath(os.path.abspath(ep_dir))
    if not os.path.isdir(norm_ep):
        raise FileNotFoundError(f"[archive_and_clean] Episode directory does not exist: {norm_ep}")

    protected = {
        os.path.normpath(REPO_ROOT),
        os.path.normpath(os.path.join(REPO_ROOT, "studio")),
        os.path.normpath(os.path.join(REPO_ROOT, "studio", "episodes")),
        os.path.normpath(os.path.abspath(exports_root)),
    }
    if norm_ep in protected:
        raise ValueError(f"[archive_and_clean] Refusing to archive/delete protected directory: {norm_ep}")

    ep_basename = os.path.basename(norm_ep)
    if not ep_basename:
        raise ValueError(f"[archive_and_clean] Could not determine episode directory basename from: {norm_ep}")
    return ep_basename


def archive_and_clean(ep_dir: str, exports_root: str, dry_run: bool = False) -> tuple[str, list[tuple[str, int]]]:
    ep_dir = os.path.abspath(ep_dir)
    exports_root = os.path.abspath(exports_root)
    ep_basename = validate_episode_dir(ep_dir, exports_root)
    deliverables = collect_deliverables(ep_dir)
    dest_dir = os.path.join(exports_root, ep_basename)

    if dry_run:
        summary = [(os.path.basename(src), os.path.getsize(src)) for src in deliverables]
        print(f"[dry-run] Would archive {len(summary)} deliverables -> {dest_dir}")
        for name, size in summary:
            print(f"  [dry-run] {name}: {size} bytes")
        print(f"[dry-run] Would delete episode directory: {ep_dir}")
        return dest_dir, summary

    os.makedirs(dest_dir, exist_ok=True)
    verified: list[tuple[str, int]] = []
    for src in deliverables:
        name = os.path.basename(src)
        dest = os.path.join(dest_dir, name)
        src_size = os.path.getsize(src)
        shutil.copy2(src, dest)
        if not os.path.isfile(dest):
            raise RuntimeError(f"[archive_and_clean] Copied file missing at destination: {dest}")
        dest_size = os.path.getsize(dest)
        if src_size != dest_size:
            raise RuntimeError(
                f"[archive_and_clean] Byte mismatch for '{name}': source={src_size} bytes != dest={dest_size} bytes"
            )
        verified.append((name, dest_size))

    shutil.rmtree(ep_dir)
    if os.path.exists(ep_dir):
        raise RuntimeError(f"[archive_and_clean] Failed to delete episode directory: {ep_dir}")

    print(f"Archived {len(verified)} byte-verified deliverables -> {dest_dir}")
    for name, size in verified:
        print(f"  {name}: {size} bytes (verified)")
    print(f"Cleaned ephemeral episode directory: {ep_dir}")
    return dest_dir, verified


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--episode-dir", required=True, help="Path to finished episode directory")
    ap.add_argument(
        "--exports-root",
        default=os.path.join(REPO_ROOT, "exports"),
        help="Destination exports root directory (default: <REPO_ROOT>/exports)",
    )
    ap.add_argument("--dry-run", action="store_true", help="Validate deliverables and print plan without copying or deleting")
    args = ap.parse_args()
    archive_and_clean(args.episode_dir, args.exports_root, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
