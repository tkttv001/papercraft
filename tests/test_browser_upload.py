"""Offline unit tests for tools/browser_session.py and tools/upload_youtube.py."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import browser_session  # noqa: E402
from tools import upload_youtube  # noqa: E402

SAMPLE_PACKAGE_MD = """# YouTube Publishing Package — Paper Chronicles Ep. 1: Carcassonne

> **Series:** *Paper Chronicles — Forgotten Worlds & Legends* (Season 1, Episode 1)
> **Target Audience:** General Audience (`Not Made for Kids` — historical documentary & medieval architecture/folklore)
> **Deliverables Ready:**
> - **16:9 Master (`9m 14s`):** `output/ep01-carcassonne-1080p.mp4` (`1920x1080 @ 24fps`, H.264 High, AAC 48kHz `-16.0 LUFS`)
> - **Subtitles:** `output/ep01-carcassonne.srt`
> - **Thumbnail:** `output/thumbnail-16x9.png` (`1920x1080`)
> - **9:16 Funnel Shorts:** `output/short01-fortress-rise-9x16.mp4` (`40.10s`) & `output/short02-pig-bluff-9x16.mp4` (`40.00s`)

---

## 1. High-CTR English Title Options (< 70 chars)

1. **How One Pig Ended a 5-Year Medieval Siege** *(42 chars — curiosity gap + folklore hook, recommended for A/B test #1)*
2. **The Woman Who Tricked Charlemagne's Army** *(42 chars — historical mystery + authority hook)*
3. **Why Charlemagne Could Never Conquer Carcassonne** *(49 chars — siege warfare + architectural documentary)*

---

## 2. SEO Documentary Description (Copy-Paste Ready)

```text
For five grueling years, the great medieval fortress city of Carcassonne stood cut off from the world under siege.

📌 Chapters:
00:00 The Five-Year Siege
00:58 Daily Life Inside the Walls

#MedievalHistory #Carcassonne #HistoryDocumentary #MiniatureWorld #Folklore
```

---

## 4. English Tags / Keywords

`medieval history,carcassonne,lady carcas,charlemagne siege,medieval siege warfare,history documentary,medieval architecture,castles and fortresses,historical folklore,medieval daily life`

---

## 6. YouTube Shorts Subscriber Funnel Checklist

1. **Short 01 (`output/short01-fortress-rise-9x16.mp4` — 40.1s):**
   - **Title:** `Why Medieval Castles Were Nearly Impossible to Storm #shorts`
   - **Related Video Link (CRITICAL):** Set **Related Video** -> *Ep. 1 Full Documentary (`ep01-carcassonne-1080p.mp4`)* + pinned comment: `"Watch the full 9-minute siege & legend of Lady Carcas 👉 [Related Video]"`
2. **Short 02 (`output/short02-pig-bluff-9x16.mp4` — 40.0s):**
   - **Title:** `She Defeated an Entire Army With ONE Pig #history #shorts`
   - **Related Video Link (CRITICAL):** Set **Related Video** -> *Ep. 1 Full Documentary (`ep01-carcassonne-1080p.mp4`)* + pinned comment: `"How a medieval town survived a 5-year siege — watch the full episode 👆"`

---

## 7. Policy & Compliance Pre-Flight (Checked)

- [x] **Audience Setting:** Explicitly mark **"No, it's not 'Made for Kids'"**
- [x] **Subtitles:** Upload `output/ep01-carcassonne.srt` as English CC track
"""


def _create_package_fixture(root: Path) -> Path:
    out = root / "output"
    out.mkdir(parents=True, exist_ok=True)
    for rel_name, content in (
        ("ep01-carcassonne-1080p.mp4", b"\x00\x00\x00\x18ftypmp42main"),
        ("ep01-carcassonne.srt", b"1\n00:00:00,000 --> 00:00:02,000\nCarcassonne\n"),
        ("thumbnail-16x9.png", b"\x89PNG\r\n\x1a\nthumb"),
        ("short01-fortress-rise-9x16.mp4", b"\x00\x00\x00\x18ftypmp42short1"),
        ("short02-pig-bluff-9x16.mp4", b"\x00\x00\x00\x18ftypmp42short2"),
    ):
        (out / rel_name).write_bytes(content)
    pkg = root / "youtube-package.md"
    pkg.write_text(SAMPLE_PACKAGE_MD, encoding="utf-8")
    return pkg


class _FakeLocator:
    def __init__(self, visible: bool = False, count_val: int = 0, value: str = "") -> None:
        self._visible = visible
        self._count = count_val
        self._value = value
        self.first = self
        self.last = self

    def filter(self, **_kwargs):
        return self

    def get_by_role(self, *_args, **_kwargs):
        return self

    def get_by_text(self, *_args, **_kwargs):
        return self

    def locator(self, *_args, **_kwargs):
        return self

    def all(self) -> list[_FakeLocator]:
        return [self] if self._visible else []

    def is_visible(self, **_kwargs) -> bool:
        return self._visible

    def count(self) -> int:
        return self._count

    def scroll_into_view_if_needed(self, **_kwargs) -> None:
        return None

    def click(self, **_kwargs) -> None:
        return None

    def fill(self, val: str, **_kwargs) -> None:
        self._value = val

    def press(self, *_args, **_kwargs) -> None:
        return None

    def input_value(self, **_kwargs) -> str:
        return self._value

    def inner_text(self, **_kwargs) -> str:
        return ""


class _FakePage:
    def __init__(
        self,
        url: str,
        *,
        visible_selectors: set[str] | None = None,
        has_password: bool = False,
        challenge_text: bool = False,
        studio_controls: bool = True,
        upload_surface: bool = True,
        channel_name: str = upload_youtube.DEFAULT_TARGET_CHANNEL_NAME,
    ) -> None:
        self.url = url
        self._visible = visible_selectors or set()
        self._has_password = has_password
        self._challenge_text = challenge_text
        self._studio_controls = studio_controls
        self._upload_surface = upload_surface
        self._channel_name = channel_name
        self.closed = False
        self.navigated_urls: list[str] = []

    def goto(self, url: str, **_kwargs) -> None:
        self.navigated_urls.append(url)

    def wait_for_timeout(self, _ms: int) -> None:
        return None

    def wait_for_load_state(self, *_args, **_kwargs) -> None:
        return None

    def screenshot(self, path: str, **_kwargs) -> None:
        Path(path).write_bytes(b"fake-png")

    def close(self) -> None:
        self.closed = True

    def locator(self, selector: str) -> _FakeLocator:
        if selector == "input[type='password']":
            return _FakeLocator(visible=self._has_password, count_val=int(self._has_password))
        if "input[type='file']" in selector or "#select-files-button" in selector:
            return _FakeLocator(visible=self._upload_surface, count_val=int(self._upload_surface))
        if any(tok in selector for tok in ("#create-icon", "#upload-icon", "ytcp-uploads-dialog")):
            vis = self._studio_controls or (selector in self._visible)
            return _FakeLocator(visible=vis, count_val=int(vis))
        return _FakeLocator(visible=(selector in self._visible), count_val=int(selector in self._visible))

    def get_by_role(self, *_args, **_kwargs) -> _FakeLocator:
        return _FakeLocator(visible=False)

    def get_by_text(self, *_args, **_kwargs) -> _FakeLocator:
        return _FakeLocator(visible=False)

    def evaluate(self, script: str, *args) -> object:
        if "#entity-name" in script:
            return {"name": self._channel_name, "ytcfgId": None}
        if any("verify" in str(a) or "xác minh" in str(a) for a in args):
            return self._challenge_text
        if "ytcp-entity-page" in script:
            return self._studio_controls
        return False


class _FakeContext:
    def __init__(self, page: _FakePage) -> None:
        self._page = page
        self.closed = False
        self.new_page_calls = 0

    def new_page(self) -> _FakePage:
        self.new_page_calls += 1
        return self._page

    def close(self) -> None:
        self.closed = True
        raise AssertionError("ctx.close() must NEVER be called on a shared CDP profile")


class _FakeBrowser:
    def __init__(self, ctx: _FakeContext) -> None:
        self.contexts = [ctx]
        self.closed = False

    def close(self) -> None:
        self.closed = True


class TestPackageParser(unittest.TestCase):
    def test_parse_main_package_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pkg = _create_package_fixture(Path(tmp))
            job = upload_youtube.parse_youtube_package(str(pkg), asset="main", title_index=1)
            self.assertFalse(job.is_short)
            self.assertTrue(job.not_for_kids)
            self.assertEqual(job.asset, "main")
            self.assertEqual(job.title, "How One Pig Ended a 5-Year Medieval Siege")
            self.assertNotIn("**", job.title)
            self.assertNotIn("chars", job.title.lower())
            self.assertLessEqual(len(job.title), 100)

            self.assertTrue(job.video_path.is_file())
            self.assertGreater(job.video_path.stat().st_size, 0)
            self.assertEqual(job.video_path.name, "ep01-carcassonne-1080p.mp4")

            self.assertIsNotNone(job.thumbnail_path)
            self.assertTrue(job.thumbnail_path.is_file())
            self.assertGreater(job.thumbnail_path.stat().st_size, 0)
            self.assertEqual(job.thumbnail_path.name, "thumbnail-16x9.png")

            self.assertIsNotNone(job.subtitles_path)
            self.assertTrue(job.subtitles_path.is_file())
            self.assertGreater(job.subtitles_path.stat().st_size, 0)
            self.assertEqual(job.subtitles_path.name, "ep01-carcassonne.srt")

            self.assertIn("For five grueling years", job.description)
            self.assertIn("00:00 The Five-Year Siege", job.description)
            self.assertLessEqual(len(job.description), 5000)

            self.assertEqual(len(job.tags), 10)
            self.assertIn("medieval history", job.tags)
            self.assertIn("carcassonne", job.tags)
            self.assertTrue(all(not t.startswith("#") for t in job.tags))
            self.assertLessEqual(len(", ".join(job.tags)), 500)

            job2 = upload_youtube.parse_youtube_package(str(pkg), asset="main", title_index=2)
            self.assertEqual(job2.title, "The Woman Who Tricked Charlemagne's Army")
            job3 = upload_youtube.parse_youtube_package(str(pkg), asset="main", title_index=3)
            self.assertEqual(job3.title, "Why Charlemagne Could Never Conquer Carcassonne")

    def test_parse_shorts_package_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pkg = _create_package_fixture(Path(tmp))
            short1 = upload_youtube.parse_youtube_package(str(pkg), asset="short01")
            self.assertTrue(short1.is_short)
            self.assertTrue(short1.not_for_kids)
            self.assertEqual(short1.asset, "short01")
            self.assertEqual(short1.video_path.name, "short01-fortress-rise-9x16.mp4")
            self.assertTrue(short1.video_path.is_file())
            self.assertGreater(short1.video_path.stat().st_size, 0)
            self.assertEqual(
                short1.title,
                "Why Medieval Castles Were Nearly Impossible to Storm #shorts",
            )
            self.assertIsNone(short1.thumbnail_path)
            self.assertIsNone(short1.subtitles_path)
            self.assertIn("Watch the full 9-minute siege", short1.description)
            self.assertNotIn("[Related Video]", short1.description)
            self.assertEqual(short1.related_video_query, "How One Pig Ended a 5-Year Medieval Siege")
            self.assertGreater(len(short1.tags), 0)

            short2 = upload_youtube.parse_youtube_package(str(pkg), asset="short02")
            self.assertTrue(short2.is_short)
            self.assertEqual(short2.asset, "short02")
            self.assertEqual(short2.video_path.name, "short02-pig-bluff-9x16.mp4")
            self.assertTrue(short2.video_path.is_file())
            self.assertGreater(short2.video_path.stat().st_size, 0)
            self.assertEqual(
                short2.title,
                "She Defeated an Entire Army With ONE Pig #history #shorts",
            )
            self.assertIsNone(short2.thumbnail_path)
            self.assertIsNone(short2.subtitles_path)
            self.assertIn("watch the full episode", short2.description)
            self.assertEqual(short2.related_video_query, "How One Pig Ended a 5-Year Medieval Siege")

    def test_fail_fast_missing_package_missing_video_invalid_asset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = _create_package_fixture(root / "valid_pkg")
            with self.assertRaises(FileNotFoundError):
                upload_youtube.parse_youtube_package(str(root / "does-not-exist.md"))

            with self.assertRaises(ValueError):
                upload_youtube.parse_youtube_package(str(pkg), asset="short99")

            with self.assertRaises(ValueError):
                upload_youtube.parse_youtube_package(str(pkg), asset="main", title_index=0)

            with self.assertRaises(ValueError):
                upload_youtube.parse_youtube_package(str(pkg), asset="main", title_index=99)

            missing_vid_pkg = root / "missing-video.md"
            missing_vid_pkg.write_text(
                "# Pkg\n> - **16:9 Master:** `out/missing.mp4`\n\n## 1. Titles\n1. **Valid Title** *(11 chars)*\n",
                encoding="utf-8",
            )
            with self.assertRaises(FileNotFoundError):
                upload_youtube.parse_youtube_package(str(missing_vid_pkg), asset="main")

            out_dir = root / "out"
            out_dir.mkdir()
            empty_mp4 = out_dir / "empty.mp4"
            empty_mp4.write_bytes(b"")
            empty_vid_pkg = root / "empty-video.md"
            empty_vid_pkg.write_text(
                "# Pkg\n> - **16:9 Master:** `out/empty.mp4`\n\n## 1. Titles\n1. **Valid Title**\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                upload_youtube.parse_youtube_package(str(empty_vid_pkg), asset="main")

            nonempty_mp4 = out_dir / "ok.mp4"
            nonempty_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")
            empty_title_pkg = root / "empty-title.md"
            empty_title_pkg.write_text(
                "# Pkg\n> - **16:9 Master:** `out/ok.mp4`\n\n## 1. Titles\n1. **** *(0 chars)*\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                upload_youtube.parse_youtube_package(str(empty_title_pkg), asset="main")

    def test_build_job_overrides_and_schedule_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vid = root / "clip.mp4"
            vid.write_bytes(b"mp4bytes")
            desc_file = root / "desc.txt"
            desc_file.write_text("Custom description line", encoding="utf-8")

            args = argparse.Namespace(
                package=None,
                asset="main",
                title_index=1,
                video=str(vid),
                title="Standalone Video",
                description=None,
                description_file=str(desc_file),
                tags="#alpha, beta, alpha",
                thumbnail=None,
                subtitles=None,
                related_video=None,
                visibility="scheduled",
                schedule_at=None,
                profile="life",
                port=browser_session.DEFAULT_CDP_PORT,
                dry_run=True,
                json=True,
            )
            with self.assertRaises(ValueError):
                upload_youtube.build_job_from_args(args)

            args.schedule_at = "2026-12-10T18:00:00+07:00"
            job = upload_youtube.build_job_from_args(args)
            self.assertEqual(job.visibility, "scheduled")
            self.assertEqual(job.description, "Custom description line")
            self.assertEqual(job.tags, ["alpha", "beta"])

            # Verify field limit checks fail-fast
            with self.assertRaises(ValueError):
                upload_youtube.validate_upload_job(
                    upload_youtube.UploadJob(video_path=vid, title="x" * 101)
                )
            with self.assertRaises(ValueError):
                upload_youtube.validate_upload_job(
                    upload_youtube.UploadJob(video_path=vid, title="Ok", description="x" * 5001)
                )
            with self.assertRaises(ValueError):
                upload_youtube.validate_upload_job(
                    upload_youtube.UploadJob(video_path=vid, title="Ok", tags=["t" * 501])
                )

    def test_flattened_and_nested_package_layouts_and_cli_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg_md = (
                "# Pkg\n"
                "> - **16:9 Master:** `output/main.mp4`\n"
                "> - **Subtitles:** `output/subs.srt`\n"
                "> - **Thumbnail:** `output/thumb.png`\n\n"
                "## 1. Titles\n"
                "1. **Sample Title** *(12 chars)*\n\n"
                "## 2. Description\n"
                "```text\nHello world\n```\n\n"
                "## 4. Tags\n"
                "`alpha,beta`\n\n"
                "## 6. Shorts\n"
                "1. **Short 01 (`output/short01.mp4`):**\n"
                "   - **Title:** `Short Title #shorts`\n"
                "   - **Related Video:** Set -> *Full (`main.mp4`)*\n"
            )

            # Nested output/ layout
            nested = root / "nested"
            (nested / "output").mkdir(parents=True)
            for fname in ("main.mp4", "subs.srt", "thumb.png", "short01.mp4"):
                (nested / "output" / fname).write_bytes(b"data")
            (nested / "youtube-package.md").write_text(pkg_md, encoding="utf-8")
            nested_main = upload_youtube.parse_youtube_package(str(nested / "youtube-package.md"), asset="main")
            self.assertEqual(nested_main.video_path, (nested / "output" / "main.mp4").resolve())
            nested_s1 = upload_youtube.parse_youtube_package(str(nested / "youtube-package.md"), asset="short01")
            self.assertEqual(nested_s1.video_path, (nested / "output" / "short01.mp4").resolve())

            # Flattened exports/ layout (markdown references output/, files sit next to md)
            flat = root / "flat"
            flat.mkdir()
            for fname in ("main.mp4", "subs.srt", "thumb.png", "short01.mp4"):
                (flat / fname).write_bytes(b"data")
            (flat / "youtube-package.md").write_text(pkg_md, encoding="utf-8")
            flat_main = upload_youtube.parse_youtube_package(str(flat / "youtube-package.md"), asset="main")
            self.assertEqual(flat_main.video_path, (flat / "main.mp4").resolve())
            self.assertEqual(flat_main.thumbnail_path, (flat / "thumb.png").resolve())
            self.assertEqual(flat_main.subtitles_path, (flat / "subs.srt").resolve())
            flat_s1 = upload_youtube.parse_youtube_package(str(flat / "youtube-package.md"), asset="short01")
            self.assertEqual(flat_s1.video_path, (flat / "short01.mp4").resolve())

            # CLI override: --video replaces a missing package video BEFORE validation
            missing_pkg = root / "missing_default"
            missing_pkg.mkdir()
            (missing_pkg / "youtube-package.md").write_text(
                "# Pkg\n> - **16:9 Master:** `output/gone.mp4`\n\n## 1. Titles\n1. **Override Ready**\n",
                encoding="utf-8",
            )
            override_vid = root / "override.mp4"
            override_vid.write_bytes(b"mp4bytes")
            override_args = argparse.Namespace(
                package=str(missing_pkg / "youtube-package.md"),
                asset="main",
                title_index=1,
                video=str(override_vid),
                title=None,
                description=None,
                description_file=None,
                tags=None,
                thumbnail=None,
                subtitles=None,
                related_video=None,
                visibility="private",
                schedule_at=None,
                profile="life",
                port=browser_session.DEFAULT_CDP_PORT,
                dry_run=True,
                json=True,
            )
            overridden_job = upload_youtube.build_job_from_args(override_args)
            self.assertEqual(overridden_job.video_path, override_vid.resolve())
            self.assertEqual(overridden_job.title, "Override Ready")


class TestBrowserSessionHelpers(unittest.TestCase):
    def test_default_cdp_port_shared_with_browser_session(self) -> None:
        self.assertEqual(upload_youtube.DEFAULT_CDP_PORT, browser_session.DEFAULT_CDP_PORT)
        if not os.environ.get("PAPERCRAFT_CDP_PORT", "").strip():
            self.assertEqual(browser_session.DEFAULT_CDP_PORT, 9225)
        parsed = upload_youtube.build_arg_parser().parse_args([])
        self.assertEqual(parsed.port, browser_session.DEFAULT_CDP_PORT)

    def test_resolve_chrome_executable_fail_fast_on_missing_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_exe = str(Path(tmp) / "nonexistent-chrome.exe")
            with mock.patch.dict(os.environ, {"PAPERCRAFT_CHROME_EXE": missing_exe}, clear=False):
                with self.assertRaises(RuntimeError) as ctx:
                    browser_session.resolve_chrome_executable()
                self.assertIn("PAPERCRAFT_CHROME_EXE", str(ctx.exception))

    def test_sanitize_chrome_exit_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prof = Path(tmp)
            (prof / "Default").mkdir()
            (prof / "Profile 1").mkdir()

            local_state = prof / "Local State"
            local_state.write_text(
                json.dumps({"user_experience_metrics": {"stability": {"exited_cleanly": False, "crash_count": 4}}}),
                encoding="utf-8",
            )
            for sub in ("Default", "Profile 1"):
                (prof / sub / "Preferences").write_text(
                    json.dumps({"profile": {"exit_type": "Crashed", "exited_cleanly": False}}),
                    encoding="utf-8",
                )
            for lock_name in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
                (prof / lock_name).write_text("stale", encoding="utf-8")

            browser_session.sanitize_chrome_exit_state(str(prof))

            for lock_name in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
                self.assertFalse((prof / lock_name).exists(), f"{lock_name} should be removed")

            ls_data = json.loads(local_state.read_text(encoding="utf-8"))
            self.assertTrue(ls_data["user_experience_metrics"]["stability"]["exited_cleanly"])
            self.assertEqual(ls_data["user_experience_metrics"]["stability"]["crash_count"], 0)

            for sub in ("Default", "Profile 1"):
                pref_data = json.loads((prof / sub / "Preferences").read_text(encoding="utf-8"))
                self.assertEqual(pref_data["profile"]["exit_type"], "Normal")
                self.assertTrue(pref_data["profile"]["exited_cleanly"])
                self.assertEqual(pref_data["profile"]["exit_status"], "Normal")


class TestCLIAndStudioVerificationMocked(unittest.TestCase):
    def test_cli_help_exit_zero(self) -> None:
        commands = [
            [sys.executable, str(REPO_ROOT / "tools" / "browser_session.py"), "--help"],
            [sys.executable, "-m", "tools.browser_session", "--help"],
            [sys.executable, str(REPO_ROOT / "tools" / "upload_youtube.py"), "--help"],
            [sys.executable, "-m", "tools.upload_youtube", "--help"],
        ]
        for cmd in commands:
            proc = subprocess.run(
                cmd,
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
            )
            self.assertEqual(proc.returncode, 0, msg=f"{cmd} failed: {proc.stderr}")
            self.assertIn("--", proc.stdout)

    def test_open_youtube_studio_and_verify_states(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dbg = Path(tmp) / "dbg"

            login_page = _FakePage("https://accounts.google.com/v3/signin", has_password=True)
            with self.assertRaises(upload_youtube.LoginRequiredError):
                upload_youtube.open_youtube_studio_and_verify(login_page, timeout_s=1.0, debug_dir=dbg)

            pwd_page = _FakePage("https://studio.youtube.com/", has_password=True)
            with self.assertRaises(upload_youtube.LoginRequiredError):
                upload_youtube.open_youtube_studio_and_verify(pwd_page, timeout_s=1.0, debug_dir=dbg)

            challenge_page = _FakePage("https://studio.youtube.com/channel/UC123", challenge_text=True)
            with self.assertRaises(upload_youtube.ChallengeBlockedError):
                upload_youtube.open_youtube_studio_and_verify(challenge_page, timeout_s=1.0, debug_dir=dbg)

            captcha_url_page = _FakePage("https://studio.youtube.com/challenge/captcha")
            with self.assertRaises(upload_youtube.ChallengeBlockedError):
                upload_youtube.open_youtube_studio_and_verify(captcha_url_page, timeout_s=1.0, debug_dir=dbg)

            ready_page = _FakePage("https://studio.youtube.com/channel/UCxyz987", studio_controls=True)
            state = upload_youtube.open_youtube_studio_and_verify(ready_page, timeout_s=2.0, debug_dir=dbg)
            self.assertEqual(state["status"], "ready")
            self.assertEqual(state["channel_id"], "UCxyz987")

            self.assertEqual(upload_youtube.extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
            self.assertEqual(upload_youtube.extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=5s"), "dQw4w9WgXcQ")
            self.assertEqual(upload_youtube.extract_youtube_video_id("https://www.youtube.com/shorts/abcdefghijk"), "abcdefghijk")

    def test_dry_run_cdp_tab_lifecycle_never_closes_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vid = root / "sample.mp4"
            vid.write_bytes(b"mp4content")
            job = upload_youtube.UploadJob(video_path=vid, title="Mock Dry Run")

            fake_page = _FakePage(
                f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                studio_controls=True,
                upload_surface=True,
                channel_name=upload_youtube.DEFAULT_TARGET_CHANNEL_NAME,
            )
            fake_ctx = _FakeContext(fake_page)
            fake_browser = _FakeBrowser(fake_ctx)

            class _FakeSyncPlaywright:
                def __init__(self) -> None:
                    self.chromium = types.SimpleNamespace(
                        connect_over_cdp=lambda *_args, **_kwargs: fake_browser
                    )

                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return False

            cdp_url = f"http://{browser_session.DEFAULT_CDP_HOST}:{browser_session.DEFAULT_CDP_PORT}"
            fake_pw_mod = types.SimpleNamespace(sync_playwright=lambda: _FakeSyncPlaywright())
            with (
                mock.patch.object(browser_session, "ensure_attached_cdp", return_value=cdp_url) as attach_mock,
                mock.patch.dict(sys.modules, {"playwright": types.SimpleNamespace(sync_api=fake_pw_mod), "playwright.sync_api": fake_pw_mod}),
            ):
                result = upload_youtube.run_upload(
                    job,
                    profile="life",
                    port=browser_session.DEFAULT_CDP_PORT,
                    dry_run=True,
                    debug_dir=root / "debug",
                )

            attach_mock.assert_called_once()
            self.assertEqual(result["status"], "dry_run_ok")
            self.assertTrue(result["dry_run"])
            self.assertEqual(result["auth_status"], "ready")
            self.assertEqual(result["active_channel_id"], upload_youtube.DEFAULT_TARGET_CHANNEL_ID)
            self.assertEqual(result["active_channel_name"], upload_youtube.DEFAULT_TARGET_CHANNEL_NAME)
            self.assertTrue(result["channel_verified"])
            self.assertTrue(result["channel_guard"]["guard_verified"])
            self.assertTrue(result["upload_surface_detected"])
            self.assertTrue(result["upload_surface_ready"])
            self.assertTrue(result["video_exists"])
            self.assertEqual(fake_ctx.new_page_calls, 1)
            self.assertTrue(fake_page.closed)
            self.assertFalse(fake_ctx.closed)

    def test_debug_screenshot_never_saved_inside_profiles(self) -> None:
        fake_page = _FakePage("https://studio.youtube.com")
        shot = upload_youtube.save_debug_screenshot(
            fake_page,
            "unit-test",
            debug_dir=REPO_ROOT / ".profiles" / "life" / "forbidden",
        )
        self.assertIsNotNone(shot)
        self.assertNotIn(".profiles", shot.parts)
        if shot and shot.is_file():
            shot.unlink()
            try:
                shot.parent.rmdir()
            except OSError:
                pass


class TestChannelGuardBilingualScheduleAndPlaylist(unittest.TestCase):
    def test_verify_channel_guard_hard_blocks_forbidden_and_mismatches(self) -> None:
        self.assertTrue(issubclass(upload_youtube.ChannelGuardError, upload_youtube.NonRetryableUploadError))

        # Blocks forbidden channel UCwkuMguQsV0_FhpDhSBhiIw
        with self.assertRaises(upload_youtube.ChannelGuardError):
            upload_youtube.verify_channel_guard(
                active_channel_id="UCwkuMguQsV0_FhpDhSBhiIw",
                active_channel_name="Folded Systems",
                target_channel_id=None,
                target_channel_name=None,
            )

        # Blocks missing/empty channel_id
        for bad_id in (None, "", "   "):
            with self.assertRaises(upload_youtube.ChannelGuardError):
                upload_youtube.verify_channel_guard(
                    active_channel_id=bad_id,
                    active_channel_name="Folded Systems",
                )

        # Blocks mismatched channel_id
        with self.assertRaises(upload_youtube.ChannelGuardError):
            upload_youtube.verify_channel_guard(
                active_channel_id="UC_OTHER_CHANNEL_999",
                active_channel_name="Folded Systems",
            )

        # Blocks mismatched channel_name
        with self.assertRaises(upload_youtube.ChannelGuardError):
            upload_youtube.verify_channel_guard(
                active_channel_id=upload_youtube.DEFAULT_TARGET_CHANNEL_ID,
                active_channel_name="Wrong Channel",
            )

        info = upload_youtube.verify_channel_guard(
            active_channel_id=upload_youtube.DEFAULT_TARGET_CHANNEL_ID,
            active_channel_name="Folded Systems",
        )
        self.assertTrue(info["guard_verified"])
        self.assertEqual(info["channel_id"], upload_youtube.DEFAULT_TARGET_CHANNEL_ID)

    def test_ensure_target_channel_active_switches_or_blocks_forbidden(self) -> None:
        class _SwitchablePage(_FakePage):
            def __init__(self, switch_succeeds: bool) -> None:
                super().__init__(
                    "https://studio.youtube.com/channel/UCwkuMguQsV0_FhpDhSBhiIw",
                    channel_name="Personal Channel",
                )
                self._switch_succeeds = switch_succeeds

            def goto(self, url: str, **_kwargs) -> None:
                self.navigated_urls.append(url)
                if "channel_switcher" in url:
                    self.url = url
                elif self._switch_succeeds:
                    self.url = f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}"
                    self._channel_name = upload_youtube.DEFAULT_TARGET_CHANNEL_NAME
                else:
                    self.url = "https://studio.youtube.com/channel/UCwkuMguQsV0_FhpDhSBhiIw"
                    self._channel_name = "Personal Channel"

            def locator(self, selector: str) -> _FakeLocator:
                if "channel_switcher" in self.url and (
                    upload_youtube.DEFAULT_TARGET_CHANNEL_ID in selector
                    or "ytd-account-item-renderer" in selector
                ):
                    page_ref = self

                    class _SwitchTile(_FakeLocator):
                        def click(self, **_kwargs) -> None:
                            if page_ref._switch_succeeds:
                                page_ref.url = f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}"
                                page_ref._channel_name = upload_youtube.DEFAULT_TARGET_CHANNEL_NAME

                    return _SwitchTile(visible=True, count_val=1)
                return super().locator(selector)

        with tempfile.TemporaryDirectory() as tmp:
            dbg = Path(tmp) / "dbg"
            ok_page = _SwitchablePage(switch_succeeds=True)
            info = upload_youtube.ensure_target_channel_active(ok_page, debug_dir=dbg)
            self.assertTrue(info["switched"])
            self.assertEqual(info["channel_id"], upload_youtube.DEFAULT_TARGET_CHANNEL_ID)
            self.assertIn(upload_youtube.CHANNEL_SWITCHER_URL, ok_page.navigated_urls)

            bad_page = _SwitchablePage(switch_succeeds=False)
            with self.assertRaises(upload_youtube.ChannelGuardError):
                upload_youtube.ensure_target_channel_active(bad_page, debug_dir=dbg)

    def test_run_upload_reverification_blocks_before_attach_and_before_finalize(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vid = root / "ep.mp4"
            vid.write_bytes(b"mp4bytes")
            job = upload_youtube.UploadJob(
                video_path=vid,
                title="Test Guard",
                visibility="scheduled",
                schedule_at="2026-12-10T23:00:00+07:00",
                playlist="Series 1: Hydraulic Wonders",
            )

            for drift_stage in ("attach", "finalize"):
                fake_page = _FakePage(
                    f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                    studio_controls=True,
                    upload_surface=True,
                )
                fake_ctx = _FakeContext(fake_page)
                fake_browser = _FakeBrowser(fake_ctx)

                class _FakeSyncPlaywright:
                    def __init__(self) -> None:
                        self.chromium = types.SimpleNamespace(
                            connect_over_cdp=lambda *_args, **_kwargs: fake_browser
                        )

                    def __enter__(self):
                        return self

                    def __exit__(self, *_args):
                        return False

                cdp_url = f"http://{browser_session.DEFAULT_CDP_HOST}:{browser_session.DEFAULT_CDP_PORT}"
                fake_pw_mod = types.SimpleNamespace(sync_playwright=lambda: _FakeSyncPlaywright())

                def _drift_channel(*_args, **_kwargs):
                    fake_page.url = "https://studio.youtube.com/channel/UCwkuMguQsV0_FhpDhSBhiIw"
                    fake_page._channel_name = "Personal Channel"

                attach_mock = mock.MagicMock()
                finalize_mock = mock.MagicMock(return_value="https://youtu.be/abc12345678")

                patches = [
                    mock.patch.object(browser_session, "ensure_attached_cdp", return_value=cdp_url),
                    mock.patch.dict(sys.modules, {"playwright": types.SimpleNamespace(sync_api=fake_pw_mod), "playwright.sync_api": fake_pw_mod}),
                    mock.patch.object(upload_youtube, "_attach_video_file", attach_mock),
                    mock.patch.object(upload_youtube, "_click_final_action_and_confirm", finalize_mock),
                ]
                if drift_stage == "attach":
                    patches.append(mock.patch.object(upload_youtube, "open_upload_dialog", side_effect=lambda *a, **kw: (_drift_channel(), "create_menu")[1]))
                else:
                    patches.extend([
                        mock.patch.object(upload_youtube, "_wait_for_details_surface"),
                        mock.patch.object(upload_youtube, "_fill_title_and_description"),
                        mock.patch.object(upload_youtube, "_select_not_made_for_kids"),
                        mock.patch.object(upload_youtube, "_select_or_create_playlist", return_value=None),
                        mock.patch.object(upload_youtube, "_advance_wizard_step"),
                        mock.patch.object(upload_youtube, "_select_visibility"),
                        mock.patch.object(upload_youtube, "_wait_for_upload_complete", side_effect=_drift_channel),
                    ])

                with contextlib.ExitStack() as stack:
                    for p in patches:
                        stack.enter_context(p)
                    if drift_stage == "attach":
                        with self.assertRaises(upload_youtube.ChannelGuardError):
                            upload_youtube.run_upload(job, debug_dir=root / "dbg")
                        attach_mock.assert_not_called()
                    else:
                        with self.assertRaises(upload_youtube.ChannelGuardError):
                            upload_youtube.run_upload(job, debug_dir=root / "dbg")
                        finalize_mock.assert_not_called()

    def test_bilingual_date_time_parsers_and_formatters(self) -> None:
        from datetime import datetime

        # Date parsing across VI and EN formats
        self.assertEqual(upload_youtube.parse_studio_date("10 thg 12, 2026"), (2026, 12, 10))
        self.assertEqual(upload_youtube.parse_studio_date("10 thg 12 2026"), (2026, 12, 10))
        self.assertEqual(upload_youtube.parse_studio_date("10 tháng 12, 2026"), (2026, 12, 10))
        self.assertEqual(upload_youtube.parse_studio_date("10/12/2026", prefer_dmy=True), (2026, 12, 10))
        self.assertEqual(upload_youtube.parse_studio_date("Dec 10, 2026"), (2026, 12, 10))
        self.assertEqual(upload_youtube.parse_studio_date("10 Dec 2026"), (2026, 12, 10))
        self.assertEqual(upload_youtube.parse_studio_date("2026-12-10"), (2026, 12, 10))
        self.assertIsNone(upload_youtube.parse_studio_date("31 thg 2, 2026"))

        # Time parsing across 24h and 12h formats
        self.assertEqual(upload_youtube.parse_studio_time("23:00"), (23, 0))
        self.assertEqual(upload_youtube.parse_studio_time("09:30"), (9, 30))
        self.assertEqual(upload_youtube.parse_studio_time("11:00 PM"), (23, 0))
        self.assertEqual(upload_youtube.parse_studio_time("11:00\u202fPM"), (23, 0))
        self.assertEqual(upload_youtube.parse_studio_time("12:00 AM"), (0, 0))
        self.assertEqual(upload_youtube.parse_studio_time("11:30 CH"), (23, 30))
        self.assertIsNone(upload_youtube.parse_studio_time("25:00"))

        dt = datetime(2026, 12, 10, 23, 0)
        self.assertEqual(upload_youtube.format_schedule_date_candidates(dt, "8 thg 12, 2026")[0], "10 thg 12, 2026")
        self.assertEqual(upload_youtube.format_schedule_date_candidates(dt, "08/12/2026", is_vi=True)[0], "10/12/2026")
        self.assertEqual(upload_youtube.format_schedule_date_candidates(dt, "Dec 8, 2026")[0], "Dec 10, 2026")
        self.assertEqual(upload_youtube.format_schedule_time_candidates(dt, "14:15")[0], "23:00")
        self.assertEqual(upload_youtube.format_schedule_time_candidates(dt, "2:15 PM")[0], "11:00 PM")

    def test_fill_schedule_datetime_bilingual_and_readback_mismatch(self) -> None:
        class _SchedulerPage:
            def __init__(self, date_text: str, time_text: str, is_vi: bool, *, reject_updates: bool = False) -> None:
                self.url = "https://studio.youtube.com/channel/UCzLFJDQ5Dj5JI7cGbm5NWwQ"
                self.date_text = date_text
                self.time_text = time_text
                self.is_vi = is_vi
                self.reject_updates = reject_updates
                self.screenshots: list[Path] = []
                self.keyboard = types.SimpleNamespace(press=lambda *_a, **_kw: None)

            def wait_for_timeout(self, _ms: int) -> None:
                return None

            def screenshot(self, path: str, **_kwargs) -> None:
                p = Path(path)
                p.write_bytes(b"png")
                self.screenshots.append(p)

            def locator(self, selector: str):
                page_ref = self

                class _SchedLoc(_FakeLocator):
                    def __init__(self, kind: str) -> None:
                        super().__init__(visible=True, count_val=1, value=page_ref.time_text)
                        self._kind = kind

                    def fill(self, val: str, **_kwargs) -> None:
                        if page_ref.reject_updates:
                            return
                        if self._kind == "date":
                            page_ref.date_text = val
                        elif self._kind == "time":
                            page_ref.time_text = val

                if "date-picker" in selector or "aria-label*='date'" in selector or "ngày" in selector:
                    return _SchedLoc("date")
                if "datepicker-trigger" in selector or "dropdown-trigger" in selector:
                    return _SchedLoc("trigger")
                return _SchedLoc("time")

            def evaluate(self, script: str, *args):
                if "date_text" in script:
                    return {
                        "date_text": self.date_text,
                        "time_text": self.time_text,
                        "lang": "vi" if self.is_vi else "en",
                        "is_vi": self.is_vi,
                    }
                return False

        with tempfile.TemporaryDirectory() as tmp:
            dbg = Path(tmp) / "dbg"
            # Determine exact expected local date/time for test
            from datetime import datetime as _dt
            sched_iso = "2026-12-10T23:00:00+07:00"
            local_dt = _dt.fromisoformat(sched_iso).astimezone()

            vi_page = _SchedulerPage("8 thg 12, 2026", "14:15", is_vi=True)
            upload_youtube._fill_schedule_datetime(vi_page, sched_iso, debug_dir=dbg)
            self.assertEqual(upload_youtube.parse_studio_date(vi_page.date_text, prefer_dmy=True), (local_dt.year, local_dt.month, local_dt.day))
            self.assertEqual(upload_youtube.parse_studio_time(vi_page.time_text), (local_dt.hour, local_dt.minute))

            en_page = _SchedulerPage("Dec 8, 2026", "2:15 PM", is_vi=False)
            upload_youtube._fill_schedule_datetime(en_page, sched_iso, debug_dir=dbg)
            self.assertEqual(upload_youtube.parse_studio_date(en_page.date_text, prefer_dmy=False), (local_dt.year, local_dt.month, local_dt.day))
            self.assertEqual(upload_youtube.parse_studio_time(en_page.time_text), (local_dt.hour, local_dt.minute))

            mismatch_page = _SchedulerPage("8 thg 12, 2026", "14:15", is_vi=True, reject_updates=True)
            with self.assertRaises(RuntimeError) as ctx:
                upload_youtube._fill_schedule_datetime(mismatch_page, sched_iso, debug_dir=dbg)
            self.assertIn("mismatch", str(ctx.exception).lower())
            self.assertEqual(len(mismatch_page.screenshots), 1)
            self.assertTrue(mismatch_page.screenshots[0].is_file())

    def test_cli_playlist_and_channel_guard_args(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vid = Path(tmp) / "clip.mp4"
            vid.write_bytes(b"mp4bytes")
            parser = upload_youtube.build_arg_parser()
            args = parser.parse_args([
                "--video", str(vid),
                "--title", "Aqueduct Engineering",
                "--playlist", "Series 1: Hydraulic Wonders",
                "--target-channel-id", upload_youtube.DEFAULT_TARGET_CHANNEL_ID,
                "--target-channel-name", "Folded Systems",
                "--forbidden-channel-ids", "UCwkuMguQsV0_FhpDhSBhiIw,UC_EXTRA",
            ])
            job = upload_youtube.build_job_from_args(args)
            self.assertEqual(job.playlist, "Series 1: Hydraulic Wonders")
            self.assertEqual(job.target_channel_id, upload_youtube.DEFAULT_TARGET_CHANNEL_ID)
            self.assertEqual(job.target_channel_name, "Folded Systems")
            self.assertIn("UCwkuMguQsV0_FhpDhSBhiIw", job.forbidden_channel_ids)
            self.assertIn("UC_EXTRA", job.forbidden_channel_ids)

    def test_select_or_create_playlist_bilingual_and_fail_soft(self) -> None:
        class _PlaylistPage(_FakePage):
            def __init__(self, initial_state: str = "selected") -> None:
                super().__init__(
                    f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                )
                self._state = initial_state
                self.keyboard = types.SimpleNamespace(press=lambda *_a, **_kw: None)
                self.playlist_created = False

            def locator(self, selector: str):
                page_ref = self
                if "ytcp-playlist-creation-dialog" in selector and "#textbox" in selector:
                    class _TitleDiv(_FakeLocator):
                        def fill(self, val: str, **_kwargs) -> None:
                            page_ref.playlist_created = bool(val)
                    return _TitleDiv(visible=True, count_val=1)
                if "ytcp-playlist-creation-dialog" in selector and not ("#close" in selector or "#create" in selector):
                    return _FakeLocator(visible=not self.playlist_created, count_val=int(not self.playlist_created))
                if any(k in selector for k in ("ytcp-video-metadata-playlists", "ytcp-playlist-dialog", "ytcp-text-menu", "playlist", "#new-playlist-button", "#create-button", ".done-button", "#done-button")):
                    return _FakeLocator(visible=True, count_val=1)
                return super().locator(selector)

            def evaluate(self, script: str, *args):
                if "ytcp-playlist-dialog" in script:
                    return self._state
                return super().evaluate(script, *args)

        ok_existing = _PlaylistPage("selected")
        self.assertIsNone(upload_youtube._select_or_create_playlist(ok_existing, "Series 1: Hydraulic Wonders"))

        no_dup_create = _PlaylistPage("not_found")
        dup_warn = upload_youtube._select_or_create_playlist(no_dup_create, "Series 1: Hydraulic Wonders")
        self.assertIsNotNone(dup_warn)
        self.assertIn("allow_create_playlist=False", dup_warn)
        self.assertFalse(no_dup_create.playlist_created)

        ok_create = _PlaylistPage("not_found")
        self.assertIsNone(
            upload_youtube._select_or_create_playlist(
                ok_create, "Series 1: Hydraulic Wonders", allow_create_playlist=True
            )
        )
        self.assertTrue(ok_create.playlist_created)

        no_ui = _FakePage("https://studio.youtube.com/channel/UCzLFJDQ5Dj5JI7cGbm5NWwQ")
        no_ui.keyboard = types.SimpleNamespace(press=lambda *_a, **_kw: None)
        warn = upload_youtube._select_or_create_playlist(no_ui, "Series 1: Hydraulic Wonders")
        self.assertIsNotNone(warn)

    def test_attach_video_file_uses_cdp_for_large_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vid = Path(tmp) / "large.mp4"
            vid.write_bytes(b"mp4bytes")

            cdp_calls: list[tuple[str, dict]] = []

            class _FakeCDP:
                def send(self, method: str, params: dict | None = None):
                    cdp_calls.append((method, params or {}))
                    if method == "Runtime.evaluate":
                        return {"result": {"objectId": "obj-1"}}
                    if method == "DOM.describeNode":
                        return {"node": {"backendNodeId": 42}}
                    return {}

                def detach(self) -> None:
                    cdp_calls.append(("detach", {}))

            fake_ctx = types.SimpleNamespace(new_cdp_session=lambda _pg: _FakeCDP())

            class _LargeFilePage(_FakePage):
                def __init__(self) -> None:
                    super().__init__(
                        f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                    )
                    self.context = fake_ctx

                def locator(self, _selector: str):
                    class _Reject50MbLoc(_FakeLocator):
                        def set_input_files(self, *_a, **_kw):
                            raise RuntimeError("Cannot transfer files larger than 50Mb to a browser not co-located with the server")

                    return _Reject50MbLoc(visible=True, count_val=1)

            pg = _LargeFilePage()
            upload_youtube._attach_video_file(pg, vid)
            set_calls = [p for m, p in cdp_calls if m == "DOM.setFileInputFiles"]
            self.assertEqual(len(set_calls), 1)
            self.assertEqual(set_calls[0]["files"], [str(vid.resolve())])
            self.assertEqual(set_calls[0]["backendNodeId"], 42)

    def test_wait_for_upload_complete_ignores_player_volume_100_and_tracks_tail_progress(self) -> None:
        states = [
            ("Đã tải được 20% ... Còn 8 phút", ("A" * 700) + "\nâm lượng 100%\nĐã tải được 20%"),
            ("Đã tải được 65% ... Còn 3 phút", ("A" * 700) + "\nâm lượng 100%\nĐã tải được 65%"),
            ("Đã tải lên 100% ... Đang xử lý bản SD", ("A" * 700) + "\nâm lượng 100%\nĐã tải lên 100%"),
        ]
        idx = {"i": 0}

        class _ProgressPage(_FakePage):
            def __init__(self) -> None:
                super().__init__(f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}")

            def evaluate(self, script: str, *args):
                cur = states[min(idx["i"], len(states) - 1)]
                if "progress-label" in script:
                    val = cur[0]
                    idx["i"] += 1
                    return val
                if "ytcp-uploads-dialog" in script and "visit" in script:
                    return cur[1]
                if "youtu.be" in script:
                    return "https://youtu.be/abc12345678"
                if "#done-button" in script:
                    return True
                return super().evaluate(script, *args)

        pg = _ProgressPage()
        upload_youtube._wait_for_upload_complete(pg, timeout_s=5.0, stall_timeout_s=2.0)
        self.assertGreaterEqual(idx["i"], 3)

    def test_click_final_action_waits_for_inner_paper_dialog_or_scheduled_text(self) -> None:
        class _FinalizePage(_FakePage):
            def __init__(self) -> None:
                super().__init__(f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}")
                self.polls = 0

            def locator(self, selector: str):
                page_ref = self
                if "#done-button" in selector:
                    return _FakeLocator(visible=True, count_val=1)
                if selector == "body":
                    class _BodyLoc(_FakeLocator):
                        def inner_text(self, **_kwargs) -> str:
                            return "Video đã được lên lịch" if page_ref.polls >= 2 else "Chế độ hiển thị"
                    return _BodyLoc(visible=True, count_val=1)
                return _FakeLocator(visible=False, count_val=0)

            def evaluate(self, script: str, *args):
                if "tp-yt-paper-dialog#dialog" in script:
                    self.polls += 1
                    return self.polls < 2
                if "youtu.be" in script:
                    return "https://youtu.be/xyz98765432"
                return super().evaluate(script, *args)

        pg = _FinalizePage()
        url = upload_youtube._click_final_action_and_confirm(pg, "scheduled")
        self.assertEqual(url, "https://youtu.be/xyz98765432")
        self.assertGreaterEqual(pg.polls, 2)

    def test_select_or_create_playlist_warns_when_trigger_remains_placeholder(self) -> None:
        class _ChipPage(_FakePage):
            def __init__(self, chip_text: str) -> None:
                super().__init__(
                    f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                )
                self._chip_text = chip_text
                self.keyboard = types.SimpleNamespace(press=lambda *_a, **_kw: None)

            def locator(self, selector: str):
                page_ref = self
                if "ytcp-video-metadata-playlists" in selector and "dialog" not in selector:
                    class _TriggerLoc(_FakeLocator):
                        def inner_text(self, **_kwargs) -> str:
                            return page_ref._chip_text
                    return _TriggerLoc(visible=True, count_val=1)
                if any(k in selector for k in ("ytcp-playlist-dialog", "playlist", "#new-playlist-button", ".done-button", "#done-button")):
                    return _FakeLocator(visible=True, count_val=1)
                return super().locator(selector)

            def evaluate(self, script: str, *args):
                if "ytcp-playlist-dialog" in script:
                    return "selected"
                return super().evaluate(script, *args)

        placeholder_page = _ChipPage("Chọn")
        warn = upload_youtube._select_or_create_playlist(placeholder_page, "Series 1: Hydraulic Wonders")
        self.assertIsNotNone(warn)
        self.assertIn("Chọn", warn)

        confirmed_page = _ChipPage("Series 1: Hydraulic Wonders")
        self.assertIsNone(upload_youtube._select_or_create_playlist(confirmed_page, "Series 1: Hydraulic Wonders"))

    def test_ensure_playlist_on_edit_skips_saves_and_guards_channel(self) -> None:
        class _EditPlaylistPage(_FakePage):
            def __init__(self, initial_chip: str, *, ytcfg_cid: str | None = None) -> None:
                super().__init__(
                    f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                )
                self._chip = initial_chip
                self._ytcfg_cid = ytcfg_cid or upload_youtube.DEFAULT_TARGET_CHANNEL_ID
                self._selected_in_dlg = False
                self._save_disabled = True
                self.save_clicks = 0
                self.reloaded = False
                self.keyboard = types.SimpleNamespace(press=lambda *_a, **_kw: None)

            def goto(self, url: str, **_kwargs) -> None:
                self.navigated_urls.append(url)
                self.url = url

            def reload(self, **_kwargs) -> None:
                self.reloaded = True
                if self.save_clicks > 0 and self._selected_in_dlg:
                    self._chip = "Series 1: Hydraulic Wonders"

            def locator(self, selector: str):
                page_ref = self
                if selector == "ytcp-button#save" or "save|lưu" in selector.lower():
                    class _SaveLoc(_FakeLocator):
                        def get_attribute(self, name: str) -> str | None:
                            if name == "aria-disabled":
                                return "true" if page_ref._save_disabled else "false"
                            return None

                        def click(self, **_kwargs) -> None:
                            page_ref.save_clicks += 1
                            page_ref._save_disabled = True
                    return _SaveLoc(visible=True, count_val=1)
                if "ytcp-video-metadata-playlists" in selector and "dialog" not in selector:
                    class _EditTrig(_FakeLocator):
                        def inner_text(self, **_kwargs) -> str:
                            return page_ref._chip
                    return _EditTrig(visible=True, count_val=1)
                if ".done-button" in selector or "#done-button" in selector or "done|xong" in selector.lower():
                    class _DoneLoc(_FakeLocator):
                        def click(self, **_kwargs) -> None:
                            if page_ref._selected_in_dlg:
                                page_ref._chip = "Series 1: Hydraulic Wonders"
                                page_ref._save_disabled = False
                    return _DoneLoc(visible=True, count_val=1)
                if "ytcp-playlist-dialog" in selector:
                    class _DlgLoc(_FakeLocator):
                        def locator(self, sub_sel: str):
                            if "done" in sub_sel.lower():
                                return page_ref.locator(sub_sel)
                            return self
                    return _DlgLoc(visible=True, count_val=1)
                if any(k in selector for k in ("playlist", "label")):
                    return _FakeLocator(visible=True, count_val=1)
                return super().locator(selector)

            def evaluate(self, script: str, *args):
                if "#entity-name" in script:
                    # Studio's /video/<id>/edit displays the video title in #entity-name.
                    return {"name": "Some Video Title #shorts", "ytcfgId": self._ytcfg_cid}
                if "ytcp-playlist-dialog" in script:
                    self._selected_in_dlg = True
                    return "selected"
                return super().evaluate(script, *args)

        job = upload_youtube.UploadJob(
            video_path=Path("dummy.mp4"),
            title="Test",
            playlist="Series 1: Hydraulic Wonders",
        )
        with tempfile.TemporaryDirectory() as tmp:
            dbg = Path(tmp) / "dbg"
            already_ok = _EditPlaylistPage("Series 1: Hydraulic Wonders")
            self.assertIsNone(
                upload_youtube._ensure_playlist_on_edit(
                    already_ok, "vid12345678", "Series 1: Hydraulic Wonders", job=job, debug_dir=dbg
                )
            )
            self.assertEqual(already_ok.save_clicks, 0)

            needs_fix = _EditPlaylistPage("Chọn")
            self.assertIsNone(
                upload_youtube._ensure_playlist_on_edit(
                    needs_fix, "vid12345678", "Series 1: Hydraulic Wonders", job=job, debug_dir=dbg
                )
            )
            self.assertEqual(needs_fix.save_clicks, 1)
            self.assertTrue(needs_fix.reloaded)
            self.assertIn("https://studio.youtube.com/video/vid12345678/edit", needs_fix.navigated_urls)

            forbidden_pg = _EditPlaylistPage("Chọn", ytcfg_cid="UCwkuMguQsV0_FhpDhSBhiIw")
            with self.assertRaises(upload_youtube.ChannelGuardError):
                upload_youtube._ensure_playlist_on_edit(
                    forbidden_pg, "vid12345678", "Series 1: Hydraulic Wonders", job=job, debug_dir=dbg
                )
            self.assertEqual(forbidden_pg.save_clicks, 0)

    def test_upload_and_publish_subtitles_via_translations_flow_and_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            srt = root / "ep.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nPanama Canal\n", encoding="utf-8")
            dbg = root / "dbg"
            job = upload_youtube.UploadJob(
                video_path=root / "ep.mp4",
                title="Test",
                subtitles_path=srt,
            )

            class _FakeFileChooser:
                def __init__(self, page_ref) -> None:
                    self._page = page_ref

                def set_files(self, path: str) -> None:
                    self._page.uploaded_srt_paths.append(path)
                    self._page.has_cues = True

            class _TranslationsPage(_FakePage):
                def __init__(self, *, ytcfg_cid: str | None = None) -> None:
                    super().__init__(
                        f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                    )
                    self._ytcfg_cid = ytcfg_cid or upload_youtube.DEFAULT_TARGET_CHANNEL_ID
                    self.modal_open = False
                    self.menu_open = False
                    self.upload_dlg_open = False
                    self.has_cues = False
                    self.published = False
                    self.uploaded_srt_paths: list[str] = []

                def goto(self, url: str, **_kwargs) -> None:
                    self.navigated_urls.append(url)
                    self.url = url

                @contextlib.contextmanager
                def expect_file_chooser(self, **_kwargs):
                    yield types.SimpleNamespace(value=_FakeFileChooser(self))

                def locator(self, selector: str):
                    page_ref = self
                    if "#m2-editor-button" in selector:
                        class _M2Btn(_FakeLocator):
                            def get_attribute(self, name: str) -> str | None:
                                return "false" if name == "aria-disabled" else None

                            def click(self, **_kwargs) -> None:
                                page_ref.modal_open = True
                        return _M2Btn(visible=True, count_val=1)
                    if "tp-yt-paper-spinner-lite" in selector:
                        return _FakeLocator(visible=False, count_val=0)
                    if "#more-actions-menu" in selector:
                        class _MoreMenu(_FakeLocator):
                            def click(self, **_kwargs) -> None:
                                page_ref.menu_open = True
                        return _MoreMenu(visible=page_ref.modal_open, count_val=int(page_ref.modal_open))
                    if "upload file" in selector.lower() or "tải tệp lên" in selector.lower() or "tp-yt-paper-item" in selector:
                        class _UploadItem(_FakeLocator):
                            def click(self, **_kwargs) -> None:
                                page_ref.upload_dlg_open = True
                        return _UploadItem(visible=page_ref.menu_open, count_val=int(page_ref.menu_open))
                    if "continue" in selector.lower() or "tiếp tục" in selector.lower():
                        return _FakeLocator(visible=page_ref.upload_dlg_open, count_val=int(page_ref.upload_dlg_open))
                    if "#publish-button" in selector:
                        class _PubBtn(_FakeLocator):
                            def get_attribute(self, name: str) -> str | None:
                                if name == "aria-disabled":
                                    return "false" if page_ref.has_cues else "true"
                                return None

                            def click(self, **_kwargs) -> None:
                                page_ref.published = True
                                page_ref.modal_open = False
                        return _PubBtn(visible=page_ref.modal_open and page_ref.has_cues, count_val=1)
                    if "ytve-captions-editor-modal" in selector:
                        return _FakeLocator(visible=page_ref.modal_open, count_val=int(page_ref.modal_open))
                    if "tp-yt-paper-dialog" in selector:
                        return _FakeLocator(visible=page_ref.upload_dlg_open, count_val=int(page_ref.upload_dlg_open))
                    return super().locator(selector)

                def evaluate(self, script: str, *args):
                    if "#entity-name" in script:
                        return {"name": None, "ytcfgId": self._ytcfg_cid}
                    if "đang tạo phụ đề tự động" in script.lower():
                        self._gen_polls = getattr(self, "_gen_polls", 0) + 1
                        return self._gen_polls < 2
                    if "ytve-captions-editor-modal textarea" in script:
                        return self.has_cues
                    return super().evaluate(script, *args)

                def reload(self, **_kwargs) -> None:
                    self.reloads = getattr(self, "reloads", 0) + 1

            ok_pg = _TranslationsPage()
            warn = upload_youtube._upload_and_publish_subtitles_via_translations(
                ok_pg, "CjMd2hiWWww", srt, job=job, debug_dir=dbg
            )
            self.assertIsNone(warn)
            self.assertTrue(ok_pg.published)
            self.assertEqual(getattr(ok_pg, "reloads", 0), 1)
            self.assertEqual(ok_pg.uploaded_srt_paths, [str(srt)])
            self.assertIn("https://studio.youtube.com/video/CjMd2hiWWww/translations", ok_pg.navigated_urls)

            bad_pg = _TranslationsPage(ytcfg_cid="UCwkuMguQsV0_FhpDhSBhiIw")
            with self.assertRaises(upload_youtube.ChannelGuardError):
                upload_youtube._upload_and_publish_subtitles_via_translations(
                    bad_pg, "CjMd2hiWWww", srt, job=job, debug_dir=dbg
                )
            self.assertFalse(bad_pg.published)

    def test_run_upload_triggers_playlist_edit_and_translations_fallbacks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vid = root / "ep.mp4"
            vid.write_bytes(b"mp4bytes")
            srt = root / "ep.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nHello\n", encoding="utf-8")
            job = upload_youtube.UploadJob(
                video_path=vid,
                title="Test Fallbacks",
                subtitles_path=srt,
                visibility="scheduled",
                schedule_at="2026-12-19T22:00:00+07:00",
                playlist="Series 1: Hydraulic Wonders",
            )

            for tr_return, expected_warnings in (
                (None, []),
                ("Subtitles /translations fallback failed: timeout", [
                    "Subtitles dialog did not open.",
                    "Subtitles /translations fallback failed: timeout",
                ]),
            ):
                fake_page = _FakePage(
                    f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                    studio_controls=True,
                    upload_surface=True,
                )
                fake_ctx = _FakeContext(fake_page)
                fake_browser = _FakeBrowser(fake_ctx)

                class _FakeSyncPlaywright:
                    def __init__(self) -> None:
                        self.chromium = types.SimpleNamespace(
                            connect_over_cdp=lambda *_args, **_kwargs: fake_browser
                        )

                    def __enter__(self):
                        return self

                    def __exit__(self, *_args):
                        return False

                cdp_url = f"http://{browser_session.DEFAULT_CDP_HOST}:{browser_session.DEFAULT_CDP_PORT}"
                fake_pw_mod = types.SimpleNamespace(sync_playwright=lambda: _FakeSyncPlaywright())

                edit_fb = mock.MagicMock(return_value=None)
                tr_fb = mock.MagicMock(return_value=tr_return)

                with contextlib.ExitStack() as stack:
                    stack.enter_context(mock.patch.object(browser_session, "ensure_attached_cdp", return_value=cdp_url))
                    stack.enter_context(mock.patch.dict(sys.modules, {"playwright": types.SimpleNamespace(sync_api=fake_pw_mod), "playwright.sync_api": fake_pw_mod}))
                    stack.enter_context(mock.patch.object(upload_youtube, "open_upload_dialog", return_value="create_menu"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_attach_video_file"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_wait_for_details_surface"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_fill_title_and_description"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_select_not_made_for_kids"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_select_or_create_playlist", return_value="Playlist did not register (Chọn)"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_verify_playlist_chip", return_value=(False, "Chọn")))
                    stack.enter_context(mock.patch.object(upload_youtube, "_open_show_more_and_fill_tags"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_advance_wizard_step"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_handle_subtitles_upload", return_value="Subtitles dialog did not open."))
                    stack.enter_context(mock.patch.object(upload_youtube, "_select_visibility"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_wait_for_upload_complete"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_click_final_action_and_confirm", return_value="https://youtu.be/vid999XYZ12"))
                    stack.enter_context(mock.patch.object(upload_youtube, "_ensure_playlist_on_edit", edit_fb))
                    stack.enter_context(mock.patch.object(upload_youtube, "_upload_and_publish_subtitles_via_translations", tr_fb))
                    result = upload_youtube.run_upload(job, debug_dir=root / "dbg")

                self.assertTrue(result["playlist_fallback_used"])
                self.assertTrue(result["subtitles_fallback_used"])
                self.assertEqual(result["warnings"], expected_warnings)
                edit_fb.assert_called_once()
                tr_fb.assert_called_once()

    def test_upload_thumbnail_size_limit_readback_phone_and_edit_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vid = root / "ep.mp4"
            vid.write_bytes(b"mp4bytes")
            too_big = root / "huge.png"
            too_big.write_bytes(b"\x89PNG" + (b"0" * (upload_youtube.MAX_THUMBNAIL_BYTES + 16)))

            bad_job = upload_youtube.UploadJob(
                video_path=vid,
                title="Too Big Thumb",
                thumbnail_path=too_big,
            )
            with self.assertRaises(upload_youtube.NonRetryableUploadError):
                upload_youtube.validate_upload_job(bad_job)

            ok_thumb = root / "thumb.jpg"
            ok_thumb.write_bytes(b"\xff\xd8\xff\xe0" + (b"1" * 1024))
            self.assertFalse(bad_job.allow_create_playlist)

            class _ThumbPage(_FakePage):
                def __init__(self, state_seq: list[dict], *, ytcfg_cid: str | None = None) -> None:
                    super().__init__(
                        f"https://studio.youtube.com/channel/{upload_youtube.DEFAULT_TARGET_CHANNEL_ID}",
                    )
                    self._seq = list(state_seq)
                    self._idx = 0
                    self._ytcfg_cid = ytcfg_cid or upload_youtube.DEFAULT_TARGET_CHANNEL_ID
                    self.set_files_calls: list[str] = []
                    self.save_clicks = 0
                    self._save_disabled = True
                    self.reloaded = False

                def goto(self, url: str, **_kwargs) -> None:
                    self.navigated_urls.append(url)
                    self.url = url

                def reload(self, **_kwargs) -> None:
                    self.reloaded = True

                def locator(self, selector: str):
                    page_ref = self
                    if "input" in selector and "file" in selector:
                        class _FileLoc(_FakeLocator):
                            def set_input_files(self, path: str, **_kwargs) -> None:
                                page_ref.set_files_calls.append(path)
                                page_ref._save_disabled = False
                        return _FileLoc(visible=True, count_val=1)
                    if selector == "ytcp-button#save" or "save|lưu" in selector.lower():
                        class _SaveLoc(_FakeLocator):
                            def get_attribute(self, name: str) -> str | None:
                                return "true" if (name == "aria-disabled" and page_ref._save_disabled) else "false"

                            def click(self, **_kwargs) -> None:
                                page_ref.save_clicks += 1
                                page_ref._save_disabled = True
                        return _SaveLoc(visible=True, count_val=1)
                    if "ytcp-video-thumbnail-uploader" in selector or "ytcp-thumbnail-uploader" in selector:
                        return _FakeLocator(visible=True, count_val=1)
                    return super().locator(selector)

                def evaluate(self, script: str, *args):
                    if "#entity-name" in script:
                        return {"name": "Video Title", "ytcfgId": self._ytcfg_cid}
                    if "naturalWidth" in script:
                        cur = self._seq[min(self._idx, len(self._seq) - 1)]
                        self._idx += 1
                        return cur
                    return super().evaluate(script, *args)

            # Rejection toast raises NonRetryableUploadError
            rejected_pg = _ThumbPage([{"status": "rejected", "error": "File is bigger than 2MB"}])
            with self.assertRaises(upload_youtube.NonRetryableUploadError):
                upload_youtube._upload_thumbnail(rejected_pg, ok_thumb, debug_dir=root / "dbg")

            # Phone verification prompt raises NonRetryableUploadError
            phone_pg = _ThumbPage([{"status": "phone_verification"}])
            with self.assertRaises(upload_youtube.NonRetryableUploadError):
                upload_youtube._upload_thumbnail(phone_pg, ok_thumb, debug_dir=root / "dbg")

            # Readback failure (naturalWidth 0) raises RuntimeError
            with mock.patch.object(upload_youtube.time, "monotonic", side_effect=[0.0, 0.0, 20.0]):
                pending_pg = _ThumbPage([{"status": "pending", "naturalWidth": 0, "naturalHeight": 0}])
                with self.assertRaises(RuntimeError):
                    upload_youtube._upload_thumbnail(pending_pg, ok_thumb, debug_dir=root / "dbg")

            # Happy path on /edit + Channel Guard enforcement
            ok_job = upload_youtube.UploadJob(video_path=vid, title="Update", thumbnail_path=ok_thumb)
            edit_ok = _ThumbPage([
                {"status": "pending", "naturalWidth": 0, "naturalHeight": 0},
                {"status": "ok", "naturalWidth": 1280, "naturalHeight": 720, "src": "blob:thumb"},
                {"status": "ok", "naturalWidth": 320, "naturalHeight": 180, "src": "https://i9.ytimg.com/vi/AXRdAAckoR8/mqdefault.jpg?v=999"},
            ])
            res = upload_youtube._upload_thumbnail_on_edit(
                edit_ok, "AXRdAAckoR8", ok_thumb, job=ok_job, debug_dir=root / "dbg"
            )
            self.assertEqual(res["status"], "thumbnail_updated")
            self.assertEqual(res["natural_width"], 320)
            self.assertEqual(edit_ok.save_clicks, 1)
            self.assertTrue(edit_ok.reloaded)

            bad_guard = _ThumbPage([], ytcfg_cid="UCwkuMguQsV0_FhpDhSBhiIw")
            with self.assertRaises(upload_youtube.ChannelGuardError):
                upload_youtube._upload_thumbnail_on_edit(
                    bad_guard, "AXRdAAckoR8", ok_thumb, job=ok_job, debug_dir=root / "dbg"
                )
            self.assertEqual(bad_guard.save_clicks, 0)

            # CLI flags --update-thumbnail, --playlist-id, --allow-create-playlist
            args = upload_youtube.build_arg_parser().parse_args([
                "--video", str(vid),
                "--title", "Cli Flag Check",
                "--playlist", "Series 1: Hydraulic Wonders",
                "--playlist-id", "PL_TEST_123",
                "--allow-create-playlist",
            ])
            built = upload_youtube.build_job_from_args(args)
            self.assertEqual(built.playlist_id, "PL_TEST_123")
            self.assertTrue(built.allow_create_playlist)

            upd_args = upload_youtube.build_arg_parser().parse_args([
                "--update-thumbnail", "AXRdAAckoR8",
                "--thumbnail", str(ok_thumb),
                "--dry-run",
                "--json",
            ])
            self.assertEqual(upd_args.update_thumbnail, "AXRdAAckoR8")


class TestBrowserSessionLaunchFlags(unittest.TestCase):
    def test_chrome_launch_flags_mute_audio_by_default(self) -> None:
        self.assertIn("--mute-audio", browser_session._CHROME_LAUNCH_FLAGS)


if __name__ == "__main__":
    unittest.main()
