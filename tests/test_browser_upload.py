"""Offline unit tests for tools/browser_session.py and tools/upload_youtube.py."""

from __future__ import annotations

import argparse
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
    def __init__(self, visible: bool = False, count_val: int = 0) -> None:
        self._visible = visible
        self._count = count_val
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

    def is_visible(self, **_kwargs) -> bool:
        return self._visible

    def count(self) -> int:
        return self._count

    def scroll_into_view_if_needed(self, **_kwargs) -> None:
        return None

    def click(self, **_kwargs) -> None:
        return None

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
    ) -> None:
        self.url = url
        self._visible = visible_selectors or set()
        self._has_password = has_password
        self._challenge_text = challenge_text
        self._studio_controls = studio_controls
        self._upload_surface = upload_surface
        self.closed = False
        self.navigated_urls: list[str] = []

    def goto(self, url: str, **_kwargs) -> None:
        self.navigated_urls.append(url)

    def wait_for_timeout(self, _ms: int) -> None:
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

    def evaluate(self, script: str, *args) -> bool:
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
                "https://studio.youtube.com/channel/UCmock",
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


if __name__ == "__main__":
    unittest.main()
