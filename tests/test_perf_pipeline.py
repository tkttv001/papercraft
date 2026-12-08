"""Unit tests for GPU/NVENC/parallelism performance improvements across capture.py, assemble_episode.py, and build_narration.py."""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import wave

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
SCRIPTS_DIR = REPO_ROOT / "skills" / "papercraft" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from studio.scripts import assemble_episode  # noqa: E402
from studio.scripts import build_narration  # noqa: E402
import capture  # noqa: E402


class TestCapturePerformanceCliAndHelpers(unittest.TestCase):
    def setUp(self) -> None:
        capture.detect_nvenc.cache_clear()
        self.addCleanup(capture.detect_nvenc.cache_clear)

    def test_capture_cli_help_and_validation(self) -> None:
        capture_py = str(REPO_ROOT / "skills" / "papercraft" / "scripts" / "capture.py")
        proc_help = subprocess.run(
            [sys.executable, capture_py, "--help"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc_help.returncode, 0, msg=proc_help.stderr)
        for token in ("--gpu", "--encoder", "--batch-json", "high", "low", "nvenc", "libx264"):
            self.assertIn(token, proc_help.stdout)

        with tempfile.TemporaryDirectory(prefix="pc_cap_cli_") as tmp:
            bad_json = Path(tmp) / "bad.json"
            bad_json.write_text("{not valid json", encoding="utf-8")
            for bad_args in (
                ["--gpu", "ultra"],
                ["--encoder", "vp9"],
                ["overview", "--batch-json", str(bad_json)],
                ["--batch-json", str(bad_json)],
                ["--batch-json", str(Path(tmp) / "missing.json")],
            ):
                proc_bad = subprocess.run(
                    [sys.executable, capture_py, ".", *bad_args],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=15,
                )
                self.assertNotEqual(proc_bad.returncode, 0, msg=f"Expected failure for {bad_args}")

    def test_chrome_gpu_args_and_resolve_video_encoder_fail_fast(self) -> None:
        win_auto = capture.chrome_gpu_args("auto", os_name="nt")
        win_high = capture.chrome_gpu_args("high", os_name="nt")
        win_low = capture.chrome_gpu_args("low", os_name="nt")
        posix_high = capture.chrome_gpu_args("high", os_name="posix")

        self.assertEqual(win_auto, win_high)
        self.assertIn("--force_high_performance_gpu", win_high)
        self.assertIn("--use-angle=d3d11", win_high)
        self.assertNotIn("--force_high_performance_gpu", win_low)
        self.assertIn("--use-angle=d3d11", win_low)
        self.assertEqual(posix_high, ["--enable-gpu", "--ignore-gpu-blocklist"])

        with mock.patch.object(
            capture.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0, stdout="", stderr=""),
        ) as run_mock:
            self.assertTrue(capture.detect_nvenc("ffmpeg_cap_ok"))
            self.assertTrue(capture.detect_nvenc("ffmpeg_cap_ok"))
            self.assertEqual(run_mock.call_count, 1)
            self.assertEqual(capture.resolve_video_encoder("ffmpeg_cap_ok", "auto", 1920, 1080), "h264_nvenc")
            self.assertEqual(capture.resolve_video_encoder("ffmpeg_cap_ok", "auto", 120, 120), "libx264")
            self.assertEqual(capture.resolve_video_encoder("ffmpeg_cap_ok", "nvenc", 1920, 1080), "h264_nvenc")
            self.assertEqual(capture.resolve_video_encoder("ffmpeg_cap_ok", "libx264", 1920, 1080), "libx264")
            with self.assertRaises(SystemExit):
                capture.resolve_video_encoder("ffmpeg_cap_ok", "nvenc", 120, 120)

        with mock.patch.object(
            capture.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 1, stdout="", stderr="no nvenc"),
        ):
            self.assertFalse(capture.detect_nvenc("ffmpeg_cap_fail"))
            self.assertEqual(capture.resolve_video_encoder("ffmpeg_cap_fail", "auto", 1920, 1080), "libx264")
            with self.assertRaises(SystemExit):
                capture.resolve_video_encoder("ffmpeg_cap_fail", "nvenc", 1920, 1080)

        with self.assertRaises(SystemExit):
            capture.resolve_video_encoder("ffmpeg_cap_ok", "bad", 1920, 1080)

    def test_batch_json_reuses_single_chrome_and_fails_fast(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pc_cap_batch_") as tmp:
            root = Path(tmp)
            jobs_file = root / "jobs.json"
            jobs_payload = [
                {"page": "ep/index.html?chapter=ch01", "shots": ["ch01_still:time=5.0,24"], "size": "1600x900", "out": "frames"},
                {"page": "ep/index.html?chapter=thumb", "shots": ["thumbnail:time=1.8,24"], "size": "1080p", "out": "frames"},
                {"page": "ep/index.html?chapter=short01", "shots": ["short01_safe:time=10.0,24"], "size": "reel", "safe": "all", "out": "frames"},
            ]
            jobs_file.write_text(json.dumps(jobs_payload), encoding="utf-8")

            # Also verify {"jobs": [...]} wrapper is accepted by _load_jobs
            wrapped_file = root / "wrapped.json"
            wrapped_file.write_text(json.dumps({"jobs": jobs_payload}), encoding="utf-8")
            parsed_wrapped = capture._load_jobs(capture.parse_args([str(root), "--batch-json", str(wrapped_file)]), str(root))
            self.assertEqual(len(parsed_wrapped), 3)
            self.assertEqual(parsed_wrapped[2]["safe"], "all")

            launch_calls: list[dict] = []
            executed_shots: list[tuple[str, tuple[int, int], str | None]] = []

            class _FakeBrowser:
                def close(self) -> None:
                    pass

            class _FakeChromium:
                def launch(self, **kwargs):
                    launch_calls.append(kwargs)
                    return _FakeBrowser()

            class _FakePlaywrightCtx:
                chromium = _FakeChromium()

                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return False

            def _fake_ensure_page(browser, port, page, q, hook, W, H, pg, cur_key, logs, errors):
                return object(), (page, q, hook), False

            def _fake_execute_shot(pg, job, shot, planned_shot, upload_state, upload_url, ffmpeg_exe):
                executed_shots.append((shot, (job["W"], job["H"]), job["safe"]))
                return False

            import playwright.sync_api  # noqa: E402

            with (
                mock.patch.object(playwright.sync_api, "sync_playwright", return_value=_FakePlaywrightCtx()),
                mock.patch.object(capture, "serve", return_value=(18999, "/__pc_chunk/test")),
                mock.patch.object(capture, "_ensure_page", side_effect=_fake_ensure_page),
                mock.patch.object(capture, "_execute_shot", side_effect=_fake_execute_shot),
                mock.patch.object(capture.shutil, "which", return_value="ffmpeg"),
                mock.patch.object(sys, "argv", ["capture.py", str(root), "--batch-json", str(jobs_file), "--gpu", "high"]),
            ):
                capture.main()

            self.assertEqual(len(launch_calls), 1)
            self.assertEqual(
                executed_shots,
                [
                    ("ch01_still:time=5.0,24", (1600, 900), None),
                    ("thumbnail:time=1.8,24", (1920, 1080), None),
                    ("short01_safe:time=10.0,24", (1080, 1920), "all"),
                ],
            )

            # Fail-fast: if job 2 fails, job 3 is skipped and main() exits 1
            executed_shots.clear()
            launch_calls.clear()

            def _fail_second(pg, job, shot, planned_shot, upload_state, upload_url, ffmpeg_exe):
                executed_shots.append((shot, (job["W"], job["H"]), job["safe"]))
                return shot.startswith("thumbnail:")

            with (
                mock.patch.object(playwright.sync_api, "sync_playwright", return_value=_FakePlaywrightCtx()),
                mock.patch.object(capture, "serve", return_value=(18999, "/__pc_chunk/test")),
                mock.patch.object(capture, "_ensure_page", side_effect=_fake_ensure_page),
                mock.patch.object(capture, "_execute_shot", side_effect=_fail_second),
                mock.patch.object(capture.shutil, "which", return_value="ffmpeg"),
                mock.patch.object(sys, "argv", ["capture.py", str(root), "--batch-json", str(jobs_file)]),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    capture.main()
            self.assertEqual(ctx.exception.code, 1)
            self.assertEqual(len(launch_calls), 1)
            self.assertEqual(len(executed_shots), 2)


class TestAssembleEpisodePerformance(unittest.TestCase):
    def setUp(self) -> None:
        assemble_episode.detect_nvenc.cache_clear()
        self.addCleanup(assemble_episode.detect_nvenc.cache_clear)

    def test_cli_exposes_encoder_and_gpu_choices(self) -> None:
        proc_help = subprocess.run(
            [sys.executable, str(REPO_ROOT / "studio" / "scripts" / "assemble_episode.py"), "--help"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc_help.returncode, 0, msg=proc_help.stderr)
        self.assertIn("--encoder", proc_help.stdout)
        self.assertIn("nvenc", proc_help.stdout)
        self.assertIn("libx264", proc_help.stdout)
        self.assertIn("--gpu", proc_help.stdout)
        self.assertIn("high", proc_help.stdout)
        self.assertIn("low", proc_help.stdout)

        for flag, bad in (("--encoder", "badenc"), ("--gpu", "ultra")):
            proc_bad = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "studio" / "scripts" / "assemble_episode.py"),
                    "--episode-dir", "studio/episodes/nonexistent",
                    flag, bad,
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertNotEqual(proc_bad.returncode, 0)

    def test_detect_nvenc_cached_and_resolve_video_encoder_fail_fast(self) -> None:
        with mock.patch.object(
            assemble_episode.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0, stdout="", stderr=""),
        ) as run_mock:
            self.assertTrue(assemble_episode.detect_nvenc("ffmpeg_ok"))
            self.assertTrue(assemble_episode.detect_nvenc("ffmpeg_ok"))
            self.assertEqual(run_mock.call_count, 1)
            probe_cmd = run_mock.call_args.args[0]
            self.assertIn("h264_nvenc", probe_cmd)
            self.assertIn("color=c=black:s=256x144:d=0.05", probe_cmd)
            self.assertEqual(assemble_episode.resolve_video_encoder("ffmpeg_ok", "auto"), "h264_nvenc")
            self.assertEqual(assemble_episode.resolve_video_encoder("ffmpeg_ok", "nvenc"), "h264_nvenc")
            self.assertEqual(assemble_episode.resolve_video_encoder("ffmpeg_ok", "libx264"), "libx264")

        with mock.patch.object(
            assemble_episode.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 1, stdout="", stderr="no nvenc"),
        ):
            self.assertFalse(assemble_episode.detect_nvenc("ffmpeg_fail"))
            self.assertEqual(assemble_episode.resolve_video_encoder("ffmpeg_fail", "auto"), "libx264")
            self.assertEqual(assemble_episode.resolve_video_encoder("ffmpeg_fail", "libx264"), "libx264")
            with self.assertRaises(RuntimeError) as ctx:
                assemble_episode.resolve_video_encoder("ffmpeg_fail", "nvenc")
            self.assertIn("nvenc", str(ctx.exception).lower())

        with mock.patch.object(assemble_episode.subprocess, "run", side_effect=OSError("missing")):
            self.assertFalse(assemble_episode.detect_nvenc("ffmpeg_err"))

        with self.assertRaises(ValueError):
            assemble_episode.resolve_video_encoder("ffmpeg_ok", "vp9")

    def test_concat_master_xfade_nvenc_vs_libx264_and_fail_fast(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pc_xfade_") as tmp:
            root = Path(tmp)
            ch1 = root / "ch01_voiced.mp4"
            ch2 = root / "ch02_voiced.mp4"
            ch1.write_bytes(b"v1")
            ch2.write_bytes(b"v2")
            out_master = root / "master.mp4"

            fake_probe = {"video": {"nb_frames": "240"}, "audio": {"codec_name": "aac"}, "duration": 10.0, "size": 1000}
            recorded_cmds: list[list[str]] = []

            def _fake_run_checked(cmd, _desc, capture_output=False):
                recorded_cmds.append(list(cmd))
                tmp_out = Path(cmd[-1])
                tmp_out.write_bytes(b"master-bytes")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            stdout_buf = io.StringIO()
            with (
                mock.patch.object(assemble_episode, "detect_nvenc", return_value=True),
                mock.patch.object(assemble_episode, "probe_media", return_value=fake_probe),
                mock.patch.object(assemble_episode, "run_checked", side_effect=_fake_run_checked),
                mock.patch("sys.stdout", stdout_buf),
            ):
                assemble_episode.concat_master_xfade("ffmpeg", [str(ch1), str(ch2)], str(out_master), 0.6)
                assemble_episode.concat_master_xfade("ffmpeg", [str(ch1), str(ch2)], str(out_master), 0.6, encoder="libx264")

            self.assertEqual(len(recorded_cmds), 2)
            nvenc_cmd, x264_cmd = recorded_cmds
            for flag in ("-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "19", "-b:v", "0", "-spatial-aq", "1", "-g", "12", "-bf", "2", "-colorspace", "bt709", "-color_range", "tv", "+faststart"):
                self.assertIn(flag, nvenc_cmd)
            for flag in ("-c:v", "libx264", "-preset", "medium", "-crf", "18", "-g", "12", "-bf", "2", "-colorspace", "bt709", "-color_range", "tv", "+faststart"):
                self.assertIn(flag, x264_cmd)
            self.assertIn("h264_nvenc", stdout_buf.getvalue())
            self.assertIn("libx264", stdout_buf.getvalue())

            with (
                mock.patch.object(assemble_episode, "detect_nvenc", return_value=False),
                mock.patch.object(assemble_episode, "run_checked") as run_checked_mock,
            ):
                with self.assertRaises(RuntimeError):
                    assemble_episode.concat_master_xfade("ffmpeg", [str(ch1), str(ch2)], str(out_master), 0.6, encoder="nvenc")
                run_checked_mock.assert_not_called()

    def test_render_clip_and_main_preserve_legacy_arity_and_thread_flags(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pc_render_flags_") as tmp:
            ep_dir = Path(tmp) / "ep"
            (ep_dir / "narration").mkdir(parents=True)
            timing = {
                "episode": "s2e01-test",
                "crossfade_s": 0.6,
                "chapters": [
                    {"id": "ch01", "duration_s": 5.0, "wav": "narration/ch01.wav"},
                    {"id": "ch02", "duration_s": 5.0, "wav": "narration/ch02.wav"},
                ],
                "shorts": [],
            }
            (ep_dir / "narration" / "timing.json").write_text(json.dumps(timing), encoding="utf-8")

            recorded_cmds: list[list[str]] = []

            def _fake_run_checked(cmd, _desc, capture_output=False):
                recorded_cmds.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

            fake_probe = {"video": {"nb_frames": "120"}, "audio": {"codec_name": "aac"}, "duration": 5.0, "size": 1000}
            with (
                mock.patch.object(assemble_episode, "run_checked", side_effect=_fake_run_checked),
                mock.patch.object(assemble_episode, "probe_media", return_value=fake_probe),
                mock.patch.object(assemble_episode, "mix_voice_layer", return_value=5.0),
            ):
                assemble_episode.render_clip(
                    "ffmpeg", "studio/ep", str(ep_dir), "ch01", 5.0, "1080p", "narration/ch01.wav", False
                )
                assemble_episode.render_clip(
                    "ffmpeg", "studio/ep", str(ep_dir), "ch01", 5.0, "1080p", "narration/ch01.wav", False, "procedural", "nvenc", "low"
                )

            self.assertNotIn("--encoder", recorded_cmds[0])
            self.assertNotIn("--gpu", recorded_cmds[0])
            self.assertEqual(recorded_cmds[1][recorded_cmds[1].index("--encoder") + 1], "nvenc")
            self.assertEqual(recorded_cmds[1][recorded_cmds[1].index("--gpu") + 1], "low")

            # Exact 4-arg concat_master_xfade & 9-arg render_clip in main() when defaults used
            seen_render_arities: list[int] = []
            seen_concat_calls: list[tuple[tuple, dict]] = []

            def _strict_render(*args):
                seen_render_arities.append(len(args))
                return str(ep_dir / "frames" / f"{args[3]}_voiced.mp4")

            def _strict_concat(ffmpeg_exe, voiced_paths, out_master, xfade_s, *extra, **kwargs):
                seen_concat_calls.append(((ffmpeg_exe, voiced_paths, out_master, xfade_s, *extra), kwargs))
                Path(out_master).write_bytes(b"mp4")

            with (
                mock.patch.object(assemble_episode.shutil, "which", return_value="ffmpeg"),
                mock.patch.object(assemble_episode, "render_clip", side_effect=_strict_render),
                mock.patch.object(assemble_episode, "concat_master_xfade", side_effect=_strict_concat),
                mock.patch.object(assemble_episode, "probe_media", return_value={
                    "video": {"width": 1920, "height": 1080, "r_frame_rate": "24/1"},
                    "audio": {"codec_name": "aac", "sample_rate": "48000", "channels": 2},
                    "duration": 9.4,
                    "size": 1024,
                }),
                mock.patch.object(assemble_episode, "measure_ebur128", return_value=(-16.0, -1.5)),
                mock.patch.object(assemble_episode, "extract_final_verify", return_value=[]),
            ):
                with mock.patch.object(sys, "argv", ["assemble_episode.py", "--episode-dir", str(ep_dir)]):
                    assemble_episode.main()
                self.assertEqual(seen_render_arities, [9, 9])
                self.assertEqual(len(seen_concat_calls[0][0]), 4)
                self.assertEqual(seen_concat_calls[0][1], {})

                seen_render_arities.clear()
                seen_concat_calls.clear()
                with mock.patch.object(sys, "argv", ["assemble_episode.py", "--episode-dir", str(ep_dir), "--encoder", "nvenc", "--gpu", "low"]):
                    assemble_episode.main()
                self.assertEqual(seen_render_arities, [11, 11])
                self.assertEqual(seen_concat_calls[0][1], {"encoder": "nvenc"})

    def test_extract_final_verify_parallel_preserves_order_and_fail_fast(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pc_verify_") as tmp:
            out_dir = Path(tmp) / "final_verify"
            lock = threading.Lock()
            active = 0
            max_active = 0

            def _fake_run_checked(cmd, _desc, capture_output=False):
                nonlocal active, max_active
                out_png = Path(cmd[-1])
                idx = int(out_png.name.split("_")[1])
                with lock:
                    active += 1
                    max_active = max(max_active, active)
                try:
                    # Deliberately make earlier frames slower to verify order preservation
                    time.sleep(0.06 if idx <= 2 else 0.01)
                finally:
                    with lock:
                        active -= 1
                out_png.write_bytes(b"png")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with (
                mock.patch.object(assemble_episode, "probe_media", return_value={"duration": 10.0}),
                mock.patch.object(assemble_episode, "run_checked", side_effect=_fake_run_checked),
            ):
                paths = assemble_episode.extract_final_verify("ffmpeg", "master.mp4", str(out_dir), count=6)

            self.assertGreaterEqual(max_active, 2)
            self.assertEqual(len(paths), 6)
            self.assertEqual(
                [Path(p).name.split("_")[1] for p in paths],
                ["01", "02", "03", "04", "05", "06"],
            )

            def _fail_on_third(cmd, _desc, capture_output=False):
                out_png = Path(cmd[-1])
                if out_png.name.startswith("v_03_"):
                    raise RuntimeError("verify extract failed")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with (
                mock.patch.object(assemble_episode, "probe_media", return_value={"duration": 10.0}),
                mock.patch.object(assemble_episode, "run_checked", side_effect=_fail_on_third),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    assemble_episode.extract_final_verify("ffmpeg", "master.mp4", str(out_dir), count=6)
                self.assertIn("verify extract failed", str(ctx.exception))

    def test_capture_stills_batches_jobs_cleans_temp_json_and_fails_fast(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pc_stills_") as tmp:
            ep_dir = Path(tmp) / "ep"
            (ep_dir / "frames").mkdir(parents=True)
            (ep_dir / "youtube-package.md").write_text("# dummy pkg\n", encoding="utf-8")
            timing = {
                "chapters": [
                    {"id": "ch01", "duration_s": 10.0, "mood": "day"},
                    {"id": "ch02", "duration_s": 20.0, "mood": "night"},
                    {"id": "ch03", "duration_s": 12.0, "mood": "rainDusk"},
                ],
                "shorts": [
                    {"id": "short01", "duration_s": 40.0},
                ],
            }

            batch_files_seen: list[Path] = []
            batch_cmds: list[list[str]] = []
            captured_jobs: list[dict] = []
            measure_calls: list[tuple[str, str]] = []
            thumb_calls: list[list[str]] = []

            def _fake_run_checked(cmd, _desc, capture_output=False):
                cmd_str = " ".join(str(x) for x in cmd)
                if "--batch-json" in cmd:
                    batch_cmds.append(list(cmd))
                    bj = Path(cmd[cmd.index("--batch-json") + 1])
                    self.assertTrue(bj.is_file())
                    batch_files_seen.append(bj)
                    jobs = json.loads(bj.read_text(encoding="utf-8"))
                    captured_jobs.extend(jobs)
                elif "measure.py" in cmd_str:
                    still_name = Path(cmd[cmd.index("--profile") - 1]).name
                    profile = cmd[cmd.index("--profile") + 1]
                    measure_calls.append((still_name, profile))
                elif "build_thumbnail.py" in cmd_str:
                    thumb_calls.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            def _fake_copy2(src, dst):
                Path(dst).write_bytes(b"thumb")
                return dst

            with (
                mock.patch.object(assemble_episode, "run_checked", side_effect=_fake_run_checked),
                mock.patch.object(assemble_episode.shutil, "copy2", side_effect=_fake_copy2),
            ):
                assemble_episode.capture_stills(str(ep_dir), "studio/episodes/ep", timing, workers=2, gpu="high")

            # 3 chapters + 1 thumb + 1 short = 5 jobs -> 2 batches
            self.assertEqual(len(batch_cmds), 2)
            for cmd in batch_cmds:
                self.assertEqual(cmd[cmd.index("--gpu") + 1], "high")
            self.assertEqual(len(captured_jobs), 5)
            shot_names = [j["shots"][0].split(":")[0] for j in captured_jobs]
            self.assertEqual(sorted(shot_names), ["ch01_still", "ch02_still", "ch03_still", "short01_safe", "thumbnail"])
            short_job = next(j for j in captured_jobs if j["shots"][0].startswith("short01_safe"))
            self.assertEqual(short_job["size"], "reel")
            self.assertEqual(short_job["safe"], "all")

            # Temp batch JSON directory cleaned up
            for bf in batch_files_seen:
                self.assertFalse(bf.exists())
                self.assertFalse(bf.parent.exists())

            self.assertEqual(
                sorted(measure_calls),
                [("ch01_still.png", "storybook"), ("ch02_still.png", "night"), ("ch03_still.png", "dusk")],
            )
            self.assertEqual(len(thumb_calls), 1)

            # Fail-fast: batch failure aborts before measure.py and still cleans temp JSON
            fail_batches: list[Path] = []
            measure_after_fail: list[list[str]] = []

            def _fail_batch(cmd, _desc, capture_output=False):
                if "--batch-json" in cmd:
                    bj = Path(cmd[cmd.index("--batch-json") + 1])
                    fail_batches.append(bj)
                    raise RuntimeError("chrome batch boom")
                measure_after_fail.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with mock.patch.object(assemble_episode, "run_checked", side_effect=_fail_batch):
                with self.assertRaises(RuntimeError) as ctx:
                    assemble_episode.capture_stills(str(ep_dir), "studio/episodes/ep", timing, workers=2, gpu="auto")
            self.assertIn("chrome batch boom", str(ctx.exception))
            self.assertEqual(measure_after_fail, [])
            for bf in fail_batches:
                self.assertFalse(bf.exists())
                self.assertFalse(bf.parent.exists())


class TestBuildNarrationParallelDecode(unittest.TestCase):
    def test_parallel_decode_preserves_beat_order_and_audio_content(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pc_narr_order_") as tmp:
            root = Path(tmp)
            script = {
                "episode": "s2e99-test",
                "voice": "en-US-AndrewMultilingualNeural",
                "crossfade_s": 0.6,
                "chapters": [
                    {
                        "id": "ch01",
                        "title": "Chapter One",
                        "beats": [
                            {"id": "b1", "text": "First beat", "pause_after_s": 0.0},
                            {"id": "b2", "text": "Second beat", "pause_after_s": 0.0},
                            {"id": "b3", "text": "Third beat", "pause_after_s": 0.0},
                        ],
                        "intro_pause_s": 0.0,
                    },
                    {
                        "id": "ch02",
                        "title": "Chapter Two",
                        "beats": [
                            {"id": "b1", "text": "Ch2 beat one", "pause_after_s": 0.0},
                        ],
                        "intro_pause_s": 0.0,
                    },
                ],
                "shorts": [
                    {
                        "id": "short01",
                        "title": "Short One",
                        "beats": [
                            {"id": "s1", "text": "Short beat one", "pause_after_s": 0.0},
                        ],
                        "intro_pause_s": 0.0,
                    }
                ],
            }
            script_path = root / "script.json"
            script_path.write_text(json.dumps(script), encoding="utf-8")

            async def _fake_synth(_sem, _text, _voice, _rate, _pitch, mp3_path, _bid):
                Path(mp3_path).write_bytes(b"fake-mp3")

            lock = threading.Lock()
            active = 0
            max_active = 0
            markers = {
                "ch01_b1": 1001,
                "ch01_b2": 2002,
                "ch01_b3": 3003,
                "ch02_b1": 4004,
                "short01_s1": 5005,
            }

            def _fake_decode(_ffmpeg_exe, mp3_path, _wav_tmp, beat_id):
                nonlocal active, max_active
                stem = Path(mp3_path).stem
                with lock:
                    active += 1
                    max_active = max(max_active, active)
                try:
                    # Make first beat slowest so completion order is reversed
                    time.sleep(0.08 if beat_id == "b1" else 0.01)
                finally:
                    with lock:
                        active -= 1
                val = markers[stem]
                return np.full((24000, build_narration.CHANNELS), val, dtype=np.int16)

            with (
                mock.patch.object(build_narration.shutil, "which", return_value="ffmpeg"),
                mock.patch.object(build_narration, "synth_line_with_retry", side_effect=_fake_synth),
                mock.patch.object(build_narration, "decode_mp3_to_pcm_array", side_effect=_fake_decode),
            ):
                timing = asyncio.run(
                    build_narration.build_all(
                        str(script_path),
                        str(root / "narration"),
                        str(root / "output" / "s2e99-test.srt"),
                    )
                )

            self.assertGreaterEqual(max_active, 2)
            self.assertEqual([b["id"] for b in timing["chapters"][0]["beats"]], ["b1", "b2", "b3"])
            self.assertEqual(timing["chapters"][0]["duration_s"], 1.5)

            with wave.open(str(root / "narration" / "ch01.wav"), "rb") as wf:
                raw = wf.readframes(wf.getnframes())
            samples = np.frombuffer(raw, dtype=np.int16).reshape(-1, build_narration.CHANNELS)
            self.assertEqual(len(samples), 72000)
            self.assertEqual(int(samples[0, 0]), 1001)
            self.assertEqual(int(samples[24000, 0]), 2002)
            self.assertEqual(int(samples[48000, 0]), 3003)

    def test_parallel_decode_fail_fast(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pc_narr_fail_") as tmp:
            root = Path(tmp)
            script = {
                "episode": "s2e99-fail",
                "voice": "en-US-AndrewMultilingualNeural",
                "chapters": [
                    {
                        "id": "ch01",
                        "title": "Chapter One",
                        "beats": [
                            {"id": "b1", "text": "Beat one"},
                            {"id": "b2", "text": "Beat two"},
                        ],
                    }
                ],
            }
            script_path = root / "script.json"
            script_path.write_text(json.dumps(script), encoding="utf-8")

            async def _fake_synth(_sem, _text, _voice, _rate, _pitch, mp3_path, _bid):
                Path(mp3_path).write_bytes(b"fake-mp3")

            def _fail_decode(_ffmpeg_exe, _mp3_path, _wav_tmp, beat_id):
                if beat_id == "b2":
                    raise RuntimeError("decode boom on b2")
                return np.full((24000, build_narration.CHANNELS), 123, dtype=np.int16)

            with (
                mock.patch.object(build_narration.shutil, "which", return_value="ffmpeg"),
                mock.patch.object(build_narration, "synth_line_with_retry", side_effect=_fake_synth),
                mock.patch.object(build_narration, "decode_mp3_to_pcm_array", side_effect=_fail_decode),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    asyncio.run(
                        build_narration.build_all(
                            str(script_path),
                            str(root / "narration"),
                            str(root / "output" / "s2e99-fail.srt"),
                        )
                    )
            self.assertIn("decode boom on b2", str(ctx.exception))
            self.assertFalse((root / "narration" / "timing.json").exists())


if __name__ == "__main__":
    unittest.main()
