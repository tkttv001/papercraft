"""Unit tests for studio/scripts/run_schedule_queue.py and studio/scripts/assemble_episode.py."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from studio.scripts import assemble_episode  # noqa: E402
from studio.scripts import run_schedule_queue as rsq  # noqa: E402
from tools import upload_youtube  # noqa: E402

TZ_NY = ZoneInfo("America/New_York")
TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")


def _make_slot(utc_dt: datetime) -> dict[str, str]:
    utc_dt = utc_dt.astimezone(timezone.utc)
    return {
        "vn_local": utc_dt.astimezone(TZ_VN).isoformat(),
        "ny_local": utc_dt.astimezone(TZ_NY).isoformat(),
        "utc": utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _build_valid_schedule(*, include_dst_week: bool = True) -> dict:
    # W1-W3: 4 main videos; W4: 2 videos; optional W15 spanning DST switch (2027-03-14T07:00Z)
    specs = [
        ("s1e01-roman-aqueduct", "s1", "Series 1: Hydraulic Wonders", 1, datetime(2026, 12, 10, 16, 0, tzinfo=timezone.utc)),
        ("s1e02-panama-canal", "s1", "Series 1: Hydraulic Wonders", 2, datetime(2026, 12, 15, 16, 0, tzinfo=timezone.utc)),
        ("s1e03-dutch-polders", "s1", "Series 1: Hydraulic Wonders", 2, datetime(2026, 12, 19, 15, 0, tzinfo=timezone.utc)),
        ("s1e04-venice-lagoon", "s1", "Series 1: Hydraulic Wonders", 3, datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)),
        ("s1e05-persian-qanat", "s1", "Series 1: Hydraulic Wonders", 4, datetime(2026, 12, 29, 16, 0, tzinfo=timezone.utc)),
        ("s1e06-angkor-hydraulic", "s1", "Series 1: Hydraulic Wonders", 4, datetime(2027, 1, 2, 15, 0, tzinfo=timezone.utc)),
    ]
    if include_dst_week:
        # W5 across 2027-03-14T07:00Z DST switch (using week=5 contiguous for test schedule)
        specs.extend([
            ("s2e01-dst-before", "s2", "Series 2: Global Arteries", 5, datetime(2027, 3, 9, 16, 0, tzinfo=timezone.utc)),   # 11:00 EST (-05:00)
            ("s2e02-dst-after", "s2", "Series 2: Global Arteries", 5, datetime(2027, 3, 16, 15, 0, tzinfo=timezone.utc)),   # 11:00 EDT (-04:00)
        ])

    series = [
        {
            "id": "s1",
            "title": "Series 1: Hydraulic Wonders",
            "playlist_name": "Series 1: Hydraulic Wonders",
            "weeks": [1, 2, 3, 4],
            "episode_ids": [s[0] for s in specs if s[1] == "s1"],
        }
    ]
    if include_dst_week:
        series.append({
            "id": "s2",
            "title": "Series 2: Global Arteries",
            "playlist_name": "Series 2: Global Arteries",
            "weeks": [5],
            "episode_ids": [s[0] for s in specs if s[1] == "s2"],
        })

    episodes = []
    for i, (ep_id, sid, pl_name, wk, main_utc) in enumerate(specs):
        next_id = specs[i + 1][0] if i + 1 < len(specs) else None
        episodes.append({
            "id": ep_id,
            "series_id": sid,
            "playlist_name": pl_name,
            "episode_index": i + 1,
            "week": wk,
            "phase": "warmup" if wk <= 3 else "scale",
            "title": f"How {ep_id.replace('-', ' ').title()} Works",
            "next_episode_id": next_id,
            "publish_main": _make_slot(main_utc),
            "publish_short01": _make_slot(main_utc + timedelta(hours=24, minutes=30)),
            "publish_short02": _make_slot(main_utc + timedelta(hours=48, minutes=30)),
            "status": "planned",
            "uploads": {"main": None, "short01": None, "short02": None},
        })
    episodes[0]["title"] = "How Roman Aqueducts Moved Millions of Liters Without a Single Pump"

    return {
        "channel": {
            "id": upload_youtube.DEFAULT_TARGET_CHANNEL_ID,
            "name": "Folded Systems",
            "forbidden_ids": list(upload_youtube.DEFAULT_FORBIDDEN_CHANNEL_IDS),
        },
        "cadence_rules": {
            "warmup_weeks": 3,
            "warmup_video_count": 4,
            "scale_videos_per_week": 2,
            "timezone_primary": "America/New_York",
            "timezone_local": "Asia/Ho_Chi_Minh",
            "dst_switch_utc": "2027-03-14T07:00:00Z",
        },
        "series": series,
        "episodes": episodes,
    }


def _create_episode_export_fixture(
    exports_dir: Path,
    ep_id: str = "s1e01-roman-aqueduct",
    *,
    main_title: str = "How Roman Aqueducts Moved Millions of Liters Without a Single Pump",
) -> Path:
    ep_dir = exports_dir / ep_id
    out = ep_dir / "output"
    out.mkdir(parents=True, exist_ok=True)
    for fname in (
        f"{ep_id}-1080p.mp4",
        f"{ep_id}.srt",
        "thumbnail-16x9.png",
        "short01-gravity-slope-9x16.mp4",
        "short02-castellum-splitter-9x16.mp4",
    ):
        (out / fname).write_bytes(b"fixture-media-bytes")

    pkg = ep_dir / "youtube-package.md"
    pkg.write_text(
        f"""# YouTube Publishing Package — {ep_id}

