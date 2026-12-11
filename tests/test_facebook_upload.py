"""Offline unit tests for tools/upload_facebook.py."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import upload_facebook  # noqa: E402

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")


SAMPLE_FB_PACKAGE_MD = """# YouTube Publishing Package: *Folded Systems* — Ep. 2: Panama Canal (`s1e02-panama-canal`)

- **Series / Playlist:** `Folded Systems` / `Series 1: Hydraulic Wonders`
- **Channel:** `Folded Systems` (`@FoldedSystems`, `UCzLFJDQ5Dj5JI7cGbm5NWwQ`)
- **16:9 Master (`1920x1080 / 24fps`):** `output/s1e02-panama-canal-1080p.mp4`
- **Subtitles:** `output/s1e02-panama-canal.srt`
- **Thumbnail:** `output/thumbnail-16x9.jpg`

## 1. High-CTR English Title Options (< 65 chars)

1. **How the Panama Canal Lifts Massive Ships Over a Mountain Range** *(62 chars)*

## 2. SEO Documentary Description (Copy-Paste Ready)

```text
Every single day across Panama, 50,000-ton ocean cargo freighters climb 26 meters.

#FoldedSystems #PanamaCanal
```

## 4. English Tags / Keywords

`panama canal,gatun lake,gravity hydraulics,folded systems`

## 6. YouTube Shorts Subscriber Funnel Checklist

1. **Short 01 (`output/short01-gravity-locks-9x16.mp4` — 39.2s):**
   - **Title:** `How the Panama Canal Lifts Ships 26m With Zero Pumps #shorts`
   - **Description:** `26 vertical meters over the Continental Divide. Watch the full documentary in Related Video. #FoldedSystems #PanamaCanal #Shorts`
2. **Short 02 (`output/short02-mule-locomotives-9x16.mp4` — 40.0s):**
   - **Title:** `Why Panama Canal Trains Tow Ships Up 45-Degree Ramps #shorts`
   - **Caption:** `Just 60 cm of stone clearance inside Panama's concrete locks.`

## 7. Policy & Compliance Pre-Flight (Checked)

