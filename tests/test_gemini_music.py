"""Offline unit and FFmpeg-integration tests for Gemini Lyria 3.5 music pipeline.

Covers:
  - tools/gemini_music.py: genres/normalization, prompt sanitization & 3-tier retry escalation,
    magic-byte audio sniffing, URL/response filtering.
  - studio/scripts/build_music.py: plan_episode_music (per-chapter & act-4), Sonic Soul,
    config validation, and real FFmpeg prepare_clip_music_bed (crossfade-loop & trim+fadeout).
  - studio/scripts/assemble_episode.py: resolve_clip_music_wav, --music-source CLI,
    render_clip --music-wav threading.
  - studio/templates/episode-template/script-template.json compatibility.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import wave

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from studio.scripts import assemble_episode  # noqa: E402
from studio.scripts import build_music  # noqa: E402
from studio.scripts import build_narration  # noqa: E402
from tools import gemini_music  # noqa: E402


EXPECTED_GENRES_17 = (
    "Nhạc điện ảnh",
    "Lo-fi",
    "Ambient",
    "Nhạc dân gian",
    "Cổ điển",
    "Acoustic",
    "Điện tử",
    "Rock",
    "Pop",
    "Hip Hop và Rap",
    "Jazz và Blues",
    "Đồng quê",
    "Nhạc K-pop",
    "Latinh",
    "Afrobeat",
    "Reggae",
    "Tuỳ chỉnh",
)


def _write_sine_wav(
    path: Path,
    duration_s: float,
    *,
    sample_rate: int = 44100,
    channels: int = 2,
    freq_hz: float = 440.0,
    amplitude: float = 0.25,
) -> Path:
    """Create a real PCM s16le WAV sine wave without external Python dependencies."""
    n_frames = max(1, int(round(duration_s * sample_rate)))
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = int(max(0, min(32767, round(amplitude * 32767.0))))
    frames = bytearray()
    for i in range(n_frames):
        val = int(round(peak * math.sin(2.0 * math.pi * freq_hz * (i / sample_rate))))
        sample_bytes = struct.pack("<h", val)
        frames.extend(sample_bytes * channels)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return path


def _ffprobe_audio_stream(wav_path: Path) -> tuple[dict, float]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise unittest.SkipTest("ffprobe is not installed on PATH")
    res = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-show_entries",
            "stream=codec_type,codec_name,sample_rate,channels",
            "-of",
            "json",
            str(wav_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(res.stdout)
    audio = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    assert audio is not None, f"No audio stream found in {wav_path}"
    duration = float(info["format"]["duration"])
    return audio, duration


def _wav_window_rms(wav_path: Path, start_s: float, end_s: float) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        nframes = wf.getnframes()
        start_idx = max(0, min(nframes, int(round(start_s * sr))))
        end_idx = max(start_idx, min(nframes, int(round(end_s * sr))))
        wf.setpos(start_idx)
        raw = wf.readframes(end_idx - start_idx)
    if not raw:
        return 0.0
    count = len(raw) // 2
    samples = struct.unpack(f"<{count}h", raw)
    total_sq = sum((s / 32768.0) ** 2 for s in samples)
    return math.sqrt(total_sq / max(1, count))


def _build_sample_episode_spec() -> tuple[dict, dict, dict]:
    chapters = [
        ("ch01", "Fifty Kilometers on Gravity Alone", "day", 48.0),
        ("ch02", "Surveyors Across the Valley", "day", 52.0),
        ("ch03", "Anatomy of the Inverted Siphon", "day", 56.0),
        ("ch04", "Peak Flow and Masonry Stress", "golden", 54.0),
        ("ch05", "Stormwater Crisis and Siege Pressure", "rainDusk", 58.0),
        ("ch06", "Night Inspection Under Lantern Light", "night", 50.0),
        ("ch07", "Sunrise Breakthrough at Castellum", "sunrise", 60.0),
        ("ch08", "Two Thousand Years of Gravity Craft", "day", 46.0),
    ]
    script_spec = {
        "series": "Folded Systems",
        "episode": "s1e01-roman-aqueduct",
        "title": "How Roman Aqueducts Moved Millions of Liters Without a Single Pump",
        "voice": "en-GB-RyanNeural",
        "crossfade_s": 0.6,
        "chapters": [
            {
                "id": cid,
                "title": title,
                "mood": mood,
                "intro_pause_s": 1.2,
                "beats": [
                    {
                        "id": f"{cid}_b1",
                        "text": f"Narration beat for {title} with clear physical engineering detail.",
                        "pause_after_s": 1.0,
                        "visual_cue": f"cue_{cid}",
                    }
                ],
            }
            for cid, title, mood, _ in chapters
        ],
        "shorts": [
            {
                "id": "short01",
                "title": "How Rome Built a 50km Water Bridge",
                "source_chapter": "ch03",
                "beats": [{"id": "s1_b1", "text": "Short hook beat.", "pause_after_s": 0.6}],
            },
            {
                "id": "short02",
                "title": "How the Castellum Split City Water",
                "source_chapter": "ch07",
                "beats": [{"id": "s2_b1", "text": "Climax short beat.", "pause_after_s": 0.6}],
            },
        ],
    }
    timing = {
        "episode": "s1e01-roman-aqueduct",
        "chapters": [{"id": cid, "duration_s": dur, "wav": f"narration/{cid}.wav"} for cid, _, _, dur in chapters],
        "shorts": [
            {"id": "short01", "duration_s": 39.5, "wav": "narration/short01.wav"},
            {"id": "short02", "duration_s": 41.2, "wav": "narration/short02.wav"},
        ],
    }
    schedule_entry = {
        "id": "s1e01-roman-aqueduct",
        "series_id": "s1",
        "title": script_spec["title"],
        "hero_mechanics": ["chorobates", "pont du gard", "castellum"],
    }
    return script_spec, timing, schedule_entry


class TestGenresAndNormalization(unittest.TestCase):
    def test_exact_17_genres_shared_across_modules(self) -> None:
        self.assertEqual(len(gemini_music.VALID_GEMINI_MUSIC_GENRES), 17)
        self.assertEqual(gemini_music.VALID_GEMINI_MUSIC_GENRES, EXPECTED_GENRES_17)
        self.assertEqual(build_music.VALID_GEMINI_MUSIC_GENRES, EXPECTED_GENRES_17)

    def test_genre_normalization_and_bilingual_patterns(self) -> None:
        for genre in EXPECTED_GENRES_17:
            self.assertEqual(gemini_music.normalize_genre(genre), genre)
            pat = gemini_music.resolve_genre_pattern(genre)
            self.assertIsNotNone(pat.search(genre), msg=f"Pattern did not match canonical genre {genre!r}")

        alias_cases = {
            None: "Nhạc điện ảnh",
            "": "Nhạc điện ảnh",
            "   ": "Nhạc điện ảnh",
            "Cinematic": "Nhạc điện ảnh",
            "soundtrack": "Nhạc điện ảnh",
            "lofi": "Lo-fi",
            "AMBIENT": "Ambient",
            "folk": "Nhạc dân gian",
            "Classical": "Cổ điển",
            "cổ điển": "Cổ điển",
            "acoustic": "Acoustic",
            "Electronic": "Điện tử",
            "edm": "Điện tử",
            "hip hop": "Hip Hop và Rap",
            "Rap": "Hip Hop và Rap",
            "jazz": "Jazz và Blues",
            "Blues": "Jazz và Blues",
            "Country": "Đồng quê",
            "kpop": "Nhạc K-pop",
            "Latin": "Latinh",
            "Custom": "Tuỳ chỉnh",
            "Tùy chỉnh": "Tuỳ chỉnh",
        }
        for raw, expected in alias_cases.items():
            self.assertEqual(gemini_music.normalize_genre(raw), expected, msg=f"Failed for {raw!r}")

        en_labels = {
            "Nhạc điện ảnh": "Cinematic",
            "Nhạc dân gian": "Folk",
            "Cổ điển": "Classical",
            "Điện tử": "Electronic",
            "Đồng quê": "Country",
            "Nhạc K-pop": "K-Pop",
            "Latinh": "Latin",
            "Tuỳ chỉnh": "Custom",
        }
        for canonical, en_text in en_labels.items():
            pat = gemini_music.resolve_genre_pattern(canonical)
            self.assertIsNotNone(pat.search(en_text), msg=f"Pattern for {canonical!r} missed {en_text!r}")

    def test_duration_and_vocals_normalization(self) -> None:
        self.assertEqual(gemini_music.normalize_duration_tier("Ngắn"), "short")
        self.assertEqual(gemini_music.normalize_duration_tier("30s"), "short")
        self.assertEqual(gemini_music.normalize_duration_tier("Tiêu chuẩn"), "standard")
        self.assertEqual(gemini_music.normalize_duration_tier(None), "standard")
        with self.assertRaises(ValueError):
            gemini_music.normalize_duration_tier("feature-length")

        self.assertEqual(gemini_music.resolve_gemini_music_duration_tier(40, "short"), "short")
        self.assertEqual(gemini_music.resolve_gemini_music_duration_tier(40, "long"), "standard")
        self.assertEqual(gemini_music.normalize_vocals_option("Không lời"), "instrumental")
        self.assertEqual(gemini_music.normalize_vocals_option("With vocals"), "with_vocals")
        self.assertEqual(gemini_music.normalize_vocals_option("Tùy chỉnh"), "custom")
        with self.assertRaises(ValueError):
            gemini_music.normalize_vocals_option("choir-only")


class TestPromptSanitizationAndRetry(unittest.TestCase):
    def test_sanitize_strips_prefixes_chords_cuesheets_violence_and_bounds_length(self) -> None:
        raw = (
            "Tạo bản nhạc dựa theo yêu cầu này: "
            "Cue Sheet: 0-5s opening hook features crisp solo cello (with intense percussion and clash). "
            "15-30s Opening hook: warm strings in Am - F - C - G chord progression, 68-76 BPM, "
            "rising through a bloody battle, war drums, execution and massacre at the siege. "
            + ("Expansive warm acoustic documentary texture with clean melodic headroom. " * 12)
        )
        out = gemini_music.sanitize_gemini_music_prompt(raw, duration_tier="standard")
        self.assertTrue(out.startswith("Instrumental background music track: "))
        self.assertLessEqual(len(out), 520)
        self.assertTrue(out.endswith("."))
        lower = out.lower()
        for forbidden in (
            "tạo bản nhạc",
            "cue sheet",
            "0-5s",
            "15-30s",
            "am - f - c - g",
            "chord progression",
            "bloody battle",
            "war drums",
            "execution",
            "massacre",
            "siege",
            "68-76 bpm",
        ):
            self.assertNotIn(forbidden, lower, msg=f"Forbidden token {forbidden!r} remained in {out!r}")
        self.assertIn("72 bpm", lower)
        self.assertNotIn("30-second compact score", lower)

    def test_sanitize_short_tier_adds_compact_suffix_within_520_chars(self) -> None:
        raw = "Create music: Warm solo cello over limestone chamber pulse, 84 BPM. " + ("Delicate phrasing. " * 35)
        out = gemini_music.sanitize_gemini_music_prompt(raw, duration_tier="short")
        self.assertLessEqual(len(out), 520)
        self.assertIn("30-second compact score with clean outro.", out)

    def test_sanitize_prompt_for_retry_escalation_1_2_3(self) -> None:
        raw = (
            "Create music: Tense documentary underscore during a bloody war and murder campaign "
            "(harsh battle drums), 70-80 BPM, in Dm - Bb - F - C chord arc."
        )
        p1 = gemini_music.sanitize_prompt_for_retry(
            raw, attempt=1, genre="Cổ điển", lead_instrument="Solo Cello", bpm=82, vocals="instrumental"
        )
        p2 = gemini_music.sanitize_prompt_for_retry(
            raw, attempt=2, genre="Cổ điển", lead_instrument="Solo Cello", bpm=82, vocals="instrumental"
        )
        p3 = gemini_music.sanitize_prompt_for_retry(
            raw, attempt=3, genre="Cổ điển", lead_instrument="Solo Cello", bpm=82, vocals="instrumental", duration_tier="short"
        )

        self.assertTrue(p1.startswith("Instrumental background music track: "))
        self.assertLessEqual(len(p1), 520)

        for p in (p1, p2, p3):
            low = p.lower()
            self.assertNotIn("murder", low)
            self.assertNotIn("bloody", low)
            self.assertNotIn("dm - bb - f - c", low)
            self.assertLessEqual(len(p), 520)

        self.assertIn("no vocals", p2.lower())
        self.assertIn("solo cello", p3.lower())
        self.assertIn("82 bpm", p3.lower())
        self.assertIn("cổ điển", p3.lower())
        self.assertIn("30-second compact score with clean outro.", p3)

        # Short/empty raw input at attempt 2 escalates automatically to attempt 3 safe fallback
        p2_short = gemini_music.sanitize_prompt_for_retry(
            "war", attempt=2, genre="Ambient", lead_instrument="Wooden Flute", bpm=68, vocals="instrumental"
        )
        self.assertIn("wooden flute", p2_short.lower())
        self.assertIn("68 bpm", p2_short.lower())
        self.assertIn("no vocals", p2_short.lower())


class TestAudioSniffAndUrlFiltering(unittest.TestCase):
    def test_sniff_audio_format_all_supported_headers_and_rejections(self) -> None:
        self.assertEqual(gemini_music.sniff_audio_format(b"ID3\x04\x00\x00\x00\x00\x00\x00"), "mp3")
        self.assertEqual(gemini_music.sniff_audio_format(b"\xff\xfb\x90\x00" + b"\x00" * 8), "mp3")
        self.assertEqual(gemini_music.sniff_audio_format(b"\xff\xf3\x64\x00" + b"\x00" * 8), "mp3")
        self.assertEqual(gemini_music.sniff_audio_format(b"RIFF\x24\x00\x00\x00WAVEfmt "), "wav")
        self.assertEqual(gemini_music.sniff_audio_format(b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81"), "webm")
        self.assertEqual(gemini_music.sniff_audio_format(b"OggS\x00\x02\x00\x00"), "ogg")
        self.assertEqual(gemini_music.sniff_audio_format(b"fLaC\x00\x00\x00\x22"), "flac")
        self.assertEqual(gemini_music.sniff_audio_format(b"\xff\xf1\x50\x80\x00\x1f\xfc"), "aac")
        self.assertEqual(gemini_music.sniff_audio_format(b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00"), "m4a")

        for non_audio in (
            b"",
            b"ID",
            b"<!DOCTYPE html><html>",
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR",
            b'{"status":"ok"}',
            b"RIFF\x00\x00\x00\x00AVI ",
        ):
            self.assertIsNone(gemini_music.sniff_audio_format(non_audio), msg=f"Unexpected match for {non_audio!r}")

    def test_is_likely_audio_url_and_response(self) -> None:
        accepted_urls = (
            "blob:https://gemini.google.com/6a0f7a8b-1234-5678-9abc-def012345678",
            "data:audio/mpeg;base64,SUQzBAAAAAA=",
            "https://contribution.usercontent.google.com/download?id=abc123",
            "https://storage.googleapis.com/bucket/track.mp3?sig=1",
            "https://cdn.example.com/sound/bed.wav",
            "https://cdn.example.com/sound/bed.webm#t=0",
            "https://cdn.example.com/sound/bed.m4a",
            "https://cdn.example.com/sound/bed.ogg",
        )
        for url in accepted_urls:
            self.assertTrue(gemini_music.is_likely_audio_url(url), msg=f"Should accept audio URL {url!r}")
            self.assertTrue(gemini_music.is_potentially_audio_response("application/octet-stream", url))

        for short_url in ("", "blob:"):
            self.assertFalse(gemini_music.is_likely_audio_url(short_url), msg=f"Should reject short URL {short_url!r}")

        rejected_urls = (
            "https://lh3.googleusercontent.com/a/ACg8ocL12345=s96-c",
            "https://lh5.googleusercontent.com/p/AF1QipN123=w400-h300",
            "https://googleusercontent.com/a/default-user",
            "https://gemini.google.com/static/icon.png",
            "https://gemini.google.com/static/cover.jpg?v=2",
            "https://gemini.google.com/static/app.js",
            "https://gemini.google.com/static/styles.css",
            "https://fonts.gstatic.com/s/inter/font.woff2",
            "https://play.google.com/log?format=json",
            "https://clients6.google.com/rpc",
        )
        for url in rejected_urls:
            self.assertFalse(gemini_music.is_likely_audio_url(url), msg=f"Should reject URL {url!r}")
            self.assertFalse(
                gemini_music.is_potentially_audio_response("image/png", url),
                msg=f"Should reject non-audio response for {url!r}",
            )

        self.assertTrue(gemini_music.is_potentially_audio_response("audio/mpeg", "https://gemini.google.com/stream/1"))
        self.assertTrue(gemini_music.is_potentially_audio_response("video/webm", "https://gemini.google.com/media/1"))
        self.assertFalse(gemini_music.is_potentially_audio_response("application/json", "https://gemini.google.com/app"))
        self.assertFalse(
            gemini_music.is_potentially_audio_response(
                "audio/mpeg",
                "https://lh3.googleusercontent.com/a/avatar.png=s64-c",
            )
        )


class TestPlanEpisodeMusic(unittest.TestCase):
    def test_plan_episode_music_per_chapter_and_act4(self) -> None:
        script_spec, timing, schedule_entry = _build_sample_episode_spec()

        # Per-chapter: 8 chapter tracks + 2 short tracks
        plan_ch = build_music.plan_episode_music(
            script_spec, timing=timing, schedule_entry=schedule_entry, mode="per-chapter"
        )
        self.assertEqual(plan_ch["mode"], "per-chapter")
        self.assertEqual(len(plan_ch["tracks"]), 10)
        self.assertEqual(len(plan_ch["clip_beds"]), 10)
        self.assertTrue(all(b["preserve_intro_hook"] is True and b["start_offset_s"] == 0.0 for b in plan_ch["clip_beds"]))

        # Emotional contrast across chapters
        ch_tracks = [t for t in plan_ch["tracks"] if t["kind"] == "chapter"]
        self.assertEqual(ch_tracks[0]["act_role"], "opening_hook")
        self.assertEqual(ch_tracks[6]["act_role"], "dramatic_climax")
        self.assertEqual(ch_tracks[7]["act_role"], "reflective_outro")
        self.assertGreater(ch_tracks[6]["bpm"], ch_tracks[7]["bpm"])
        self.assertGreater(ch_tracks[6]["bpm"], ch_tracks[0]["bpm"])

        # Act-4: 4 standard act tracks + 2 short tracks, still 10 clip_beds
        plan_act4 = build_music.plan_episode_music(
            script_spec, timing=timing, schedule_entry=schedule_entry, mode="act-4"
        )
        self.assertEqual(plan_act4["mode"], "act-4")
        self.assertEqual(len(plan_act4["tracks"]), 6)
        self.assertEqual(len(plan_act4["clip_beds"]), 10)
        act_tracks = [t for t in plan_act4["tracks"] if t["kind"] == "act"]
        self.assertEqual([t["track_id"] for t in act_tracks], ["act1_open", "act2_anatomy", "act3_crisis", "act4_climax"])
        self.assertEqual(act_tracks[0]["clip_ids"], ["ch01", "ch02"])
        self.assertEqual(act_tracks[3]["clip_ids"], ["ch07", "ch08"])

        bed_by_id = {b["clip_id"]: b for b in plan_act4["clip_beds"]}
        self.assertTrue(bed_by_id["ch01"]["preserve_intro_hook"])
        self.assertEqual(bed_by_id["ch01"]["start_offset_s"], 0.0)
        self.assertFalse(bed_by_id["ch02"]["preserve_intro_hook"])
        self.assertGreater(bed_by_id["ch02"]["start_offset_s"], 0.0)

        for plan in (plan_ch, plan_act4):
            for tr in plan["tracks"]:
                prompt = tr["prompt"]
                self.assertGreaterEqual(len(prompt), 30)
                self.assertLessEqual(len(prompt), 520)
                self.assertIn(build_music.MANDATORY_VOCAL_HEADROOM_SUFFIX, prompt)
                self.assertIn(tr["genre"], build_music.VALID_GEMINI_MUSIC_GENRES)
                self.assertNotIn(tr["genre"], build_music.VOICEOVER_DISCOURAGED_GENRES)
                low = prompt.lower()
                for banned in ("war drums", "battle clash", "massacre", "bloodshed", "slaughter", "am - f - c - g"):
                    self.assertNotIn(banned, low)

                # Confirm prompt also survives Lyria sanitization cleanly
                sanitized = gemini_music.sanitize_gemini_music_prompt(prompt, duration_tier=tr["duration_tier"])
                self.assertLessEqual(len(sanitized), 520)

    def test_script_template_and_music_override_validation(self) -> None:
        template_path = REPO_ROOT / "studio" / "templates" / "episode-template" / "script-template.json"
        template_spec = json.loads(template_path.read_text(encoding="utf-8"))
        self.assertIn("music", template_spec)
        self.assertEqual(template_spec["music"]["provider"], "gemini-lyria")
        self.assertIn(template_spec["music"]["genre"], build_music.VALID_GEMINI_MUSIC_GENRES)

        # Ensure build_narration config resolution stays intact
        voice, rate, pitch = build_narration.resolve_tts_config(template_spec)
        self.assertEqual(voice, "en-GB-RyanNeural")
        self.assertTrue(rate and pitch)

        # Ensure template works cleanly in both plan modes
        for mode in ("per-chapter", "act-4"):
            planned = build_music.plan_episode_music(template_spec, mode=mode)
            self.assertEqual(len(planned["clip_beds"]), len(template_spec["chapters"]) + len(template_spec["shorts"]))

        # Fail-fast validation on bad genre or too-short override prompt
        bad_genre = json.loads(json.dumps(template_spec))
        bad_genre["music"]["genre"] = "Heavy Metal"
        with self.assertRaises(ValueError):
            build_music.plan_episode_music(bad_genre)

        bad_prompt = json.loads(json.dumps(template_spec))
        bad_prompt["music"]["tracks"] = {"ch01": "too short"}
        with self.assertRaises(ValueError):
            build_music.plan_episode_music(bad_prompt)


class TestPrepareClipMusicBedFFmpeg(unittest.TestCase):
    def test_shorter_source_crossfade_loops_and_longer_source_trims_with_fadeout(self) -> None:
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            self.skipTest("ffmpeg/ffprobe required for FFmpeg bed integration test")

        with tempfile.TemporaryDirectory(prefix="pc_music_bed_") as tmp:
            root = Path(tmp)

            # 1. Shorter source (4.0s @ 44.1kHz) -> target 9.5s via crossfade loop
            short_src = _write_sine_wav(root / "short_src.wav", 4.0, sample_rate=44100, freq_hz=330.0)
            looped_out = root / "ch01_bed.wav"
            res_loop = build_music.prepare_clip_music_bed(
                str(short_src),
                str(looped_out),
                target_duration_s=9.5,
                preserve_intro_hook=True,
                mid_scoop_eq=True,
            )
            self.assertTrue(res_loop["looped"])
            self.assertGreater(res_loop["crossfade_s"], 0.0)
            self.assertEqual(res_loop["sample_rate"], 48000)
            self.assertEqual(res_loop["channels"], 2)
            self.assertGreaterEqual(looped_out.stat().st_size, 10_000)

            audio_loop, dur_loop = _ffprobe_audio_stream(looped_out)
            self.assertEqual(audio_loop["codec_name"], "pcm_s16le")
            self.assertEqual(int(audio_loop["sample_rate"]), 48000)
            self.assertEqual(int(audio_loop["channels"]), 2)
            self.assertAlmostEqual(dur_loop, 9.5, delta=0.1)
            self.assertGreater(_wav_window_rms(looped_out, 2.0, 5.0), _wav_window_rms(looped_out, 9.35, 9.5) * 3.0)

            # 2. Longer source (12.0s @ 44.1kHz) -> target 5.5s via trim + 1.8s fadeout
            long_src = _write_sine_wav(root / "long_src.wav", 12.0, sample_rate=44100, freq_hz=440.0)
            trim_out = root / "ch02_bed.wav"
            res_trim = build_music.prepare_clip_music_bed(
                str(long_src),
                str(trim_out),
                target_duration_s=5.5,
                preserve_intro_hook=True,
                mid_scoop_eq=True,
            )
            self.assertFalse(res_trim["looped"])
            self.assertEqual(res_trim["crossfade_s"], 0.0)
            self.assertEqual(res_trim["sample_rate"], 48000)
            self.assertEqual(res_trim["channels"], 2)

            audio_trim, dur_trim = _ffprobe_audio_stream(trim_out)
            self.assertEqual(audio_trim["codec_name"], "pcm_s16le")
            self.assertEqual(int(audio_trim["sample_rate"]), 48000)
            self.assertEqual(int(audio_trim["channels"]), 2)
            self.assertAlmostEqual(dur_trim, 5.5, delta=0.1)
            self.assertGreater(_wav_window_rms(trim_out, 1.0, 2.5), _wav_window_rms(trim_out, 5.35, 5.5) * 3.0)

            # 3. Silent input must fail fast
            silent_src = _write_sine_wav(root / "silent.wav", 3.0, amplitude=0.0)
            with self.assertRaises(RuntimeError):
                build_music.prepare_clip_music_bed(str(silent_src), str(root / "bad_bed.wav"), target_duration_s=2.0)


class TestAssembleEpisodeMusicResolution(unittest.TestCase):
    def test_resolve_clip_music_wav_modes_and_fail_fast(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pc_resolve_music_") as tmp:
            ep_dir = Path(tmp) / "s1e01-roman-aqueduct"
            music_dir = ep_dir / "music"
            music_dir.mkdir(parents=True)

            # auto without music_manifest.json -> None (procedural backwards compat)
            self.assertIsNone(assemble_episode.resolve_clip_music_wav(str(ep_dir), "ch01", "auto"))

            # procedural always returns None even when manifest + valid bed exist
            bed_ch01 = music_dir / "ch01_bed.wav"
            bed_ch01.write_bytes(b"RIFF" + b"\x00" * 12_000)
            manifest_path = music_dir / "music_manifest.json"
            manifest_path.write_text(
                json.dumps({"beds": {"ch01": {"bed_wav": "music/ch01_bed.wav"}}}),
                encoding="utf-8",
            )
            self.assertIsNone(assemble_episode.resolve_clip_music_wav(str(ep_dir), "ch01", "procedural"))

            # auto with manifest + valid bed -> returns resolved path
            resolved_auto = assemble_episode.resolve_clip_music_wav(str(ep_dir), "ch01", "auto")
            self.assertEqual(Path(resolved_auto), bed_ch01.resolve())

            # auto with manifest + missing clip bed -> fail-fast RuntimeError (zero silent fallback!)
            with self.assertRaises(RuntimeError) as ctx_missing:
                assemble_episode.resolve_clip_music_wav(str(ep_dir), "ch02", "auto")
            self.assertIn("build_music.py", str(ctx_missing.exception))

            # gemini with missing bed -> fail-fast RuntimeError
            manifest_path.unlink()
            with self.assertRaises(RuntimeError) as ctx_gemini_missing:
                assemble_episode.resolve_clip_music_wav(str(ep_dir), "ch02", "gemini")
            self.assertIn("build_music.py", str(ctx_gemini_missing.exception))

            # gemini with undersized (<10KB) bed -> fail-fast RuntimeError
            tiny_bed = music_dir / "ch03_bed.wav"
            tiny_bed.write_bytes(b"tiny")
            with self.assertRaises(RuntimeError) as ctx_tiny:
                assemble_episode.resolve_clip_music_wav(str(ep_dir), "ch03", "gemini")
            self.assertIn("build_music.py", str(ctx_tiny.exception))

            # gemini with valid bed >= 10KB (even without manifest) -> returns path
            resolved_gem = assemble_episode.resolve_clip_music_wav(str(ep_dir), "ch01", "gemini")
            self.assertEqual(Path(resolved_gem), bed_ch01.resolve())

            # invalid music_source -> ValueError
            with self.assertRaises(ValueError):
                assemble_episode.resolve_clip_music_wav(str(ep_dir), "ch01", "invalid_mode")

    def test_render_clip_threads_music_wav_flag_and_cli_help(self) -> None:
        proc_help = subprocess.run(
            [sys.executable, str(REPO_ROOT / "studio" / "scripts" / "assemble_episode.py"), "--help"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc_help.returncode, 0, msg=proc_help.stderr)
        self.assertIn("--music-source", proc_help.stdout)
        self.assertIn("gemini", proc_help.stdout)
        self.assertIn("procedural", proc_help.stdout)

        with tempfile.TemporaryDirectory(prefix="pc_render_clip_") as tmp:
            ep_dir = Path(tmp) / "ep"
            (ep_dir / "music").mkdir(parents=True)
            bed_ch01 = ep_dir / "music" / "ch01_bed.wav"
            bed_ch01.write_bytes(b"RIFF" + b"\x00" * 12_000)
            (ep_dir / "music" / "music_manifest.json").write_text(
                json.dumps({"beds": {"ch01": {"bed_wav": "music/ch01_bed.wav"}}}),
                encoding="utf-8",
            )

            recorded_cmds: list[list[str]] = []

            def _fake_run_checked(cmd, _desc, capture_output=False):
                recorded_cmds.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

            fake_probe = {"video": {"nb_frames": "240"}, "audio": {"codec_name": "aac"}, "duration": 10.0, "size": 1000}
            with (
                mock.patch.object(assemble_episode, "run_checked", side_effect=_fake_run_checked),
                mock.patch.object(assemble_episode, "probe_media", return_value=fake_probe),
                mock.patch.object(assemble_episode, "mix_voice_layer", return_value=10.0),
            ):
                assemble_episode.render_clip(
                    "ffmpeg", "studio/ep", str(ep_dir), "ch01", 10.0, "1080p", "narration/ch01.wav", False, "auto"
                )
                assemble_episode.render_clip(
                    "ffmpeg", "studio/ep", str(ep_dir), "ch01", 10.0, "1080p", "narration/ch01.wav", False, "procedural"
                )

            self.assertEqual(len(recorded_cmds), 2)
            self.assertIn("--music-wav", recorded_cmds[0])
            self.assertEqual(
                Path(recorded_cmds[0][recorded_cmds[0].index("--music-wav") + 1]),
                bed_ch01.resolve(),
            )
            self.assertNotIn("--music-wav", recorded_cmds[1])


if __name__ == "__main__":
    unittest.main()
