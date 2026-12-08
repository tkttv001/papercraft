#!/usr/bin/env python3
"""Render, mix 3-layer broadcast audio, and assemble an episode (16:9 Master + 9:16 Shorts + Stills).

Fails fast on missing files, WebCodecs/frame count mismatches, or ffmpeg errors (zero silent fallback).
"""
import argparse
import concurrent.futures
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CAPTURE_PY = os.path.join(REPO_ROOT, "skills", "papercraft", "scripts", "capture.py")
MEASURE_PY = os.path.join(REPO_ROOT, "skills", "papercraft", "scripts", "measure.py")
BUILD_THUMBNAIL_PY = os.path.join(REPO_ROOT, "studio", "scripts", "build_thumbnail.py")
VALID_MUSIC_SOURCES = ("auto", "gemini", "procedural")
VALID_ENCODERS = ("auto", "nvenc", "libx264")
VALID_GPUS = ("auto", "high", "low")
MIN_MUSIC_BED_BYTES = 10_000
_PRINT_LOCK = threading.Lock()


@functools.lru_cache(maxsize=8)
def detect_nvenc(ffmpeg_exe: str) -> bool:
    """Probe whether ``ffmpeg_exe`` supports hardware ``h264_nvenc`` encoding (cached)."""
    if not ffmpeg_exe:
        return False
    cmd = [
        ffmpeg_exe, "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=black:s=256x144:d=0.05",
        "-frames:v", "1", "-c:v", "h264_nvenc", "-f", "null", "-",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return res.returncode == 0


def resolve_video_encoder(ffmpeg_exe: str, encoder: str = "auto") -> str:
    """Resolve effective ffmpeg video encoder (``h264_nvenc`` or ``libx264``); fail-fast if ``nvenc`` unavailable."""
    if encoder not in VALID_ENCODERS:
        raise ValueError(
            f"[assemble_episode.resolve_video_encoder] Invalid encoder {encoder!r}; "
            f"expected one of {VALID_ENCODERS}"
        )
    if encoder == "libx264":
        return "libx264"
    nvenc_ok = detect_nvenc(ffmpeg_exe)
    if encoder == "nvenc":
        if not nvenc_ok:
            raise RuntimeError(
                f"[assemble_episode.resolve_video_encoder] Requested encoder 'nvenc' is unavailable: "
                f"h264_nvenc probe failed for {ffmpeg_exe!r}"
            )
        return "h264_nvenc"
    return "h264_nvenc" if nvenc_ok else "libx264"


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected integer >= 1, got {value!r}") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError(f"--workers must be >= 1, got {parsed}")
    return parsed


def run_checked(cmd: list[str], desc: str, capture_output: bool = False) -> subprocess.CompletedProcess:
    with _PRINT_LOCK:
        print(f"\n>>> {desc}\n    {' '.join(cmd)}", flush=True)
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


def _rel_to_repo(path: str) -> str:
    try:
        return os.path.relpath(path, REPO_ROOT).replace("\\", "/")
    except ValueError:
        return os.path.abspath(path).replace("\\", "/")


def capture_stills(
    ep_dir: str,
    rel_ep: str,
    timing: dict,
    workers: int = 2,
    gpu: str = "auto",
) -> None:
    if gpu not in VALID_GPUS:
        raise ValueError(
            f"[assemble_episode.capture_stills] Invalid gpu {gpu!r}; expected one of {VALID_GPUS}"
        )
    frames_dir = os.path.join(ep_dir, "frames")
    out_dir = os.path.join(ep_dir, "output")
    os.makedirs(frames_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    rel_frames = _rel_to_repo(frames_dir)
    max_workers = max(1, int(workers))

    jobs: list[dict] = []
    for ch in timing["chapters"]:
        cid = ch["id"]
        t_mid = round(ch["duration_s"] * 0.55, 1)
        jobs.append({
            "page": f"{rel_ep}/index.html?chapter={cid}",
            "shots": [f"{cid}_still:time={t_mid},24"],
            "out": rel_frames,
            "size": "1600x900",
        })
    jobs.append({
        "page": f"{rel_ep}/index.html?chapter=thumb",
        "shots": ["thumbnail:time=1.8,24"],
        "out": rel_frames,
        "size": "1080p",
    })
    for sh in timing.get("shorts", []):
        sid = sh["id"]
        t_mid = round(sh["duration_s"] * 0.50, 1)
        jobs.append({
            "page": f"{rel_ep}/index.html?chapter={sid}",
            "shots": [f"{sid}_safe:time={t_mid},24"],
            "out": rel_frames,
            "size": "reel",
            "safe": "all",
        })

    n_batches = min(max_workers, len(jobs))
    batches = [jobs[i::n_batches] for i in range(n_batches)]
    with tempfile.TemporaryDirectory(prefix="pc_stills_batch_") as tmpdir:
        def _run_batch(batch_idx: int, batch_jobs: list[dict]) -> None:
            batch_json = os.path.join(tmpdir, f"stills_batch_{batch_idx}.json")
            with open(batch_json, "w", encoding="utf-8") as fh:
                json.dump(batch_jobs, fh, indent=2)
            cmd = [
                sys.executable, CAPTURE_PY, REPO_ROOT,
                "--batch-json", batch_json,
            ]
            if gpu != "auto":
                cmd.extend(["--gpu", gpu])
            run_checked(
                cmd,
                f"Capture stills batch {batch_idx + 1}/{n_batches} ({len(batch_jobs)} job(s))",
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=n_batches) as pool:
            batch_futures = [pool.submit(_run_batch, idx, batch) for idx, batch in enumerate(batches)]
            try:
                for fut in concurrent.futures.as_completed(batch_futures):
                    fut.result()
            except BaseException:
                for pending in batch_futures:
                    pending.cancel()
                raise

    def _measure_chapter_still(ch: dict) -> None:
        cid = ch["id"]
        still_path = os.path.join(frames_dir, f"{cid}_still.png")
        mood = ch.get("mood", "day")
        profile = "night" if mood == "night" else ("dusk" if mood == "rainDusk" else "storybook")
        run_checked(
            [sys.executable, MEASURE_PY, still_path, "--profile", profile],
            f"Measure look metrics ({profile}) for {cid}_still.png",
        )

    def _postprocess_thumbnail() -> None:
        raw_frame = os.path.join(frames_dir, "thumbnail.png")
        shutil.copy2(raw_frame, os.path.join(out_dir, "thumbnail-raw.png"))
        pkg_path = os.path.join(ep_dir, "youtube-package.md")
        if os.path.isfile(pkg_path):
            out_jpg = os.path.join(out_dir, "thumbnail-16x9.jpg")
            run_checked(
                [
                    sys.executable, BUILD_THUMBNAIL_PY,
                    "--ep", ep_dir,
                    "--input", raw_frame,
                    "--output", out_jpg,
                    "--package", pkg_path,
                ],
                "Build High-CTR 1280x720 JPEG thumbnail -> output/thumbnail-16x9.jpg",
            )
        else:
            with _PRINT_LOCK:
                print(
                    f"[assemble_episode] {pkg_path} not found yet; kept raw thumbnail PNG "
                    f"(run build_thumbnail.py once youtube-package.md exists).",
                    flush=True,
                )

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        post_futures = [
            *(pool.submit(_measure_chapter_still, ch) for ch in timing["chapters"]),
            pool.submit(_postprocess_thumbnail),
        ]
        try:
            for fut in concurrent.futures.as_completed(post_futures):
                fut.result()
        except BaseException:
            for pending in post_futures:
                pending.cancel()
            raise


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


def resolve_clip_music_wav(ep_dir: str, clip_id: str, music_source: str = "auto") -> str | None:
    """Resolve the Gemini music bed WAV for ``clip_id`` according to ``music_source``.

    - ``"procedural"``: return ``None`` (keeps capture.py procedural score.js path).
    - ``"gemini"``: require ``<ep_dir>/music/<clip_id>_bed.wav`` (or manifest ``beds[clip_id]``)
      to exist and be >= 10,000 bytes; otherwise raise RuntimeError (no silent fallback).
    - ``"auto"``: if ``<ep_dir>/music/music_manifest.json`` exists, require and return the clip's
      bed WAV (fail-fast if missing/too small); otherwise return ``None``.
    """
    if music_source not in VALID_MUSIC_SOURCES:
        raise ValueError(
            f"[assemble_episode.resolve_clip_music_wav] Invalid music_source {music_source!r}; "
            f"expected one of {VALID_MUSIC_SOURCES}"
        )
    if music_source == "procedural":
        return None

    ep_abs = os.path.abspath(ep_dir)
    music_dir = os.path.join(ep_abs, "music")
    manifest_path = os.path.join(music_dir, "music_manifest.json")
    has_manifest = os.path.isfile(manifest_path)

    if music_source == "auto" and not has_manifest:
        return None

    candidate: str | None = None
    if has_manifest:
        try:
            with open(manifest_path, "r", encoding="utf-8") as fh:
                manifest = json.load(fh)
        except Exception as exc:
            raise RuntimeError(
                f"[assemble_episode.resolve_clip_music_wav] Failed to parse {manifest_path}: {exc}. "
                f"Run: python studio/scripts/build_music.py --episode-dir \"{ep_abs}\""
            ) from exc

        beds = manifest.get("beds") if isinstance(manifest, dict) else None
        if isinstance(beds, dict) and clip_id in beds:
            entry = beds[clip_id]
            raw_path: str | None = None
            if isinstance(entry, str):
                raw_path = entry.strip()
            elif isinstance(entry, dict):
                for key in ("bed_wav", "wav", "path", "file"):
                    val = entry.get(key)
                    if isinstance(val, str) and val.strip():
                        raw_path = val.strip()
                        break
            if raw_path:
                if os.path.isabs(raw_path):
                    candidate = raw_path
                else:
                    ep_rel_path = os.path.join(ep_abs, raw_path)
                    music_rel_path = os.path.join(music_dir, raw_path)
                    if os.path.isfile(ep_rel_path):
                        candidate = ep_rel_path
                    elif os.path.isfile(music_rel_path):
                        candidate = music_rel_path
                    else:
                        candidate = ep_rel_path

    if candidate is None:
        candidate = os.path.join(music_dir, f"{clip_id}_bed.wav")

    if not os.path.isfile(candidate):
        raise RuntimeError(
            f"[assemble_episode.resolve_clip_music_wav] Missing Gemini music bed for '{clip_id}' "
            f"(music_source={music_source!r}): expected {candidate}. "
            f"Run: python studio/scripts/build_music.py --episode-dir \"{ep_abs}\""
        )

    size_bytes = os.path.getsize(candidate)
    if size_bytes < MIN_MUSIC_BED_BYTES:
        raise RuntimeError(
            f"[assemble_episode.resolve_clip_music_wav] Gemini music bed for '{clip_id}' is too small "
            f"({size_bytes} bytes < {MIN_MUSIC_BED_BYTES} bytes): {candidate}. "
            f"Run: python studio/scripts/build_music.py --episode-dir \"{ep_abs}\""
        )

    return os.path.abspath(candidate)


def render_clip(
    ffmpeg_exe: str,
    rel_ep: str,
    ep_dir: str,
    clip_id: str,
    dur_s: float,
    size_flag: str,
    voice_rel: str,
    skip_existing: bool,
    music_source: str = "auto",
    encoder: str = "auto",
    gpu: str = "auto",
) -> str:
    if encoder not in VALID_ENCODERS:
        raise ValueError(
            f"[assemble_episode.render_clip] Invalid encoder {encoder!r}; expected one of {VALID_ENCODERS}"
        )
    if gpu not in VALID_GPUS:
        raise ValueError(
            f"[assemble_episode.render_clip] Invalid gpu {gpu!r}; expected one of {VALID_GPUS}"
        )
    music_wav = resolve_clip_music_wav(ep_dir, clip_id, music_source)
    frames_dir = os.path.join(ep_dir, "frames")
    rel_frames = _rel_to_repo(frames_dir)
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
        capture_cmd = [
            sys.executable, CAPTURE_PY, REPO_ROOT,
            f"{clip_id}:timeline={dur_s:.3f},24",
            "--page", f"{rel_ep}/index.html?chapter={clip_id}",
            "--out", rel_frames,
            "--size", size_flag,
            "--audio", "--paper-ratio", "18", "--lufs", "-16", "--verify-frames", "3",
        ]
        if encoder != "auto":
            capture_cmd.extend(["--encoder", encoder])
        if gpu != "auto":
            capture_cmd.extend(["--gpu", gpu])
        if music_wav:
            try:
                music_rel = os.path.relpath(music_wav, ep_dir).replace("\\", "/")
            except ValueError:
                music_rel = music_wav
            with _PRINT_LOCK:
                print(f"[music:{music_source}] {clip_id} using Gemini bed: {music_rel}", flush=True)
            capture_cmd.extend(["--music-wav", music_wav])
        res = run_checked(
            capture_cmd,
            f"Render {clip_id} ({dur_s:.2f}s @ {size_flag}, 24fps)",
            capture_output=True,
        )
        with _PRINT_LOCK:
            print(res.stdout, flush=True)
        if "PNG frames instead of the WebCodecs stream" in res.stdout:
            raise RuntimeError(
                f"[assemble_episode] {clip_id} fell back to slow PNG capture instead of WebCodecs GPU! "
                f"If GPU/VRAM is contended under parallel rendering, retry with: --workers 1 --skip-existing"
            )

    pr = probe_media(bed_mp4)
    got_frames = int(pr["video"].get("nb_frames") or 0) if pr["video"] else 0
    if got_frames != expected_frames:
        raise RuntimeError(f"[assemble_episode] {clip_id}: expected {expected_frames} frames, got {got_frames}")
    if not pr["audio"]:
        raise RuntimeError(f"[assemble_episode] {clip_id}: bed MP4 has no music/foley audio stream")

    voice_wav = os.path.join(ep_dir, voice_rel)
    mix_voice_layer(ffmpeg_exe, bed_mp4, voice_wav, voiced_mp4)
    return voiced_mp4


def concat_master_xfade(
    ffmpeg_exe: str,
    voiced_paths: list[str],
    out_master: str,
    xfade_s: float,
    encoder: str = "auto",
) -> None:
    if encoder not in VALID_ENCODERS:
        raise ValueError(
            f"[assemble_episode.concat_master_xfade] Invalid encoder {encoder!r}; "
            f"expected one of {VALID_ENCODERS}"
        )
    if len(voiced_paths) < 2:
        shutil.copy2(voiced_paths[0], out_master)
        return

    selected_encoder = resolve_video_encoder(ffmpeg_exe, encoder)
    with _PRINT_LOCK:
        print(f"[assemble_episode] Master xfade video encoder: {selected_encoder} (requested={encoder})", flush=True)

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

    if selected_encoder == "h264_nvenc":
        video_flags = [
            "-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-preset", "p4", "-rc", "vbr", "-cq", "19", "-b:v", "0", "-spatial-aq", "1",
            "-g", "12", "-bf", "2",
        ]
    else:
        video_flags = [
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-preset", "medium", "-crf", "18",
            "-g", "12", "-bf", "2",
        ]

    tmp_out = out_master + ".tmp.mp4"
    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", "[aout]",
        *video_flags,
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        tmp_out,
    ]
    run_checked(
        cmd,
        f"Concatenate {len(voiced_paths)} chapters with {xfade_s}s xfade ({selected_encoder}) -> {os.path.basename(out_master)}",
    )
    os.replace(tmp_out, out_master)


def extract_final_verify(ffmpeg_exe: str, mp4_path: str, out_dir: str, count: int = 8) -> list[str]:
    pr = probe_media(mp4_path)
    dur = pr["duration"]
    os.makedirs(out_dir, exist_ok=True)
    if count <= 0:
        return []
    slots: list[str | None] = [None] * count

    def _extract_one(i: int) -> tuple[int, str]:
        t = dur * (0.06 + 0.88 * i / max(1, count - 1))
        p = os.path.join(out_dir, f"v_{i + 1:02d}_{t:.1f}s.png")
        run_checked(
            [ffmpeg_exe, "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", mp4_path, "-frames:v", "1", p],
            f"Extract verify frame {i + 1}/{count}",
        )
        return i, p

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, max(1, count))) as pool:
        futures = [pool.submit(_extract_one, i) for i in range(count)]
        try:
            for fut in concurrent.futures.as_completed(futures):
                idx, path = fut.result()
                slots[idx] = path
        except BaseException:
            for pending in futures:
                pending.cancel()
            raise
    return [p for p in slots if p is not None]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--episode-dir", required=True, help="Path to episode directory containing narration/timing.json")
    ap.add_argument("--chapters", nargs="*", help="Subset of chapter IDs (default: all in timing.json)")
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--shorts", action="store_true", help="Also render 9:16 Shorts")
    ap.add_argument("--stills-only", action="store_true", help="Only capture stills + thumbnail + short safe zones")
    ap.add_argument("--workers", type=_positive_int, default=2, help="Parallel capture/render workers (default: 2, >= 1)")
    ap.add_argument(
        "--music-source",
        choices=VALID_MUSIC_SOURCES,
        default="auto",
        help="Background music source: auto (use music/music_manifest.json if present), gemini (require Gemini beds), or procedural (score.js)",
    )
    ap.add_argument(
        "--encoder",
        choices=VALID_ENCODERS,
        default="auto",
        help="Video encoder for capture & master xfade: auto (prefer h264_nvenc), nvenc (require h264_nvenc), or libx264",
    )
    ap.add_argument(
        "--gpu",
        choices=VALID_GPUS,
        default="auto",
        help="GPU preference passed to capture.py: auto (prefer dGPU), high (dGPU), or low (iGPU)",
    )
    args = ap.parse_args()

    ffmpeg_exe = shutil.which("ffmpeg")
    if not ffmpeg_exe:
        raise RuntimeError("[assemble_episode] ffmpeg not found on PATH")

    ep_dir = os.path.abspath(args.episode_dir)
    rel_ep = _rel_to_repo(ep_dir)
    timing_path = os.path.join(ep_dir, "narration", "timing.json")
    if not os.path.isfile(timing_path):
        raise RuntimeError(f"[assemble_episode] Missing {timing_path}; run build_narration.py first")

    with open(timing_path, "r", encoding="utf-8") as fh:
        timing = json.load(fh)

    if args.stills_only:
        if args.gpu == "auto":
            capture_stills(ep_dir, rel_ep, timing, workers=args.workers)
        else:
            capture_stills(ep_dir, rel_ep, timing, workers=args.workers, gpu=args.gpu)
        print("Stills & QA measurements complete.")
        return

    sel = set(args.chapters) if args.chapters else None
    chapters = [c for c in timing["chapters"] if not sel or c["id"] in sel]
    if not chapters:
        raise RuntimeError("[assemble_episode] No matching chapters selected")

    extra_render_args = () if (args.encoder == "auto" and args.gpu == "auto") else (args.encoder, args.gpu)
    voiced_slots: list[str | None] = [None] * len(chapters)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        future_to_idx = {
            pool.submit(
                render_clip,
                ffmpeg_exe, rel_ep, ep_dir, ch["id"], ch["duration_s"], "1080p", ch["wav"], args.skip_existing, args.music_source,
                *extra_render_args,
            ): idx
            for idx, ch in enumerate(chapters)
        }
        for fut in concurrent.futures.as_completed(future_to_idx):
            voiced_slots[future_to_idx[fut]] = fut.result()
    voiced_paths = [p for p in voiced_slots if p is not None]

    out_dir = os.path.join(ep_dir, "output")
    os.makedirs(out_dir, exist_ok=True)
    ep_slug = (timing.get("episode") or "").strip() or os.path.basename(ep_dir)
    if len(voiced_paths) == len(timing["chapters"]):
        master_mp4 = os.path.join(out_dir, f"{ep_slug}-1080p.mp4")
        xfade_s = float(timing.get("crossfade_s", 0.6))
        if args.encoder == "auto":
            concat_master_xfade(ffmpeg_exe, voiced_paths, master_mp4, xfade_s)
        else:
            concat_master_xfade(ffmpeg_exe, voiced_paths, master_mp4, xfade_s, encoder=args.encoder)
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
        shorts_list = timing.get("shorts", [])

        def _render_and_export_short(sh: dict) -> str:
            sid = sh["id"]
            vp = render_clip(
                ffmpeg_exe, rel_ep, ep_dir, sid, sh["duration_s"], "reel", sh["wav"], args.skip_existing, args.music_source,
                *extra_render_args,
            )
            short_filename = (
                sh.get("output_filename")
                or script_shorts.get(sid, {}).get("output_filename")
                or f"{sid}-9x16.mp4"
            )
            dest = os.path.join(out_dir, short_filename)
            shutil.copy2(vp, dest)
            pr = probe_media(dest)
            return (
                f"=== SHORT COMPLETE: {dest} ({pr['video']['width']}x{pr['video']['height']}, "
                f"{pr['duration']:.2f}s, {pr['size'] / 1048576:.2f} MB) ==="
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            short_futures = [pool.submit(_render_and_export_short, sh) for sh in shorts_list]
            for fut in short_futures:
                msg = fut.result()
                with _PRINT_LOCK:
                    print(msg, flush=True)


if __name__ == "__main__":
    main()