- [x] **Audience Setting:** Explicitly mark **"No, it's not 'Made for Kids'"**
"""


def _make_episode_tree(tmp: Path) -> tuple[Path, Path, Path]:
    exports_dir = tmp / "exports"
    ep_dir = exports_dir / "s1e02-panama-canal"
    ep_dir.mkdir(parents=True, exist_ok=True)
    for fname in (
        "s1e02-panama-canal-1080p.mp4",
        "s1e02-panama-canal.srt",
        "thumbnail-16x9.jpg",
        "short01-gravity-locks-9x16.mp4",
        "short02-mule-locomotives-9x16.mp4",
    ):
        (ep_dir / fname).write_bytes(b"fixture-media-bytes")
    (ep_dir / "youtube-package.md").write_text(SAMPLE_FB_PACKAGE_MD, encoding="utf-8")

    sched_path = tmp / "schedule.json"
    sched_path.write_text(
        json.dumps(
            {
                "channel": {"id": "UCzLFJDQ5Dj5JI7cGbm5NWwQ", "name": "Folded Systems"},
                "episodes": [
                    {
                        "id": "s1e02-panama-canal",
                        "series_id": "s1",
                        "playlist_name": "Series 1: Hydraulic Wonders",
                        "episode_index": 2,
                        "publish_main": {"vn_local": "2026-12-15T23:00:00+07:00"},
                        "publish_short01": {"vn_local": "2026-12-16T23:30:00+07:00"},
                        "publish_short02": {"vn_local": "2026-12-17T23:30:00+07:00"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return exports_dir, sched_path, tmp / "facebook_schedule.json"


class TestUploadFacebookOffline(unittest.TestCase):
    def test_build_facebook_job_and_dedup_hashtags(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            exports_dir, sched_path, _ = _make_episode_tree(Path(td))
            main_job = upload_facebook.build_facebook_job(
                "s1e02-panama-canal",
                "main",
                exports_dir=exports_dir,
                schedule_path=sched_path,
            )
            self.assertEqual(main_job.media_kind, "video_16x9")
            self.assertEqual(main_job.schedule_at, "2026-12-15T23:00:00+07:00")
            self.assertIn("https://www.youtube.com/channel/UCzLFJDQ5Dj5JI7cGbm5NWwQ", main_job.description)
            self.assertEqual(main_job.tags, ["panama canal", "gatun lake", "gravity hydraulics", "folded systems"])

            s1_job = upload_facebook.build_facebook_job(
                "s1e02-panama-canal",
                "short01",
                exports_dir=exports_dir,
                schedule_path=sched_path,
            )
            self.assertEqual(s1_job.media_kind, "reel_9x16")
            self.assertEqual(s1_job.title, "How the Panama Canal Lifts Ships 26m With Zero Pumps")
            self.assertNotIn("Related Video", s1_job.description)
            self.assertNotIn("#Shorts", s1_job.description)
            # Ensure #FoldedSystems appears only once (no duplicate hashtag).
            self.assertEqual(s1_job.description.casefold().count("#foldedsystems"), 1)
            self.assertIn("#Reels", s1_job.description)

            s2_job = upload_facebook.build_facebook_job(
                "s1e02-panama-canal",
                "short02",
                exports_dir=exports_dir,
                schedule_path=sched_path,
            )
            self.assertIn("60 cm of stone clearance", s2_job.description)
            self.assertEqual(s2_job.schedule_at, "2026-12-17T23:30:00+07:00")

    def test_forbidden_episode_and_page_guard(self) -> None:
        with self.assertRaises(upload_facebook.ForbiddenEpisodeError):
            upload_facebook.build_facebook_job("ep01-carcassonne", "main")

        with tempfile.TemporaryDirectory() as td:
            exports_dir, sched_path, _ = _make_episode_tree(Path(td))
            job = upload_facebook.build_facebook_job(
                "s1e02-panama-canal",
                "main",
                exports_dir=exports_dir,
                schedule_path=sched_path,
            )
            job.target_page_name = "Paper Cities & Battles"
            with self.assertRaises(upload_facebook.PageGuardError):
                upload_facebook.validate_facebook_job(job)

    def test_date_time_inference_and_horizon_helper(self) -> None:
        ref = datetime(2026, 12, 8, 23, 0, tzinfo=TZ_VN)
        target = datetime(2026, 12, 10, 23, 0, tzinfo=TZ_VN)

        # Unpadded D/M/YYYY prefill seen in Meta Business Suite screenshot ("9/12/2026")
        self.assertEqual(upload_facebook.infer_date_format("9/12/2026", reference_now=ref), ("DMY", "/"))
        self.assertEqual(upload_facebook.format_date_for_input(target, "9/12/2026", reference_now=ref), "10/12/2026")

        # Zero-padded US M/D/YYYY prefill ("12/09/2026")
        self.assertEqual(upload_facebook.infer_date_format("12/09/2026", reference_now=ref), ("MDY", "/"))
        self.assertEqual(upload_facebook.format_date_for_input(target, "12/09/2026", reference_now=ref), "12/10/2026")

        # 24h vs 12h time inference
        self.assertEqual(upload_facebook.format_time_for_input(target, "01:04"), "23:00")
        self.assertEqual(upload_facebook.format_time_for_input(target, "11:04 PM"), "11:00 PM")

        # Earliest schedulable date calculation for 29-day window
        far_target = datetime(2027, 1, 9, 22, 0, tzinfo=TZ_VN)
        self.assertEqual(upload_facebook.compute_earliest_schedulable_on(far_target), "2026-12-11")

        # Multi-locale schedule date confirmation
        self.assertTrue(upload_facebook.matches_facebook_schedule_date("10/12/2026", target))
        self.assertTrue(upload_facebook.matches_facebook_schedule_date("10 Tháng 12, 2026", target))
        self.assertTrue(upload_facebook.matches_facebook_schedule_date("Dec 10, 2026", target))
        self.assertFalse(upload_facebook.matches_facebook_schedule_date("15/12/2026", target))

    def test_chrome_launch_args_visible_vs_hidden(self) -> None:
        vis_args = upload_facebook.build_chrome_launch_args(Path(r"d:\papercraft\.profiles\life"), 9225, visible=True)
        hid_args = upload_facebook.build_chrome_launch_args(Path(r"d:\papercraft\.profiles\life"), 9225, visible=False)
        unmuted_args = upload_facebook.build_chrome_launch_args(
            Path(r"d:\papercraft\.profiles\life"),
            9225,
            visible=False,
            mute_audio=False,
        )
        self.assertIn("--start-maximized", vis_args)
        self.assertIn("--window-position=0,0", vis_args)
        self.assertNotIn("--start-minimized", vis_args)
        self.assertNotIn("--start-maximized", hid_args)
        self.assertIn("--disable-blink-features=AutomationControlled", hid_args)
        self.assertIn("--disable-background-timer-throttling", hid_args)
        self.assertIn("--mute-audio", vis_args)
        self.assertIn("--mute-audio", hid_args)
        self.assertNotIn("--mute-audio", unmuted_args)

    def test_schedule_file_init_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            exports_dir, yt_sched, fb_sched = _make_episode_tree(Path(td))
            upload_facebook.ensure_facebook_schedule_file(fb_sched, yt_sched, exports_dir)
            upload_facebook.record_facebook_asset_result(
                fb_sched,
                "s1e02-panama-canal",
                "main",
                {"status": "scheduled", "scheduled_at": "2026-12-15T23:00:00+07:00"},
            )
            pending = upload_facebook.collect_pending_jobs(
                exports_dir=exports_dir,
                yt_schedule_path=yt_sched,
                fb_schedule_path=fb_sched,
            )
            self.assertEqual([j.asset for j in pending], ["short01", "short02"])

    def test_cdp_set_input_files_mock_for_large_video(self) -> None:
        calls: list[tuple[str, dict]] = []

        class _FakeCDP:
            async def send(self, method: str, params=None):
                calls.append((method, params or {}))
                if method == "Runtime.evaluate":
                    return {"result": {"objectId": "obj-1"}}
                if method == "DOM.describeNode":
                    return {"node": {"backendNodeId": 99}}
                return {}

            async def detach(self):
                calls.append(("detach", {}))

        class _FakeCtx:
            async def new_cdp_session(self, _page):
                return _FakeCDP()

        class _FakePage:
            context = _FakeCtx()

        with tempfile.TemporaryDirectory() as td:
            vid = Path(td) / "big-video.mp4"
            vid.write_bytes(b"123")
            ok = asyncio.run(
                upload_facebook._set_input_files_cdp_async(_FakePage(), ("input[type='file']",), vid)
            )
            self.assertTrue(ok)
            set_call = next(p for m, p in calls if m == "DOM.setFileInputFiles")
            self.assertEqual(set_call["backendNodeId"], 99)
            self.assertEqual(set_call["files"], [str(vid.resolve())])

    def test_verify_active_page_guard_full_body_and_hydration_retry(self) -> None:
        class _HydratingPage:
            def __init__(self, snapshots: list[str]) -> None:
                self.url = "https://business.facebook.com/latest/composer?asset_id=1484190744782083"
                self._snapshots = snapshots
                self._body_calls = 0

            async def evaluate(self, script: str):
                if "document.body.innerText" in script:
                    idx = min(self._body_calls, len(self._snapshots) - 1)
                    self._body_calls += 1
                    return self._snapshots[idx]
                return ""

            async def wait_for_timeout(self, _ms: int) -> None:
                return None

            async def screenshot(self, **_kwargs) -> None:
                return None

        long_prefix = "sidebar navigation text " * 120  # > 2400 chars
        assert len(long_prefix) > 2000

        # 1. Target page name appears past char 2000 in body text
        page_long = _HydratingPage([f"{long_prefix}\nPost to\nFolded Systems\nMedia"])
        res_long = asyncio.run(
            upload_facebook._verify_active_page_guard(page_long, timeout_s=1.0)
        )
        self.assertEqual(res_long["page_name"], "Folded Systems")

        # 2. Target page name hydrates on second poll attempt
        page_retry = _HydratingPage([
            "Loading Meta Business Suite...",
            "Create post\nPost to\nFolded Systems",
        ])
        res_retry = asyncio.run(
            upload_facebook._verify_active_page_guard(page_retry, timeout_s=2.0)
        )
        self.assertEqual(res_retry["asset_id"], "1484190744782083")
        self.assertGreaterEqual(page_retry._body_calls, 2)

    def test_attach_main_video_direct_file_chooser(self) -> None:
        calls: list[tuple[str, dict]] = []

        class _FakeCDP:
            def __init__(self) -> None:
                self._cb = None

            def on(self, event: str, cb) -> None:
                if event == "Page.fileChooserOpened":
                    self._cb = cb

            async def send(self, method: str, params=None):
                calls.append((method, params or {}))
                if method == "Runtime.evaluate":
                    return {"result": {}}
                return {}

            async def detach(self) -> None:
                return None

            def emit_chooser(self, backend_node_id: int = 59) -> None:
                if self._cb:
                    self._cb({"backendNodeId": backend_node_id})

        class _FakeCtx:
            def __init__(self) -> None:
                self.cdp = _FakeCDP()

            async def new_cdp_session(self, _page):
                return self.cdp

        class _FakeLocator:
            def __init__(self, on_click=None) -> None:
                self._on_click = on_click
                self.first = self

            async def count(self) -> int:
                return 1 if self._on_click else 0

            async def is_visible(self, **_kwargs) -> bool:
                return bool(self._on_click)

            async def click(self, **_kwargs) -> None:
                if self._on_click:
                    self._on_click()

            def filter(self, **_kwargs):
                return self

        class _FakePage:
            def __init__(self) -> None:
                self.context = _FakeCtx()

            def get_by_role(self, role: str, **_kwargs):
                if role == "button":
                    return _FakeLocator(lambda: self.context.cdp.emit_chooser(59))
                return _FakeLocator(None)

            def locator(self, _sel: str):
                return _FakeLocator(None)

            def get_by_text(self, _pat):
                return _FakeLocator(None)

        with tempfile.TemporaryDirectory() as td:
            vid = Path(td) / "main-1080p.mp4"
            vid.write_bytes(b"mp4bytes")
            ok = asyncio.run(
                upload_facebook._try_attach_video_once(_FakePage(), vid, is_reel=False)
            )
            self.assertTrue(ok)
            set_call = next(p for m, p in calls if m == "DOM.setFileInputFiles")
            self.assertEqual(set_call["backendNodeId"], 59)
            self.assertEqual(set_call["files"], [str(vid.resolve())])

    def test_set_date_and_time_skips_switch_checkbox(self) -> None:
        class _FakeElement:
            def __init__(self, initial: str = "", visible: bool = True, is_switch: bool = False) -> None:
                self.value = initial
                self._visible = visible
                self.is_switch = is_switch
                self.clicked = 0

            @property
            def first(self):
                return self

            async def count(self) -> int:
                return 1

            def nth(self, _idx: int):
                return self

            async def is_visible(self, **_kwargs) -> bool:
                return self._visible

            async def scroll_into_view_if_needed(self, **_kwargs) -> None:
                return None

            async def click(self, **_kwargs) -> None:
                self.clicked += 1
                if self.is_switch:
                    raise AssertionError("Must not click switch checkbox as date/time input")

            async def input_value(self, **_kwargs) -> str:
                return self.value

            async def evaluate(self, _js: str, arg=None):
                if arg is not None:
                    self.value = str(arg)
                return self.value

        switch_el = _FakeElement(initial="true", is_switch=True)
        date_el = _FakeElement(initial="9/12/2026")
        hour_el = _FakeElement(initial="")
        min_el = _FakeElement(initial="")

        class _FakeKeyboard:
            def __init__(self, page) -> None:
                self._page = page

            async def press(self, key: str) -> None:
                if key == "Backspace" and self._page.focused is not None:
                    self._page.focused.value = ""

            async def type(self, text: str, **_kwargs) -> None:
                if self._page.focused is not None:
                    self._page.focused.value = text

        class _FakePage:
            def __init__(self) -> None:
                self.focused = None
                self.keyboard = _FakeKeyboard(self)

            def locator(self, sel: str):
                if ":not([type='checkbox'])" not in sel and "aria-label*='Date'" in sel:
                    return switch_el
                if "placeholder*='dd/'" in sel:
                    self.focused = date_el
                    return date_el
                if "Hour" in sel:
                    self.focused = hour_el
                    return hour_el
                if "Minute" in sel:
                    self.focused = min_el
                    return min_el
                if "Meridiem" in sel:
                    return _FakeElement(visible=False)
                return _FakeElement(visible=False)

            async def evaluate(self, script: str):
                if "document.body.innerText" in script:
                    return "Create post\nSet date and time"
                return ""

            async def wait_for_timeout(self, _ms: int) -> None:
                return None

        res = asyncio.run(
            upload_facebook._set_date_and_time_inputs(
                _FakePage(), datetime(2026, 12, 10, 23, 0, tzinfo=TZ_VN)
            )
        )
        self.assertEqual(switch_el.clicked, 0)
        self.assertEqual(res["applied_date"], "10/12/2026")
        self.assertEqual(res["applied_time"], "23:00")

    def test_pick_date_from_calendar_popup_next_month_and_disabled(self) -> None:
        class _FakeCalBtn:
            def __init__(self, aria: str, *, disabled: bool = False, on_click=None) -> None:
                self._aria = aria
                self._disabled = disabled
                self._on_click = on_click
                self.clicked = 0

            async def is_visible(self, **_kwargs) -> bool:
                return True

            async def get_attribute(self, name: str):
                if name == "aria-label":
                    return self._aria
                if name == "aria-disabled":
                    return "true" if self._disabled else "false"
                return None

            async def click(self, **_kwargs) -> None:
                self.clicked += 1
                if self._on_click:
                    self._on_click()

        class _FakeGroup:
            def __init__(self, items) -> None:
                self._items = items

            async def count(self) -> int:
                return len(self._items)

            def nth(self, idx: int):
                return self._items[idx]

        class _FakeDateInput:
            async def scroll_into_view_if_needed(self, **_kwargs) -> None:
                return None

            async def click(self, **_kwargs) -> None:
                return None

        class _FakeCalPage:
            def __init__(self, *, disable_jan3: bool = False) -> None:
                self.month_idx = 0
                self.jan3 = _FakeCalBtn("Sunday, 3 January 2027", disabled=disable_jan3)
                self.dec17 = _FakeCalBtn("Thursday, 17 December 2026")
                self.next_btn = _FakeCalBtn("Next month", on_click=self._advance)

            def _advance(self) -> None:
                self.month_idx += 1

            def locator(self, sel: str):
                if "Next month" in sel:
                    return _FakeGroup([self.next_btn])
                if self.month_idx == 0:
                    return _FakeGroup([self.dec17])
                return _FakeGroup([self.jan3])

            async def wait_for_timeout(self, _ms: int) -> None:
                return None

        page_ok = _FakeCalPage(disable_jan3=False)
        picked = asyncio.run(
            upload_facebook._pick_date_from_calendar_popup(
                page_ok, _FakeDateInput(), datetime(2027, 1, 3, 23, 30, tzinfo=TZ_VN)
            )
        )
        self.assertTrue(picked)
        self.assertEqual(page_ok.next_btn.clicked, 1)
        self.assertEqual(page_ok.jan3.clicked, 1)

        page_dis = _FakeCalPage(disable_jan3=True)
        with self.assertRaises(upload_facebook.ScheduleHorizonExceededError):
            asyncio.run(
                upload_facebook._pick_date_from_calendar_popup(
                    page_dis, _FakeDateInput(), datetime(2027, 1, 3, 23, 30, tzinfo=TZ_VN)
                )
            )

    def test_upload_activity_text_regex_ignores_description_prose(self) -> None:
        pat = upload_facebook._UPLOAD_ACTIVITY_TEXT_RE
        self.assertIsNone(pat.search("Recycling 60% inside Neo-Panamax triple stepped water-saving basins."))
        self.assertIsNotNone(pat.search("Uploading media"))
        self.assertIsNotNone(pat.search("Processing..."))
        self.assertIsNotNone(pat.search("Uploading 42%"))

    def test_incremental_sync_adds_new_episodes_preserving_deleted_and_partial_exports(self) -> None:
        def _write_pkg_and_media(
            exports_dir: Path,
            ep_id: str,
            main_title: str,
            *,
            create_assets: tuple[str, ...] = ("main", "short01", "short02"),
        ) -> None:
            ep_dir = exports_dir / ep_id
            ep_dir.mkdir(parents=True, exist_ok=True)
            if "main" in create_assets:
                (ep_dir / f"{ep_id}-1080p.mp4").write_bytes(b"main-mp4")
                (ep_dir / f"{ep_id}.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")
                (ep_dir / "thumbnail-16x9.jpg").write_bytes(b"jpg-bytes")
            if "short01" in create_assets:
                (ep_dir / f"short01-{ep_id}-9x16.mp4").write_bytes(b"s1-mp4")
            if "short02" in create_assets:
                (ep_dir / f"short02-{ep_id}-9x16.mp4").write_bytes(b"s2-mp4")
            pkg_text = f"""# YouTube Publishing Package: *Folded Systems* ({ep_id})

