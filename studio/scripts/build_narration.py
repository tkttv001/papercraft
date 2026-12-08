#!/usr/bin/env python3
"""Generate narration WAV stems, sample-accurate timing.json, and SRT subtitles from script.json.

Uses edge_tts with strict Retry-First error handling (never silent fallback) and ffmpeg PCM conversion.
"""
import argparse
import asyncio
import concurrent.futures
import json
import os
import shutil
import subprocess
import tempfile
import wave

import edge_tts
import numpy as np

SAMPLE_RATE = 48000
CHANNELS = 2


def fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h = ms_total // 3600000
    m = (ms_total % 3600000) // 60000
    s = (ms_total % 60000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def resolve_episode_slug(spec: dict, ep_dir: str) -> str:
    slug = (spec.get("episode") or "").strip()
    return slug if slug else os.path.basename(os.path.abspath(ep_dir))


def resolve_tts_config(spec: dict) -> tuple[str, str, str]:
    tts = spec.get("tts") if isinstance(spec.get("tts"), dict) else {}
    voice = spec.get("voice") or tts.get("voice")
    if not voice or not isinstance(voice, str):
        raise ValueError("[build_narration] script.json missing required 'voice' (or 'tts.voice')")
    rate = spec.get("rate") or tts.get("rate", "-4%")
    pitch = spec.get("pitch") or tts.get("pitch", "-2Hz")
    return voice, str(rate), str(pitch)


async def synth_line_with_retry(
    sem: asyncio.Semaphore,
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    mp3_path: str,
    beat_id: str,
    max_retries: int = 3,
) -> None:
    last_err = None
    async with sem:
        for attempt in range(1, max_retries + 1):
            try:
                comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
                await comm.save(mp3_path)
                if not os.path.isfile(mp3_path) or os.path.getsize(mp3_path) < 1024:
                    size = os.path.getsize(mp3_path) if os.path.exists(mp3_path) else 0
                    raise RuntimeError(f"Generated audio file is missing or too small ({size} bytes)")
                return
            except Exception as exc:
                last_err = exc
                if attempt < max_retries:
                    await asyncio.sleep(1.5 * attempt)
        raise RuntimeError(
            f"[build_narration.synth_line_with_retry] Failed for beat '{beat_id}' after {max_retries} attempts "
            f"(voice={voice}, rate={rate}, pitch={pitch}): {last_err}"
        )


def decode_mp3_to_pcm_array(ffmpeg_exe: str, mp3_path: str, wav_tmp: str, beat_id: str) -> np.ndarray:
    cmd = [
        ffmpeg_exe, "-y", "-loglevel", "error",
        "-i", mp3_path,
        "-af", "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_duration=0.02:start_threshold=-50dB,areverse",
        "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), "-c:a", "pcm_s16le",
        wav_tmp,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.isfile(wav_tmp):
        raise RuntimeError(f"[build_narration.decode_mp3_to_pcm_array] ffmpeg failed for beat '{beat_id}': {res.stderr}")
    with wave.open(wav_tmp, "rb") as wf:
        if wf.getframerate() != SAMPLE_RATE or wf.getnchannels() != CHANNELS or wf.getsampwidth() != 2:
            raise RuntimeError(f"[build_narration.decode_mp3_to_pcm_array] Unexpected WAV format for beat '{beat_id}'")
        raw = wf.readframes(wf.getnframes())
    arr = np.frombuffer(raw, dtype=np.int16).reshape(-1, CHANNELS)
    if len(arr) < int(0.25 * SAMPLE_RATE):
        raise RuntimeError(f"[build_narration.decode_mp3_to_pcm_array] Beat '{beat_id}' audio too short ({len(arr)} samples)")
    rms = float(np.sqrt(np.mean((arr.astype(np.float64) / 32768.0) ** 2)))
    if rms < 1e-4:
        raise RuntimeError(f"[build_narration.decode_mp3_to_pcm_array] Beat '{beat_id}' has near-silent RMS={rms:.6f}")
    return arr


def write_pcm_wav(path: str, arr: np.ndarray) -> float:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(arr.astype(np.int16).tobytes())
    return len(arr) / SAMPLE_RATE


async def build_all(script_path: str, out_narration_dir: str, out_srt_path: str | None = None) -> dict:
    ffmpeg_exe = shutil.which("ffmpeg")
    if not ffmpeg_exe:
        raise RuntimeError("[build_narration.build_all] ffmpeg not found on PATH")
    if not os.path.isfile(script_path):
        raise FileNotFoundError(f"[build_narration.build_all] Missing script.json: {script_path}")

    with open(script_path, "r", encoding="utf-8") as fh:
        spec = json.load(fh)

    ep_dir = os.path.dirname(os.path.abspath(script_path))
    ep_slug = resolve_episode_slug(spec, ep_dir)
    if out_srt_path is None:
        out_srt_path = os.path.join(ep_dir, "output", f"{ep_slug}.srt")

    voice, rate, pitch = resolve_tts_config(spec)
    crossfade_s = float(spec.get("crossfade_s", 0.6))

    items = []
    for ch in spec["chapters"]:
        for b in ch["beats"]:
            items.append((ch["id"], b))
    for sh in spec.get("shorts", []):
        for b in sh["beats"]:
            items.append((sh["id"], b))

    with tempfile.TemporaryDirectory(prefix="pc_tts_") as tmpdir:
        sem = asyncio.Semaphore(4)
        tasks = []
        mp3_map = {}
        for owner_id, beat in items:
            bid = beat["id"]
            mp3_p = os.path.join(tmpdir, f"{owner_id}_{bid}.mp3")
            mp3_map[(owner_id, bid)] = mp3_p
            tasks.append(synth_line_with_retry(sem, beat["text"], voice, rate, pitch, mp3_p, bid))
        await asyncio.gather(*tasks)

        pcm_map = {}

        def _decode_one(owner_id: str, bid: str) -> tuple[tuple[str, str], np.ndarray]:
            wav_tmp = os.path.join(tmpdir, f"{owner_id}_{bid}.wav")
            arr = decode_mp3_to_pcm_array(ffmpeg_exe, mp3_map[(owner_id, bid)], wav_tmp, bid)
            return (owner_id, bid), arr

        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(items)))) as pool:
            futures = [pool.submit(_decode_one, owner_id, beat["id"]) for owner_id, beat in items]
            try:
                for fut in concurrent.futures.as_completed(futures):
                    fut.result()
            except BaseException:
                for pending in futures:
                    pending.cancel()
                raise
            for fut in futures:
                key, arr = fut.result()
                pcm_map[key] = arr

    def assemble_track(track_spec: dict) -> dict:
        tid = track_spec["id"]
        intro_n = int(round(float(track_spec.get("intro_pause_s", 1.0)) * SAMPLE_RATE))
        chunks = [np.zeros((intro_n, CHANNELS), dtype=np.int16)]
        cur_samples = intro_n
        beats_out = []
        for beat in track_spec["beats"]:
            bid = beat["id"]
            speech = pcm_map[(tid, bid)]
            start_s = cur_samples / SAMPLE_RATE
            chunks.append(speech)
            cur_samples += len(speech)
            speech_end_s = cur_samples / SAMPLE_RATE

            pause_n = int(round(float(beat.get("pause_after_s", 0.8)) * SAMPLE_RATE))
            if pause_n > 0:
                chunks.append(np.zeros((pause_n, CHANNELS), dtype=np.int16))
                cur_samples += pause_n

            beats_out.append({
                "id": bid,
                "text": beat["text"],
                "visual_cue": beat.get("visual_cue", ""),
                "start_s": round(start_s, 3),
                "speech_end_s": round(speech_end_s, 3),
                "end_s": round(cur_samples / SAMPLE_RATE, 3),
            })
        full_arr = np.vstack(chunks)
        wav_path = os.path.join(out_narration_dir, f"{tid}.wav")
        dur_s = write_pcm_wav(wav_path, full_arr)
        track_out = {
            "id": tid,
            "title": track_spec.get("title", tid),
            "mood": track_spec.get("mood", "day"),
            "source_chapter": track_spec.get("source_chapter"),
            "wav": f"narration/{tid}.wav",
            "duration_s": round(dur_s, 3),
            "beats": beats_out,
        }
        if track_spec.get("output_filename"):
            track_out["output_filename"] = track_spec["output_filename"]
        return track_out

    timing = {
        "series": spec.get("series", "Paper Chronicles"),
        "episode": ep_slug,
        "title": spec.get("title", ep_slug),
        "voice": voice,
        "crossfade_s": crossfade_s,
        "chapters": [],
        "shorts": [],
    }

    master_cursor_s = 0.0
    srt_entries = []
    srt_idx = 1

    for idx, ch in enumerate(spec["chapters"]):
        ch_info = assemble_track(ch)
        ch_start_master = max(0.0, master_cursor_s - (crossfade_s if idx > 0 else 0.0))
        ch_info["master_start_s"] = round(ch_start_master, 3)
        ch_info["master_end_s"] = round(ch_start_master + ch_info["duration_s"], 3)
        timing["chapters"].append(ch_info)
        master_cursor_s = ch_info["master_end_s"]

        for b in ch_info["beats"]:
            abs_start = ch_start_master + b["start_s"]
            abs_end = ch_start_master + b["speech_end_s"]
            srt_entries.append(
                f"{srt_idx}\n{fmt_srt_time(abs_start)} --> {fmt_srt_time(abs_end)}\n{b['text']}\n"
            )
            srt_idx += 1

    timing["total_master_duration_s"] = round(master_cursor_s, 3)

    for sh in spec.get("shorts", []):
        sh_info = assemble_track(sh)
        timing["shorts"].append(sh_info)

    timing_path = os.path.join(out_narration_dir, "timing.json")
    os.makedirs(out_narration_dir, exist_ok=True)
    with open(timing_path, "w", encoding="utf-8") as fh:
        json.dump(timing, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    os.makedirs(os.path.dirname(out_srt_path), exist_ok=True)
    with open(out_srt_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(srt_entries))

    return timing


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--episode-dir",
        required=True,
        help="Path to the episode directory containing script.json",
    )
    args = ap.parse_args()
    ep_dir = os.path.abspath(args.episode_dir)
    script_path = os.path.join(ep_dir, "script.json")
    if not os.path.isfile(script_path):
        raise FileNotFoundError(f"[build_narration.main] Missing script.json in {ep_dir}")

    with open(script_path, "r", encoding="utf-8") as fh:
        spec = json.load(fh)
    ep_slug = resolve_episode_slug(spec, ep_dir)
    narration_dir = os.path.join(ep_dir, "narration")
    srt_path = os.path.join(ep_dir, "output", f"{ep_slug}.srt")

    timing = asyncio.run(build_all(script_path, narration_dir, srt_path))
    print(f"Generated {len(timing['chapters'])} chapters + {len(timing['shorts'])} shorts; master duration = {timing['total_master_duration_s']:.2f} s")
    print(f"  SRT: {srt_path}")
    for ch in timing["chapters"]:
        print(f"  {ch['id']}: {ch['duration_s']:6.2f}s (master {ch['master_start_s']:6.2f}s -> {ch['master_end_s']:6.2f}s) | {ch['title']}")
    for sh in timing["shorts"]:
        print(f"  {sh['id']}: {sh['duration_s']:6.2f}s | {sh['title']}")


if __name__ == "__main__":
    main()