> **Deliverables Ready:**
> - **16:9 Master:** `output/{ep_id}-1080p.mp4`
> - **Subtitles:** `output/{ep_id}.srt`
> - **Thumbnail:** `output/thumbnail-16x9.png`

## 1. High-CTR English Title Options

1. **{main_title}** *(65 chars)*
2. **How Rome Moved Water 50km With Zero Pumps** *(42 chars)*

## 2. SEO Documentary Description

```text
Gravity aqueduct engineering inside a miniature papercraft world.
```

## 4. English Tags / Keywords

`roman aqueduct,civil engineering,folded systems,urban planning`

## 6. YouTube Shorts Subscriber Funnel Checklist

1. **Short 01 (`output/short01-gravity-slope-9x16.mp4` — 40.0s):**
   - **Title:** `How Rome Built a 50km Water Bridge #shorts`
   - **Related Video:** `{ep_id}-1080p.mp4` + pinned comment: `"Watch the full episode"`
2. **Short 02 (`output/short02-castellum-splitter-9x16.mp4` — 40.0s):**
   - **Title:** `How Rome Split City Water Without Valves #shorts`
   - **Related Video:** `{ep_id}-1080p.mp4` + pinned comment: `"See the full mechanism"`

## 7. Policy & Compliance Pre-Flight