- **16:9 Master (`1920x1080 / 24fps`):** `output/{ep_id}-1080p.mp4`
- **Subtitles:** `output/{ep_id}.srt`
- **Thumbnail:** `output/thumbnail-16x9.jpg`

## 1. High-CTR English Title Options (< 65 chars)

1. **{main_title}** *(50 chars)*

## 2. SEO Documentary Description (Copy-Paste Ready)

```text
Documentary description for {ep_id}.

#FoldedSystems
```

## 4. English Tags / Keywords

`engineering,folded systems,{ep_id}`

## 6. YouTube Shorts Subscriber Funnel Checklist

1. **Short 01 (`output/short01-{ep_id}-9x16.mp4` — 40.0s):**
   - **Title:** `{main_title} Short 1 #shorts`
   - **Description:** `Short 1 clip for {ep_id}. Watch the full documentary in Related Video. #FoldedSystems #Shorts`
2. **Short 02 (`output/short02-{ep_id}-9x16.mp4` — 40.0s):**
   - **Title:** `{main_title} Short 2 #shorts`
   - **Caption:** `Short 2 clip for {ep_id}.`

## 7. Policy & Compliance Pre-Flight (Checked)

- [x] **Audience Setting:** Explicitly mark **"No, it's not 'Made for Kids'"**
"""
            (ep_dir / "youtube-package.md").write_text(pkg_text, encoding="utf-8")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exports_dir = root / "exports"
            yt_sched_path = root / "schedule.json"
            fb_sched_path = root / "facebook_schedule.json"

            # s1e01 folder is completely DELETED from exports/ (already scheduled & cleaned)
            # s2e01 has ONLY short02 + youtube-package.md on disk (main & short01 deleted after upload)
            _write_pkg_and_media(
                exports_dir,
                "s2e01-tokyo-rail-hub",
                "How Tokyo's Rail Hub Moves 3.5M People",
                create_assets=("short02",),
            )
            # Newly exported episodes s2e03, s2e04, s2e05 (plus forbidden ep01-carcassonne)
            _write_pkg_and_media(
                exports_dir,
                "s2e03-us-interstate-interchange",
                "How America's 4-Level Highway Interchanges Prevent Gridlock",
            )
            _write_pkg_and_media(
                exports_dir,
                "s2e04-alpine-base-tunnel",
                "How Engineers Carve High-Speed Rail Tunnels Under the Alps",
            )
            _write_pkg_and_media(
                exports_dir,
                "s2e05-london-underground",
                "How the London Underground Keeps 5 Million Daily Riders Moving",
            )
            _write_pkg_and_media(
                exports_dir,
                "ep01-carcassonne",
                "Forbidden Local Episode",
            )

            yt_sched_path.write_text(
                json.dumps(
                    {
                        "channel": {"id": "UCzLFJDQ5Dj5JI7cGbm5NWwQ", "name": "Folded Systems"},
                        "episodes": [
                            {
                                "id": "ep01-carcassonne",
                                "series_id": "s0",
                                "playlist_name": "Local",
                                "episode_index": 0,
                                "publish_main": {"vn_local": "2026-12-09T23:00:00+07:00"},
                                "publish_short01": {"vn_local": "2026-12-09T23:30:00+07:00"},
                                "publish_short02": {"vn_local": "2026-12-09T23:45:00+07:00"},
                            },
                            {
                                "id": "s1e01-roman-aqueduct",
                                "series_id": "s1",
                                "playlist_name": "Series 1: Hydraulic Wonders",
                                "episode_index": 1,
                                "publish_main": {"vn_local": "2026-12-10T23:00:00+07:00"},
                                "publish_short01": {"vn_local": "2026-12-11T23:30:00+07:00"},
                                "publish_short02": {"vn_local": "2026-12-13T23:30:00+07:00"},
                            },
                            {
                                "id": "s2e01-tokyo-rail-hub",
                                "series_id": "s2",
                                "playlist_name": "Series 2: Global Arteries",
                                "episode_index": 7,
                                "publish_main": {"vn_local": "2027-01-05T23:00:00+07:00"},
                                "publish_short01": {"vn_local": "2027-01-06T23:30:00+07:00"},
                                "publish_short02": {"vn_local": "2027-01-07T23:30:00+07:00"},
                            },
                            {
                                "id": "s2e03-us-interstate-interchange",
                                "series_id": "s2",
                                "playlist_name": "Series 2: Global Arteries",
                                "episode_index": 9,
                                "publish_main": {"vn_local": "2027-01-12T23:00:00+07:00"},
                                "publish_short01": {"vn_local": "2027-01-13T23:30:00+07:00"},
                                "publish_short02": {"vn_local": "2027-01-14T23:30:00+07:00"},
                            },
                            {
                                "id": "s2e04-alpine-base-tunnel",
                                "series_id": "s2",
                                "playlist_name": "Series 2: Global Arteries",
                                "episode_index": 10,
                                "publish_main": {"vn_local": "2027-01-16T22:00:00+07:00"},
                                "publish_short01": {"vn_local": "2027-01-17T23:30:00+07:00"},
                                "publish_short02": {"vn_local": "2027-01-18T23:30:00+07:00"},
                            },
                            {
                                "id": "s2e05-london-underground",
                                "series_id": "s2",
                                "playlist_name": "Series 2: Global Arteries",
                                "episode_index": 11,
                                "publish_main": {"vn_local": "2027-01-19T23:00:00+07:00"},
                                "publish_short01": {"vn_local": "2027-01-20T23:30:00+07:00"},
                                "publish_short02": {"vn_local": "2027-01-21T23:30:00+07:00"},
                            },
                            {
                                "id": "s2e06-atlanta-mega-airport",
                                "series_id": "s2",
                                "playlist_name": "Series 2: Global Arteries",
                                "episode_index": 12,
                                "publish_main": {"vn_local": "2027-01-23T22:00:00+07:00"},
                                "publish_short01": {"vn_local": "2027-01-24T23:30:00+07:00"},
                                "publish_short02": {"vn_local": "2027-01-25T23:30:00+07:00"},
                            },
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            existing_fb = {
                "page": {
                    "name": "Folded Systems",
                    "asset_id": "1484190744782083",
                    "bio": "Custom preserved bio",
                    "branding_verified": {"avatar": True, "banner": True},
                },
                "excluded_episodes": ["ep01-carcassonne"],
                "episodes": [
                    {
                        "id": "s1e01-roman-aqueduct",
                        "series_id": "s1",
                        "playlist_name": "Series 1: Hydraulic Wonders",
                        "episode_index": 1,
                        "assets": {
                            "main": {
                                "type": "video_16x9",
                                "title": "How Roman Aqueducts Moved Millions of Liters With Zero Pumps",
                                "filename": "s1e01-roman-aqueduct-1080p.mp4",
                                "target_publish": {"vn_local": "2026-12-10T23:00:00+07:00"},
                                "status": "scheduled",
                                "scheduled_at": "2026-12-10T23:00:00+07:00",
                                "notes": None,
                                "screenshot": "D:\\papercraft\\.upload-debug\\s1e01-main.png",
                            },
                            "short01": {
                                "type": "reel_9x16",
                                "title": "Slope Short",
                                "filename": "short01.mp4",
                                "target_publish": {"vn_local": "2026-12-11T23:30:00+07:00"},
                                "status": "scheduled",
                                "scheduled_at": "2026-12-11T23:30:00+07:00",
                                "notes": None,
                            },
                            "short02": {
                                "type": "reel_9x16",
                                "title": "Basin Short",
                                "filename": "short02.mp4",
                                "target_publish": {"vn_local": "2026-12-13T23:30:00+07:00"},
                                "status": "scheduled",
                                "scheduled_at": "2026-12-13T23:30:00+07:00",
                                "notes": None,
                            },
                        },
                    },
                    {
                        "id": "s2e01-tokyo-rail-hub",
                        "series_id": "s2",
                        "playlist_name": "Series 2: Global Arteries",
                        "episode_index": 7,
                        "assets": {
                            "main": {
                                "type": "video_16x9",
                                "title": "Tokyo Main",
                                "filename": "s2e01-tokyo-rail-hub-1080p.mp4",
                                "target_publish": {"vn_local": "2027-01-05T23:00:00+07:00"},
                                "status": "scheduled",
                                "scheduled_at": "2027-01-05T23:00:00+07:00",
                                "notes": None,
                            },
                            "short01": {
                                "type": "reel_9x16",
                                "title": "Tokyo Short 1",
                                "filename": "short01.mp4",
                                "target_publish": {"vn_local": "2027-01-06T23:30:00+07:00"},
                                "status": "scheduled",
                                "scheduled_at": "2027-01-06T23:30:00+07:00",
                                "notes": None,
                            },
                            "short02": {
                                "type": "reel_9x16",
                                "title": "Tokyo Short 2",
                                "filename": "short02-s2e01-tokyo-rail-hub-9x16.mp4",
                                "target_publish": {"vn_local": "2027-01-07T23:30:00+07:00"},
                                "status": "deferred_horizon",
                                "scheduled_at": None,
                                "notes": "Previously deferred",
                                "earliest_schedulable_on": "2026-12-09",
                            },
                        },
                    },
                ],
            }
            fb_sched_path.write_text(json.dumps(existing_fb, indent=2), encoding="utf-8")

            synced = upload_facebook.ensure_facebook_schedule_file(
                fb_sched_path, yt_sched_path, exports_dir
            )

            # Page branding metadata & excluded_episodes preserved untouched
            self.assertEqual(synced["page"]["bio"], "Custom preserved bio")
            self.assertEqual(synced["page"]["branding_verified"], {"avatar": True, "banner": True})
            self.assertEqual(synced["excluded_episodes"], ["ep01-carcassonne"])

            # Episodes in exact schedule order; s2e06 (not exported) & ep01-carcassonne (forbidden) skipped
            ep_ids = [ep["id"] for ep in synced["episodes"]]
            self.assertEqual(
                ep_ids,
                [
                    "s1e01-roman-aqueduct",
                    "s2e01-tokyo-rail-hub",
                    "s2e03-us-interstate-interchange",
                    "s2e04-alpine-base-tunnel",
                    "s2e05-london-underground",
                ],
            )

            # Existing scheduled s1e01 & partial-cleaned s2e01 preserved untouched
            s1e01 = synced["episodes"][0]
            self.assertEqual(s1e01["assets"]["main"]["status"], "scheduled")
            self.assertEqual(s1e01["assets"]["main"]["screenshot"], "D:\\papercraft\\.upload-debug\\s1e01-main.png")
            s2e01 = synced["episodes"][1]
            self.assertEqual(s2e01["assets"]["main"]["status"], "scheduled")
            self.assertEqual(s2e01["assets"]["short01"]["status"], "scheduled")
            self.assertEqual(s2e01["assets"]["short02"]["status"], "deferred_horizon")
            self.assertEqual(s2e01["assets"]["short02"]["earliest_schedulable_on"], "2026-12-09")

            # Newly synced s2e03..s2e05 initialized cleanly as pending
            s2e03 = synced["episodes"][2]
            self.assertEqual(s2e03["assets"]["main"]["status"], "pending")
            self.assertEqual(s2e03["assets"]["main"]["type"], "video_16x9")
            self.assertEqual(s2e03["assets"]["short01"]["type"], "reel_9x16")
            self.assertEqual(s2e03["assets"]["short02"]["target_publish"]["vn_local"], "2027-01-14T23:30:00+07:00")

            # Second sync with no changes must NOT rewrite the file
            with mock.patch.object(upload_facebook, "atomic_write_json") as write_mock:
                upload_facebook.ensure_facebook_schedule_file(
                    fb_sched_path, yt_sched_path, exports_dir
                )
                write_mock.assert_not_called()

            # collect_pending_jobs skips scheduled s1e01 & s2e01/main,short01 without touching deleted files
            pending = upload_facebook.collect_pending_jobs(
                exports_dir=exports_dir,
                yt_schedule_path=yt_sched_path,
                fb_schedule_path=fb_sched_path,
            )
            self.assertEqual(
                [(j.episode_id, j.asset) for j in pending],
                [
                    ("s2e01-tokyo-rail-hub", "short02"),
                    ("s2e03-us-interstate-interchange", "main"),
                    ("s2e03-us-interstate-interchange", "short01"),
                    ("s2e03-us-interstate-interchange", "short02"),
                    ("s2e04-alpine-base-tunnel", "main"),
                    ("s2e04-alpine-base-tunnel", "short01"),
                    ("s2e04-alpine-base-tunnel", "short02"),
                    ("s2e05-london-underground", "main"),
                    ("s2e05-london-underground", "short01"),
                    ("s2e05-london-underground", "short02"),
                ],
            )

            # Explicit forbidden episode in collect_pending_jobs fails fast
            with self.assertRaises(upload_facebook.ForbiddenEpisodeError):
                upload_facebook.collect_pending_jobs(
                    episode_ids=["ep01-carcassonne"],
                    exports_dir=exports_dir,
                    yt_schedule_path=yt_sched_path,
                    fb_schedule_path=fb_sched_path,
                )

    def test_incremental_sync_backfills_missing_asset_and_fails_fast_on_bad_package(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exports_dir, yt_sched, fb_sched = _make_episode_tree(root)

            # Simulate existing episode where main & short01 are scheduled (and deleted from disk),
            # while short02 was missing from facebook_schedule.json and still exists on disk.
            ep_dir = exports_dir / "s1e02-panama-canal"
            (ep_dir / "s1e02-panama-canal-1080p.mp4").unlink()
            (ep_dir / "short01-gravity-locks-9x16.mp4").unlink()

            fb_sched.write_text(
                json.dumps(
                    {
                        "page": {"name": "Folded Systems"},
                        "excluded_episodes": ["ep01-carcassonne"],
                        "episodes": [
                            {
                                "id": "s1e02-panama-canal",
                                "series_id": "s1",
                                "playlist_name": "Series 1: Hydraulic Wonders",
                                "episode_index": 2,
                                "assets": {
                                    "main": {
                                        "type": "video_16x9",
                                        "title": "Main",
                                        "filename": "s1e02-panama-canal-1080p.mp4",
                                        "target_publish": {"vn_local": "2026-12-15T23:00:00+07:00"},
                                        "status": "scheduled",
                                        "scheduled_at": "2026-12-15T23:00:00+07:00",
                                        "notes": None,
                                    },
                                    "short01": {
                                        "type": "reel_9x16",
                                        "title": "Short 1",
                                        "filename": "short01-gravity-locks-9x16.mp4",
                                        "target_publish": {"vn_local": "2026-12-16T23:30:00+07:00"},
                                        "status": "scheduled",
                                        "scheduled_at": "2026-12-16T23:30:00+07:00",
                                        "notes": None,
                                    },
                                },
                            }
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            synced = upload_facebook.ensure_facebook_schedule_file(fb_sched, yt_sched, exports_dir)
            assets = synced["episodes"][0]["assets"]
            self.assertEqual(list(assets.keys()), ["main", "short01", "short02"])
            self.assertEqual(assets["main"]["status"], "scheduled")
            self.assertEqual(assets["short01"]["status"], "scheduled")
            self.assertEqual(assets["short02"]["status"], "pending")
            self.assertEqual(assets["short02"]["filename"], "short02-mule-locomotives-9x16.mp4")

            # Adding a newly exported episode with missing MP4 must fail fast without corrupting fb_sched
            before_bytes = fb_sched.read_text(encoding="utf-8")
            yt_data = json.loads(yt_sched.read_text(encoding="utf-8"))
            yt_data["episodes"].append(
                {
                    "id": "s2e03-broken-export",
                    "series_id": "s2",
                    "playlist_name": "Series 2: Global Arteries",
                    "episode_index": 9,
                    "publish_main": {"vn_local": "2027-01-12T23:00:00+07:00"},
                    "publish_short01": {"vn_local": "2027-01-13T23:30:00+07:00"},
                    "publish_short02": {"vn_local": "2027-01-14T23:30:00+07:00"},
                }
            )
            yt_sched.write_text(json.dumps(yt_data, indent=2), encoding="utf-8")
            broken_dir = exports_dir / "s2e03-broken-export"
            broken_dir.mkdir(parents=True, exist_ok=True)
            (broken_dir / "youtube-package.md").write_text(SAMPLE_FB_PACKAGE_MD, encoding="utf-8")

            with self.assertRaises(FileNotFoundError):
                upload_facebook.ensure_facebook_schedule_file(fb_sched, yt_sched, exports_dir)
            self.assertEqual(fb_sched.read_text(encoding="utf-8"), before_bytes)

    def test_horizon_precheck_defers_without_launching_chrome(self) -> None:
        ref_now = datetime(2026, 12, 12, 2, 0, tzinfo=TZ_VN)

        # Boundary checks: day 29 (2027-01-10) is eligible; day 30 (2027-01-11) is deferred
        self.assertIsNone(
            upload_facebook.evaluate_schedule_horizon("2027-01-10T23:30:00+07:00", now_vn=ref_now)
        )
        day30 = upload_facebook.evaluate_schedule_horizon("2027-01-11T23:30:00+07:00", now_vn=ref_now)
        self.assertIsNotNone(day30)
        assert day30 is not None
        self.assertEqual(day30["status"], "deferred_horizon")
        self.assertEqual(day30["earliest_schedulable_on"], "2026-12-13")
        self.assertIsNone(day30["scheduled_at"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exports_dir = root / "exports"
            yt_sched = root / "schedule.json"
            fb_sched = root / "facebook_schedule.json"

            far_episodes = [
                (
                    "s2e03-us-interstate-interchange",
                    9,
                    "2027-01-12T23:00:00+07:00",
                    "2027-01-13T23:30:00+07:00",
                    "2027-01-14T23:30:00+07:00",
                ),
                (
                    "s2e04-alpine-base-tunnel",
                    10,
                    "2027-01-16T22:00:00+07:00",
                    "2027-01-17T23:30:00+07:00",
                    "2027-01-18T23:30:00+07:00",
                ),
                (
                    "s2e05-london-underground",
                    11,
                    "2027-01-19T23:00:00+07:00",
                    "2027-01-20T23:30:00+07:00",
                    "2027-01-21T23:30:00+07:00",
                ),
            ]
            yt_eps = []
            for ep_id, idx, t_main, t_s1, t_s2 in far_episodes:
                ep_dir = exports_dir / ep_id
                ep_dir.mkdir(parents=True, exist_ok=True)
                for fname in (
                    "s1e02-panama-canal-1080p.mp4",
                    "s1e02-panama-canal.srt",
                    "thumbnail-16x9.jpg",
                    "short01-gravity-locks-9x16.mp4",
                    "short02-mule-locomotives-9x16.mp4",
                ):
                    (ep_dir / fname).write_bytes(b"fixture-media-bytes")
                (ep_dir / "youtube-package.md").write_text(SAMPLE_FB_PACKAGE_MD, encoding="utf-8")
                yt_eps.append(
                    {
                        "id": ep_id,
                        "series_id": "s2",
                        "playlist_name": "Series 2: Global Arteries",
                        "episode_index": idx,
                        "publish_main": {"vn_local": t_main},
                        "publish_short01": {"vn_local": t_s1},
                        "publish_short02": {"vn_local": t_s2},
                    }
                )
            yt_sched.write_text(
                json.dumps({"channel": {"id": "UCzLFJDQ5Dj5JI7cGbm5NWwQ"}, "episodes": yt_eps}, indent=2),
                encoding="utf-8",
            )

            jobs = upload_facebook.collect_pending_jobs(
                episode_ids=[e[0] for e in far_episodes],
                exports_dir=exports_dir,
                yt_schedule_path=yt_sched,
                fb_schedule_path=fb_sched,
            )
            self.assertEqual(len(jobs), 9)

            with mock.patch.object(upload_facebook, "launch_managed_chrome") as chrome_mock:
                results = asyncio.run(
                    upload_facebook.run_jobs_concurrent_async(
                        jobs,
                        profile_dir=root / "profile",
                        port=9225,
                        fb_schedule_path=fb_sched,
                        yt_schedule_path=yt_sched,
                        exports_dir=exports_dir,
                        reference_now=ref_now,
                    )
                )
                chrome_mock.assert_not_called()

            self.assertEqual(len(results), 9)
            expected_earliest = {
                ("s2e03-us-interstate-interchange", "main"): "2026-12-14",
                ("s2e03-us-interstate-interchange", "short01"): "2026-12-15",
                ("s2e03-us-interstate-interchange", "short02"): "2026-12-16",
                ("s2e04-alpine-base-tunnel", "main"): "2026-12-18",
                ("s2e04-alpine-base-tunnel", "short01"): "2026-12-19",
                ("s2e04-alpine-base-tunnel", "short02"): "2026-12-20",
                ("s2e05-london-underground", "main"): "2026-12-21",
                ("s2e05-london-underground", "short01"): "2026-12-22",
                ("s2e05-london-underground", "short02"): "2026-12-23",
            }
            for item in results:
                key = (item["episode_id"], item["asset"])
                self.assertEqual(item["status"], "deferred_horizon")
                self.assertEqual(item["earliest_schedulable_on"], expected_earliest[key])
                self.assertIn("2026-12-12", item["notes"])

            saved = json.loads(fb_sched.read_text(encoding="utf-8"))
            for ep in saved["episodes"]:
                for asset in ("main", "short01", "short02"):
                    rec = ep["assets"][asset]
                    self.assertEqual(rec["status"], "deferred_horizon")
                    self.assertEqual(rec["earliest_schedulable_on"], expected_earliest[(ep["id"], asset)])
                    self.assertIsNone(rec["scheduled_at"])

            # Empty job list must also skip Chrome launch
            with mock.patch.object(upload_facebook, "launch_managed_chrome") as chrome_mock:
                empty_res = asyncio.run(
                    upload_facebook.run_jobs_concurrent_async(
                        [],
                        profile_dir=root / "profile",
                        port=9225,
                        fb_schedule_path=fb_sched,
                    )
                )
                self.assertEqual(empty_res, [])
                chrome_mock.assert_not_called()

    def test_horizon_precheck_mixed_batch_preserves_order(self) -> None:
        ref_now = datetime(2026, 12, 12, 2, 0, tzinfo=TZ_VN)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exports_dir, yt_sched, fb_sched = _make_episode_tree(root)
            # Adjust schedule so main is eligible (2027-01-10) and short01 exceeds horizon (2027-01-11)
            yt_data = json.loads(yt_sched.read_text(encoding="utf-8"))
            yt_data["episodes"][0]["publish_main"] = {"vn_local": "2027-01-10T22:00:00+07:00"}
            yt_data["episodes"][0]["publish_short01"] = {"vn_local": "2027-01-11T23:30:00+07:00"}
            yt_data["episodes"][0]["publish_short02"] = {"vn_local": "2027-01-12T23:30:00+07:00"}
            yt_sched.write_text(json.dumps(yt_data, indent=2), encoding="utf-8")

            jobs = upload_facebook.collect_pending_jobs(
                assets=("short01", "main"),
                exports_dir=exports_dir,
                yt_schedule_path=yt_sched,
                fb_schedule_path=fb_sched,
            )
            self.assertEqual([j.asset for j in jobs], ["short01", "main"])

            class _FakeChrome:
                cdp_url = "http://127.0.0.1:9999"
                stopped = False

                def stop(self) -> None:
                    self.stopped = True

            class _FakeBrowser:
                contexts = [object()]

                async def close(self) -> None:
                    return None

            class _FakeChromium:
                async def connect_over_cdp(self, *_args, **_kwargs):
                    return _FakeBrowser()

            class _FakePlaywrightMgr:
                async def __aenter__(self):
                    return type("_PW", (), {"chromium": _FakeChromium()})()

                async def __aexit__(self, *_args):
                    return None

            fake_chrome = _FakeChrome()
            uploaded_assets: list[str] = []

            async def _fake_main_upload(_ctx, job, **_kwargs):
                uploaded_assets.append(job.asset)
                return {
                    "status": "scheduled",
                    "scheduled_at": job.schedule_at,
                    "notes": None,
                }

            fake_async_api = type("_FakeAsyncApi", (), {"async_playwright": lambda: _FakePlaywrightMgr()})
            with (
                mock.patch.dict(sys.modules, {"playwright.async_api": fake_async_api}),
                mock.patch.object(upload_facebook, "launch_managed_chrome", return_value=fake_chrome) as chrome_mock,
                mock.patch.object(upload_facebook, "_upload_main_video_async", side_effect=_fake_main_upload),
            ):
                results = asyncio.run(
                    upload_facebook.run_jobs_concurrent_async(
                        jobs,
                        profile_dir=root / "profile",
                        port=9225,
                        fb_schedule_path=fb_sched,
                        yt_schedule_path=yt_sched,
                        exports_dir=exports_dir,
                        reference_now=ref_now,
                    )
                )

            chrome_mock.assert_called_once()
            self.assertTrue(fake_chrome.stopped)
            self.assertEqual(uploaded_assets, ["main"])
            # Preserves original jobs order: short01 (deferred) then main (scheduled)
            self.assertEqual([r["asset"] for r in results], ["short01", "main"])
            self.assertEqual(results[0]["status"], "deferred_horizon")
            self.assertEqual(results[0]["earliest_schedulable_on"], "2026-12-13")
            self.assertEqual(results[1]["status"], "scheduled")

            saved = json.loads(fb_sched.read_text(encoding="utf-8"))
            ep_assets = saved["episodes"][0]["assets"]
            self.assertEqual(ep_assets["short01"]["status"], "deferred_horizon")
            self.assertEqual(ep_assets["short01"]["earliest_schedulable_on"], "2026-12-13")
            self.assertEqual(ep_assets["main"]["status"], "scheduled")


if __name__ == "__main__":
    unittest.main()
