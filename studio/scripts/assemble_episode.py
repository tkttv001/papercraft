#!/usr/bin/env python3
"""Render, mix 3-layer broadcast audio, and assemble an episode (16:9 Master + 9:16 Shorts + Stills).

Fails fast on missing files, WebCodecs/frame count mismatches, or ffmpeg errors (zero silent fallback).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CAPTURE_PY = os.path.join(REPO_ROOT, "skills", "papercraft", "scripts", "capture.py")
MEASURE_PY = os.path.join(REPO_ROOT, "skills", "papercraft", "scripts", "measure.py")


def run_checked(cmd: list[str], desc: str, capture_output: bool = False) -> subprocess.CompletedProcess:
    print(f"\n>>> {desc}\n    {' '.join(cmd)}")
    res = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=capture_output, text=True)
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "")[-1200:] if capture_output else ""
        raise RuntimeError(f"[assemble_episode] {desc} failed (exit {res.returncode}): {detail}")
    return res


def probe_media(path: str) -> dict:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("[assemble_episode.probe_media] ffprobe not found on PATH")
    res = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-show_entries", "format=duration,size",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels",
            "-of", "json", path,
        ],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"[assemble_episode.probe_media] ffprobe failed on {path}: {res.stderr}")
    info = json.loads(res.stdout)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = info.get("format", {})
    return {"video": v, "audio": a, "duration": float(fmt.get("duration", 0)), "size": int(fmt.get("size", 0))}


def measure_ebur128(ffmpeg_exe: str, path: str) -> tuple[float | None, float | None]:
    r = subprocess.run(
        [ffmpeg_exe, "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=sample", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    i_all = re.findall(r"\bI:\s+(-?[\d.]+)\s+LUFS", r.stderr)
    p_all = re.findall(r"\bPeak:\s+(-?[\d.]+)\s+dBFS", r.stderr)
    return (float(i_all[-1]) if i_all else None, float(p_all[-1]) if p_all else None)


def capture_stills(ep_dir: str, rel_ep: str, timing: dict) -> None:
    frames_dir = os.path.join(ep_dir, "frames")
    out_dir = os.path.join(ep_dir, "output")
    os.makedirs(out_dir, exist_ok=True)
    rel_frames = os.path.relpath(frames_dir, REPO_ROOT).replace("\\", "/")

    # 1. Capture representative still from each chapter
    for ch in timing["chapters"]:
        cid = ch["id"]
        t_mid = round(ch["duration_s"] * 0.55, 1)
        page_arg = f"{rel_ep}/index.html?chapter={cid}"
        run_checked(
            [
                sys.executable, CAPTURE_PY, REPO_ROOT,
                f"{cid}_still:time={t_mid},24",
                "--page", page_arg, "--out", rel_frames, "--size", "1600x900",
            ],
            f"Capture still {cid} @ t={t_mid}s",
        )
        still_path = os.path.join(frames_dir, f"{cid}_still.png")
        mood = ch.get("mood", "day")
        profile = "night" if mood == "night" else ("dusk" if mood == "rainDusk" else "storybook")
        run_checked(
            [sys.executable, MEASURE_PY, still_path, "--profile", profile],
            f"Measure look metrics ({profile}) for {cid}_still.png",
        )

    # 2. Capture 1920x1080 Thumbnail
    run_checked(
        [
            sys.executable, CAPTURE_PY, REPO_ROOT,
            "thumbnail:time=1.8,24",
            "--page", f"{rel_ep}/index.html?chapter=thumb",
            "--out", rel_frames, "--size", "1080p",
        ],
        "Capture 1920x1080 thumbnail",
    )
    shutil.copy2(os.path.join(frames_dir, "thumbnail.png"), os.path.join(out_dir, "thumbnail-16x9.png"))

    # 3. Capture 9:16 Safe-Zone preview for Shorts
    for sh in timing.get("shorts", []):
        sid = sh["id"]
        t_mid = round(sh["duration_s"] * 0.50, 1)
        run_checked(
            [
                sys.executable, CAPTURE_PY, REPO_ROOT,
                f"{sid}_safe:time={t_mid},24",
                "--page", f"{rel_ep}/index.html?chapter={sid}",
                "--out", rel_frames, "--size", "reel", "--safe", "all",
            ],
            f"Capture 9:16 safe-zone still for {sid}",
        )


def mix_voice_layer(ffmpeg_exe: str, bed_mp4: str, voice_wav: str, out_mp4: str) -> float:
    if not os.path.isfile(bed_mp4):
        raise RuntimeError(f"[assemble_episode.mix_voice_layer] Missing bed video: {bed_mp4}")
    if not os.path.isfile(voice_wav):
        raise RuntimeError(f"[assemble_episode.mix_voice_layer] Missing voice WAV: {voice_wav}")

    tmp_mp4 = out_mp4 + ".tmp.mp4"
    # Sidechain duck music+foley bed (~-8 dB base, ducking deeper while narrator speaks), normalize final mix to -16 LUFS
    fc = (
        "[0:a]volume=-8dB[bed_in];"
        "[1:a]highpass=f=75,equalizer=f=210:t=q:w=1.2:g=2,equalizer=f=3200:t=q:w=1.5:g=1.4,asplit=2[vox][vox_sc];"
        "[bed_in][vox_sc]sidechaincompress=threshold=0.02:ratio=6:attack=80:release=450[bed_duck];"
        "[bed_duck][vox]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
    )
    cmd = [
        ffmpeg_exe, "-y", "-loglevel", "error",
        "-i", bed_mp4, "-i", voice_wav,
        "-filter_complex", fc,
        "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        tmp_mp4,
    ]
    run_checked(cmd, f"Mix 3-layer broadcast audio -> {os.path.basename(out_mp4)}")
    os.replace(tmp_mp4, out_mp4)
    pr = probe_media(out_mp4)
    if not pr["audio"]:
        raise RuntimeError(f"[assemble_episode.mix_voice_layer] Mixed MP4 lacks audio stream: {out_mp4}")
    return pr["duration"]


def render_clip(
    ffmpeg_exe: str,
    rel_ep: str,
    ep_dir: str,
    clip_id: str,
    dur_s: float,
    size_flag: str,
    voice_rel: str,
    skip_existing: bool,
) -> str:
    frames_dir = os.path.join(ep_dir, "frames")
    rel_frames = os.path.relpath(frames_dir, REPO_ROOT).replace("\\", "/")
    bed_mp4 = os.path.join(frames_dir, f"{clip_id}.mp4")
    voiced_mp4 = os.path.join(frames_dir, f"{clip_id}_voiced.mp4")
    expected_frames = max(1, round(dur_s * 24))

    need_capture = True
    if skip_existing and os.path.isfile(bed_mp4):
        try:
            pr = probe_media(bed_mp4)
            got_frames = int(pr["video"].get("nb_frames") or 0) if pr["video"] else 0
            if got_frames == expected_frames and pr["audio"]:
                print(f"[skip-existing] Using verified {bed_mp4} ({got_frames} frames)")
                need_capture = False
        except Exception:
            need_capture = True

    if need_capture:
        res = run_checked(
            [
                sys.executable, CAPTURE_PY, REPO_ROOT,
                f"{clip_id}:timeline={dur_s:.3f},24",
                "--page", f"{rel_ep}/index.html?chapter={clip_id}",
                "--out", rel_frames,
                "--size", size_flag,
                "--audio", "--paper-ratio", "18", "--lufs", "-16", "--verify-frames", "3",
            ],
            f"Render {clip_id} ({dur_s:.2f}s @ {size_flag}, 24fps)",
            capture_output=True,
        )
        print(res.stdout)
        if "PNG frames instead of the WebCodecs stream" in res.stdout:
            raise RuntimeError(f"[assemble_episode] {clip_id} fell back to slow PNG capture instead of WebCodecs GPU!")

    pr = probe_media(bed_mp4)
    got_frames = int(pr["video"].get("nb_frames") or 0) if pr["video"] else 0
    if got_frames != expected_frames:
        raise RuntimeError(f"[assemble_episode] {clip_id}: expected {expected_frames} frames, got {got_frames}")
    if not pr["audio"]:
        raise RuntimeError(f"[assemble_episode] {clip_id}: bed MP4 has no music/foley audio stream")

    voice_wav = os.path.join(ep_dir, voice_rel)
    mix_voice_layer(ffmpeg_exe, bed_mp4, voice_wav, voiced_mp4)
    return voiced_mp4


def concat_master_xfade(ffmpeg_exe: str, voiced_paths: list[str], out_master: str, xfade_s: float) -> None:
    if len(voiced_paths) < 2:
        shutil.copy2(voiced_paths[0], out_master)
        return

    durations = []
    for p in voiced_paths:
        pr = probe_media(p)
        v_frames = int(pr["video"].get("nb_frames") or 0) if pr["video"] else 0
        durations.append(v_frames / 24.0 if v_frames > 0 else pr["duration"])

    cmd = [ffmpeg_exe, "-y", "-loglevel", "error"]
    for p in voiced_paths:
        cmd += ["-i", p]

    filters = []
    for i, dur in enumerate(durations):
        filters.append(f"[{i}:v]settb=AVTB,fps=24,format=yuv420p[v{i}]")
        filters.append(f"[{i}:a]atrim=0:{dur:.6f},asetpts=PTS-STARTPTS[a{i}]")

    cur_v = "[v0]"
    cur_a = "[a0]"
    cur_len = durations[0]
    for i in range(1, len(voiced_paths)):
        offset = max(0.1, cur_len - xfade_s)
        nv = f"[vx{i}]" if i < len(voiced_paths) - 1 else "[vxf]"
        na = f"[ax{i}]" if i < len(voiced_paths) - 1 else "[aout]"
        filters.append(f"{cur_v}[v{i}]xfade=transition=fade:duration={xfade_s:.3f}:offset={offset:.3f}{nv}")
        filters.append(f"{cur_a}[a{i}]acrossfade=d={xfade_s:.3f}:c1=tri:c2=tri{na}")
        cur_v, cur_a = nv, na
        cur_len = offset + durations[i]
    filters.append("[vxf]format=yuv420p[vout]")

    tmp_out = out_master + ".tmp.mp4"
    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-preset", "medium", "-crf", "18",
        "-g", "12", "-bf", "2",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        tmp_out,
    ]
    run_checked(cmd, f"Concatenate {len(voiced_paths)} chapters with {xfade_s}s xfade -> {os.path.basename(out_master)}")
    os.replace(tmp_out, out_master)


def extract_final_verify(ffmpeg_exe: str, mp4_path: str, out_dir: str, count: int = 8) -> list[str]:
    pr = probe_media(mp4_path)
    dur = pr["duration"]
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for i in range(count):
        t = dur * (0.06 + 0.88 * i / max(1, count - 1))
        p = os.path.join(out_dir, f"v_{i + 1:02d}_{t:.1f}s.png")
        run_checked([ffmpeg_exe, "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", mp4_path, "-frames:v", "1", p],
                    f"Extract verify frame {i + 1}/{count}")
        paths.append(p)
    return paths


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--episode-dir", required=True, help="Path to episode directory containing narration/timing.json")
    ap.add_argument("--chapters", nargs="*", help="Subset of chapter IDs (default: all in timing.json)")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--shorts", action="store_true", help="Also render 9:16 Shorts")
    ap.add_argument("--stills-only", action="store_true", help="Only capture stills + thumbnail + short safe zones")
    args = ap.parse_args()

    ffmpeg_exe = shutil.which("ffmpeg")
    if not ffmpeg_exe:
        raise RuntimeError("[assemble_episode] ffmpeg not found on PATH")

    ep_dir = os.path.abspath(args.episode_dir)
    rel_ep = os.path.relpath(ep_dir, REPO_ROOT).replace("\\", "/")
    timing_path = os.path.join(ep_dir, "narration", "timing.json")
    if not os.path.isfile(timing_path):
        raise RuntimeError(f"[assemble_episode] Missing {timing_path}; run build_narration.py first")

    with open(timing_path, "r", encoding="utf-8") as fh:
        timing = json.load(fh)

    if args.stills_only:
        capture_stills(ep_dir, rel_ep, timing)
        print("Stills & QA measurements complete.")
        return

    sel = set(args.chapters) if args.chapters else None
    chapters = [c for c in timing["chapters"] if not sel or c["id"] in sel]
    if not chapters:
        raise RuntimeError("[assemble_episode] No matching chapters selected")

    voiced_paths = []
    for ch in chapters:
        vp = render_clip(
            ffmpeg_exe, rel_ep, ep_dir, ch["id"], ch["duration_s"], "1080p", ch["wav"], args.skip_existing,
        )
        voiced_paths.append(vp)

    out_dir = os.path.join(ep_dir, "output")
    os.makedirs(out_dir, exist_ok=True)
    ep_slug = (timing.get("episode") or "").strip() or os.path.basename(ep_dir)
    if len(voiced_paths) == len(timing["chapters"]):
        master_mp4 = os.path.join(out_dir, f"{ep_slug}-1080p.mp4")
        concat_master_xfade(ffmpeg_exe, voiced_paths, master_mp4, float(timing.get("crossfade_s", 0.6)))
        pr = probe_media(master_mp4)
        lufs, peak = measure_ebur128(ffmpeg_exe, master_mp4)
        print(f"\n=== MASTER COMPLETE: {master_mp4} ===")
        print(f"    Video: {pr['video']['width']}x{pr['video']['height']} @ {pr['video']['r_frame_rate']}, "
              f"Duration: {pr['duration']:.2f}s, Size: {pr['size'] / 1048576:.2f} MB")
        print(f"    Audio: {pr['audio']['codec_name']} {pr['audio']['sample_rate']}Hz {pr['audio']['channels']}ch | "
              f"Loudness: {lufs} LUFS, Peak: {peak} dBFS")
        extract_final_verify(ffmpeg_exe, master_mp4, os.path.join(ep_dir, "frames", "final_verify"), 8)

    if args.shorts:
        script_shorts = {}
        script_path = os.path.join(ep_dir, "script.json")
        if os.path.isfile(script_path):
            with open(script_path, "r", encoding="utf-8") as fh:
                script_shorts = {
                    s["id"]: s for s in json.load(fh).get("shorts", []) if isinstance(s, dict) and s.get("id")
                }
        for sh in timing.get("shorts", []):
            sid = sh["id"]
            vp = render_clip(
                ffmpeg_exe, rel_ep, ep_dir, sid, sh["duration_s"], "reel", sh["wav"], args.skip_existing,
            )
            short_filename = (
                sh.get("output_filename")
                or script_shorts.get(sid, {}).get("output_filename")
                or f"{sid}-9x16.mp4"
            )
            dest = os.path.join(out_dir, short_filename)
            shutil.copy2(vp, dest)
            pr = probe_media(dest)
            print(f"=== SHORT COMPLETE: {dest} ({pr['video']['width']}x{pr['video']['height']}, {pr['duration']:.2f}s, {pr['size'] / 1048576:.2f} MB) ===")


if __name__ == "__main__":
    main()