- [x] **Audience Setting:** No, it's not 'Made for Kids'
""",
        encoding="utf-8",
    )
    return pkg


class TestScheduleValidationAndStatus(unittest.TestCase):
    def test_valid_schedule_with_dst_transition(self) -> None:
        sched = _build_valid_schedule(include_dst_week=True)
        summary = rsq.validate_schedule(sched)
        self.assertTrue(summary["valid"])
        self.assertEqual(summary["warmup_videos"], 4)
        self.assertEqual(summary["channel_id"], upload_youtube.DEFAULT_TARGET_CHANNEL_ID)
        self.assertEqual(summary["episode_count"], 8)

    def test_rejects_channel_guard_violations(self) -> None:
        bad_id = _build_valid_schedule(include_dst_week=False)
        bad_id["channel"]["id"] = upload_youtube.DEFAULT_FORBIDDEN_CHANNEL_IDS[0]
        with self.assertRaises(rsq.ScheduleValidationError):
            rsq.validate_schedule(bad_id)

        missing_forbidden = _build_valid_schedule(include_dst_week=False)
        missing_forbidden["channel"]["forbidden_ids"] = []
        with self.assertRaises(rsq.ScheduleValidationError):
            rsq.validate_schedule(missing_forbidden)

    def test_rejects_cadence_and_dec24_25_violations(self) -> None:
        # W1-W3 != 4 videos
        bad_warmup = _build_valid_schedule(include_dst_week=False)
        bad_warmup["episodes"][0]["week"] = 4
        with self.assertRaises(rsq.ScheduleValidationError) as ctx:
            rsq.validate_schedule(bad_warmup)
        self.assertIn("W1-W3", str(ctx.exception))

        # W4 != 2 videos
        bad_scale = _build_valid_schedule(include_dst_week=False)
        bad_scale["episodes"].pop()
        bad_scale["episodes"][-1]["next_episode_id"] = None
        bad_scale["series"][0]["episode_ids"].pop()
        with self.assertRaises(rsq.ScheduleValidationError) as ctx2:
            rsq.validate_schedule(bad_scale)
        self.assertIn("W4", str(ctx2.exception))

        # Main upload on Dec 24
        dec24 = _build_valid_schedule(include_dst_week=False)
        dec24_utc = datetime(2026, 12, 24, 16, 0, tzinfo=timezone.utc)
        dec24["episodes"][3]["publish_main"] = _make_slot(dec24_utc)
        dec24["episodes"][3]["publish_short01"] = _make_slot(dec24_utc + timedelta(hours=24, minutes=30))
        dec24["episodes"][3]["publish_short02"] = _make_slot(dec24_utc + timedelta(hours=48, minutes=30))
        with self.assertRaises(rsq.ScheduleValidationError) as ctx3:
            rsq.validate_schedule(dec24)
        self.assertIn("Dec 24-25", str(ctx3.exception))

    def test_rejects_offset_dst_shorts_window_and_chain_errors(self) -> None:
        # Wrong EST/EDT offset after March 14 DST switch
        bad_dst = _build_valid_schedule(include_dst_week=True)
        bad_dst["episodes"][-1]["publish_main"]["ny_local"] = "2027-03-16T10:00:00-05:00"
        with self.assertRaises(rsq.ScheduleValidationError) as ctx:
            rsq.validate_schedule(bad_dst)
        self.assertIn("EST/EDT", str(ctx.exception))

        # Wrong +07:00 wall-clock
        bad_vn = _build_valid_schedule(include_dst_week=False)
        bad_vn["episodes"][0]["publish_main"]["vn_local"] = "2026-12-10T22:00:00+07:00"
        with self.assertRaises(rsq.ScheduleValidationError):
            rsq.validate_schedule(bad_vn)

        # Short > 96h after main
        bad_short = _build_valid_schedule(include_dst_week=False)
        main_utc = datetime.fromisoformat(bad_short["episodes"][0]["publish_main"]["utc"].replace("Z", "+00:00"))
        bad_short["episodes"][0]["publish_short02"] = _make_slot(main_utc + timedelta(hours=97))
        with self.assertRaises(rsq.ScheduleValidationError) as ctx_s:
            rsq.validate_schedule(bad_short)
        self.assertIn("24.0h..96.0h", str(ctx_s.exception))

        # Broken next_episode_id chain & invalid series_id
        bad_chain = _build_valid_schedule(include_dst_week=False)
        bad_chain["episodes"][1]["next_episode_id"] = bad_chain["episodes"][0]["id"]
        bad_chain["episodes"][1]["series_id"] = "s99"
        with self.assertRaises(rsq.ScheduleValidationError):
            rsq.validate_schedule(bad_chain)

        bad_shorts_pl = copy.deepcopy(_build_valid_schedule(include_dst_week=False))
        bad_shorts_pl["channel"]["shorts_playlist_name"] = "Series 1: Hydraulic Wonders"
        with self.assertRaises(rsq.ScheduleValidationError):
            rsq.validate_schedule(bad_shorts_pl)

    def test_cli_validate_and_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sched_path = root / "schedule.json"
            sched_path.write_text(json.dumps(_build_valid_schedule(include_dst_week=False), indent=2), encoding="utf-8")

            proc_val = subprocess.run(
                [sys.executable, str(REPO_ROOT / "studio" / "scripts" / "run_schedule_queue.py"), "validate", "--schedule", str(sched_path)],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc_val.returncode, 0, msg=proc_val.stderr)
            self.assertIn("Schedule VALID", proc_val.stdout)

            proc_stat = subprocess.run(
                [sys.executable, str(REPO_ROOT / "studio" / "scripts" / "run_schedule_queue.py"), "status", "--schedule", str(sched_path), "--exports-dir", str(root / "exports")],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc_stat.returncode, 0, msg=proc_stat.stderr)
            self.assertIn("s1e01-roman-aqueduct", proc_stat.stdout)
            self.assertIn("Next episode: s1e01-roman-aqueduct", proc_stat.stdout)

            # Invalid schedule exits non-zero
            bad_sched = copy.deepcopy(_build_valid_schedule(include_dst_week=False))
            bad_sched["channel"]["id"] = "UCwkuMguQsV0_FhpDhSBhiIw"
            sched_path.write_text(json.dumps(bad_sched), encoding="utf-8")
            proc_bad = subprocess.run(
                [sys.executable, str(REPO_ROOT / "studio" / "scripts" / "run_schedule_queue.py"), "validate", "--schedule", str(sched_path)],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertNotEqual(proc_bad.returncode, 0)


class TestScheduleEpisodeExecution(unittest.TestCase):
    def test_package_mismatch_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sched = _build_valid_schedule(include_dst_week=False)
            sched_path = root / "schedule.json"
            sched_path.write_text(json.dumps(sched, indent=2), encoding="utf-8")
            exports_dir = root / "exports"
            _create_episode_export_fixture(
                exports_dir,
                ep_id="s1e01-roman-aqueduct",
                main_title="Completely Unrelated Carcassonne Siege Story",
            )
            with self.assertRaises(ValueError):
                rsq.schedule_episode(
                    ep_id="s1e01-roman-aqueduct",
                    schedule_path=sched_path,
                    exports_dir=exports_dir,
                    dry_run=True,
                )

    def test_dry_run_sequential_and_never_mutates_schedule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sched = _build_valid_schedule(include_dst_week=False)
            sched_text = json.dumps(sched, indent=2)
            sched_path = root / "schedule.json"
            sched_path.write_text(sched_text, encoding="utf-8")
            exports_dir = root / "exports"
            _create_episode_export_fixture(exports_dir, ep_id="s1e01-roman-aqueduct")

            recorded_cmds: list[list[str]] = []

            def _fake_subproc(cmd, **_kwargs):
                recorded_cmds.append(list(cmd))
                asset = cmd[cmd.index("--asset") + 1]
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps({"status": "dry_run_ok", "dry_run": True, "asset": asset}),
                    stderr="",
                )

            with mock.patch.object(rsq.subprocess, "run", side_effect=_fake_subproc):
                res = rsq.schedule_episode(
                    ep_id="s1e01-roman-aqueduct",
                    schedule_path=sched_path,
                    exports_dir=exports_dir,
                    dry_run=True,
                )

            self.assertTrue(res["dry_run"])
            self.assertEqual([c[c.index("--asset") + 1] for c in recorded_cmds], ["main", "short01", "short02"])
            # Main has Series playlist, Shorts route to Folded Systems — Shorts, and --playlist-id when present
            self.assertEqual(res["shorts_playlist"], "Folded Systems — Shorts")
            self.assertEqual(recorded_cmds[0][recorded_cmds[0].index("--playlist") + 1], "Series 1: Hydraulic Wonders")
            self.assertEqual(recorded_cmds[0][recorded_cmds[0].index("--target-channel-id") + 1], upload_youtube.DEFAULT_TARGET_CHANNEL_ID)
            self.assertNotIn("--related-video", recorded_cmds[0])
            for short_cmd in recorded_cmds[1:]:
                self.assertEqual(short_cmd[short_cmd.index("--playlist") + 1], "Folded Systems — Shorts")
                self.assertIn("--related-video", short_cmd)
                self.assertEqual(
                    short_cmd[short_cmd.index("--related-video") + 1],
                    "How Roman Aqueducts Moved Millions of Liters Without a Single Pump",
                )
            self.assertEqual(sched_path.read_text(encoding="utf-8"), sched_text)

            # With canonical playlist_id configured, --playlist-id is passed through too
            sched2 = json.loads(sched_text)
            sched2["channel"]["shorts_playlist_name"] = "Folded Systems — Shorts"
            sched2["channel"]["shorts_playlist_id"] = "PL_SHORTS_CANON"
            sched2["series"][0]["playlist_id"] = "PL_S1_CANON"
            sched_text2 = json.dumps(sched2, indent=2)
            sched_path.write_text(sched_text2, encoding="utf-8")
            recorded_cmds.clear()

            with mock.patch.object(rsq.subprocess, "run", side_effect=_fake_subproc):
                rsq.schedule_episode(
                    ep_id="s1e01-roman-aqueduct",
                    schedule_path=sched_path,
                    exports_dir=exports_dir,
                    dry_run=True,
                )

            self.assertEqual(recorded_cmds[0][recorded_cmds[0].index("--playlist-id") + 1], "PL_S1_CANON")
            for short_cmd in recorded_cmds[1:]:
                self.assertEqual(short_cmd[short_cmd.index("--playlist-id") + 1], "PL_SHORTS_CANON")
            self.assertEqual(sched_path.read_text(encoding="utf-8"), sched_text2)

    def test_live_sequential_atomic_update_and_partial_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sched = _build_valid_schedule(include_dst_week=False)
            sched_path = root / "schedule.json"
            sched_path.write_text(json.dumps(sched, indent=2), encoding="utf-8")
            exports_dir = root / "exports"
            _create_episode_export_fixture(exports_dir, ep_id="s1e01-roman-aqueduct")

            id_map = {
                "main": ("aaaaaaaaaaa", "https://youtu.be/aaaaaaaaaaa"),
                "short01": ("bbbbbbbbbbb", "https://www.youtube.com/shorts/bbbbbbbbbbb"),
                "short02": ("ccccccccccc", "https://www.youtube.com/shorts/ccccccccccc"),
            }

            def _fake_upload_fail_short02(cmd, **_kwargs):
                asset = cmd[cmd.index("--asset") + 1]
                if asset == "short02":
                    return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="transient failure")
                vid_id, vid_url = id_map[asset]
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps({"status": "uploaded", "video_id": vid_id, "video_url": vid_url}),
                    stderr="",
                )

            with mock.patch.object(rsq.subprocess, "run", side_effect=_fake_upload_fail_short02):
                with self.assertRaises(RuntimeError):
                    rsq.schedule_episode(
                        ep_id="s1e01-roman-aqueduct",
                        schedule_path=sched_path,
                        exports_dir=exports_dir,
                        dry_run=False,
                    )

            partial_data = rsq.load_schedule(sched_path)
            ep_partial = partial_data["episodes"][0]
            self.assertEqual(ep_partial["status"], "planned")
            self.assertEqual(ep_partial["uploads"]["main"]["video_id"], "aaaaaaaaaaa")
            self.assertEqual(ep_partial["uploads"]["short01"]["video_id"], "bbbbbbbbbbb")
            self.assertIsNone(ep_partial["uploads"]["short02"])

            # Re-run: skips already uploaded main/short01 and completes short02 -> status="scheduled"
            resumed_assets: list[str] = []

            def _fake_upload_finish(cmd, **_kwargs):
                asset = cmd[cmd.index("--asset") + 1]
                resumed_assets.append(asset)
                vid_id, vid_url = id_map[asset]
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps({"status": "uploaded", "video_id": vid_id, "video_url": vid_url}),
                    stderr="",
                )

            with mock.patch.object(rsq.subprocess, "run", side_effect=_fake_upload_finish):
                final_res = rsq.schedule_episode(
                    ep_id="s1e01-roman-aqueduct",
                    schedule_path=sched_path,
                    exports_dir=exports_dir,
                    dry_run=False,
                )

            self.assertEqual(resumed_assets, ["short02"])
            self.assertEqual(final_res["status"], "scheduled")
            saved = rsq.load_schedule(sched_path)
            ep_done = saved["episodes"][0]
            self.assertEqual(ep_done["status"], "scheduled")
            for asset, (vid_id, vid_url) in id_map.items():
                self.assertEqual(ep_done["uploads"][asset]["video_id"], vid_id)
                self.assertEqual(ep_done["uploads"][asset]["video_url"], vid_url)
                self.assertTrue(ep_done["uploads"][asset]["scheduled_at"])
                self.assertTrue(ep_done["uploads"][asset]["uploaded_at"])


class TestAssembleEpisodeParallelWorkers(unittest.TestCase):
    def test_workers_cli_flag_and_validation(self) -> None:
        proc_help = subprocess.run(
            [sys.executable, str(REPO_ROOT / "studio" / "scripts" / "assemble_episode.py"), "--help"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc_help.returncode, 0, msg=proc_help.stderr)
        self.assertIn("--workers", proc_help.stdout)

        proc_zero = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "studio" / "scripts" / "assemble_episode.py"),
                "--episode-dir", "studio/episodes/s1e01-roman-aqueduct",
                "--workers", "0",
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertNotEqual(proc_zero.returncode, 0)

    def test_parallel_render_preserves_exact_chapter_order_and_png_fallback_advice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ep_dir = Path(tmp) / "ep"
            (ep_dir / "narration").mkdir(parents=True)
            timing = {
                "episode": "s1e01-roman-aqueduct",
                "crossfade_s": 0.6,
                "chapters": [
                    {"id": "ch01", "duration_s": 10.0, "wav": "narration/ch01.wav"},
                    {"id": "ch02", "duration_s": 10.0, "wav": "narration/ch02.wav"},
                    {"id": "ch03", "duration_s": 10.0, "wav": "narration/ch03.wav"},
                    {"id": "ch04", "duration_s": 10.0, "wav": "narration/ch04.wav"},
                ],
                "shorts": [],
            }
            (ep_dir / "narration" / "timing.json").write_text(json.dumps(timing), encoding="utf-8")

            # Deliberately make ch01 slowest so completion order differs from chapter order
            delays = {"ch01": 0.08, "ch02": 0.01, "ch03": 0.04, "ch04": 0.01}
            concat_calls: list[list[str]] = []

            def _fake_render_clip(_ffmpeg, _rel_ep, _ep_dir, clip_id, *_args):
                time.sleep(delays[clip_id])
                return str(ep_dir / "frames" / f"{clip_id}_voiced.mp4")

            def _fake_concat(_ffmpeg, voiced_paths, out_master, _xfade):
                concat_calls.append(list(voiced_paths))
                Path(out_master).write_bytes(b"master")

            with (
                mock.patch.object(assemble_episode.shutil, "which", return_value="ffmpeg"),
                mock.patch.object(assemble_episode, "render_clip", side_effect=_fake_render_clip),
                mock.patch.object(assemble_episode, "concat_master_xfade", side_effect=_fake_concat),
                mock.patch.object(assemble_episode, "probe_media", return_value={
                    "video": {"width": 1920, "height": 1080, "r_frame_rate": "24/1"},
                    "audio": {"codec_name": "aac", "sample_rate": "48000", "channels": 2},
                    "duration": 38.2,
                    "size": 1048576,
                }),
                mock.patch.object(assemble_episode, "measure_ebur128", return_value=(-16.0, -1.5)),
                mock.patch.object(assemble_episode, "extract_final_verify", return_value=[]),
                mock.patch.object(sys, "argv", ["assemble_episode.py", "--episode-dir", str(ep_dir), "--workers", "4"]),
            ):
                assemble_episode.main()

            self.assertEqual(len(concat_calls), 1)
            self.assertEqual(
                [Path(p).name for p in concat_calls[0]],
                ["ch01_voiced.mp4", "ch02_voiced.mp4", "ch03_voiced.mp4", "ch04_voiced.mp4"],
            )

            # Verify PNG fallback fail-fast includes --workers 1 --skip-existing advice
            png_proc = subprocess.CompletedProcess([], 0, stdout="ch01: PNG frames instead of the WebCodecs stream (no WebCodecs)", stderr="")
            with mock.patch.object(assemble_episode, "run_checked", return_value=png_proc):
                with self.assertRaises(RuntimeError) as ctx:
                    assemble_episode.render_clip("ffmpeg", "studio/ep", str(ep_dir), "ch01", 10.0, "1080p", "narration/ch01.wav", False)
            self.assertIn("--workers 1 --skip-existing", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
