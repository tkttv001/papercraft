"""Offline unit tests for tools/update_youtube_channel.py."""

from __future__ import annotations

import argparse
import json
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
from tools import update_youtube_channel as uyc  # noqa: E402


def _make_profile_payload(
    *,
    avatar_name: str = "avatar.png",
    banner_name: str = "banner.png",
) -> dict[str, object]:
    return {
        "target_channel_name": "The Silent Chronicler",
        "target_handle_hint": "@TheSilentChronicler-l9e",
        "forbidden_channel_ids": ["UCwkuMguQsV0_FhpDhSBhiIw"],
        "new_name": "Folded Systems",
        "handle_candidates": [
            "FoldedSystems",
            "@FoldedSystemsHQ",
            " @FoldedSystems ",
            "@FoldedSystemsStudio",
        ],
        "description": "How do cities, canals, transit networks, and megastructures actually work?",
        "country": "United States",
        "country_vi": "Hoa Kỳ",
        "keywords": "urban planning, civil engineering, miniature systems",
        "video_language": "English (United States)",
        "video_language_vi": "Tiếng Anh (Hoa Kỳ)",
        "title_language": "English (United States)",
        "title_language_vi": "Tiếng Anh (Hoa Kỳ)",
        "category": "Education",
        "category_vi": "Giáo dục",
        "not_for_kids": True,
        "avatar_path": avatar_name,
        "banner_path": banner_name,
    }


def _create_profile_fixture(root: Path, *, with_assets: bool = True) -> Path:
    if with_assets:
        (root / "avatar.png").write_bytes(b"\x89PNG\r\n\x1a\navatar")
        (root / "banner.png").write_bytes(b"\x89PNG\r\n\x1a\nbanner")
    cfg_path = root / "channel-profile.json"
    cfg_path.write_text(json.dumps(_make_profile_payload(), indent=2), encoding="utf-8")
    return cfg_path


class TestConfigLoaderAndValidator(unittest.TestCase):
    def test_load_profile_resolves_relative_assets_and_normalizes_handles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = _create_profile_fixture(root, with_assets=True)
            profile = uyc.load_channel_profile(cfg_path, require_assets=True)

            self.assertEqual(profile.target_channel_name, "The Silent Chronicler")
            self.assertEqual(profile.target_handle_hint, "@TheSilentChronicler-l9e")
            self.assertEqual(profile.forbidden_channel_ids, ["UCwkuMguQsV0_FhpDhSBhiIw"])
            self.assertEqual(profile.new_name, "Folded Systems")
            self.assertEqual(
                profile.handle_candidates,
                ["@FoldedSystems", "@FoldedSystemsHQ", "@FoldedSystemsStudio"],
            )
            self.assertEqual(profile.avatar_path, (root / "avatar.png").resolve())
            self.assertEqual(profile.banner_path, (root / "banner.png").resolve())
            self.assertTrue(profile.not_for_kids)

    def test_load_profile_fails_when_required_assets_missing_on_apply(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = _create_profile_fixture(root, with_assets=False)

            profile_dry = uyc.load_channel_profile(cfg_path, require_assets=False)
            self.assertEqual(profile_dry.new_name, "Folded Systems")

            with self.assertRaises(FileNotFoundError):
                uyc.load_channel_profile(cfg_path, require_assets=True)

    def test_load_profile_rejects_empty_required_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = _make_profile_payload()
            payload["new_name"] = "   "
            cfg_path = root / "channel-profile.json"
            cfg_path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaises(ValueError):
                uyc.load_channel_profile(cfg_path, require_assets=False)

    def test_load_profile_rejects_missing_config_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                uyc.load_channel_profile(Path(tmp) / "missing.json", require_assets=False)


class TestHardChannelGuard(unittest.TestCase):
    def test_rejects_forbidden_channel_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = _create_profile_fixture(Path(tmp), with_assets=False)
            profile = uyc.load_channel_profile(cfg_path, require_assets=False)

            with self.assertRaises(RuntimeError) as ctx:
                uyc.verify_channel_guard(
                    active_channel_id="UCwkuMguQsV0_FhpDhSBhiIw",
                    active_channel_name="The Silent Chronicler",
                    profile=profile,
                )
            self.assertIn("UCwkuMguQsV0_FhpDhSBhiIw", str(ctx.exception))

    def test_rejects_missing_channel_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = _create_profile_fixture(Path(tmp), with_assets=False)
            profile = uyc.load_channel_profile(cfg_path, require_assets=False)

            for bad_id in (None, "", "   "):
                with self.assertRaises(RuntimeError):
                    uyc.verify_channel_guard(
                        active_channel_id=bad_id,
                        active_channel_name="The Silent Chronicler",
                        profile=profile,
                    )

    def test_rejects_wrong_channel_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = _create_profile_fixture(Path(tmp), with_assets=False)
            profile = uyc.load_channel_profile(cfg_path, require_assets=False)

            with self.assertRaises(RuntimeError) as ctx:
                uyc.verify_channel_guard(
                    active_channel_id="UC_SAFE_TARGET_123456",
                    active_channel_name="trí tải",
                    profile=profile,
                )
            self.assertIn("trí tải", str(ctx.exception))

    def test_accepts_target_name_or_new_name_when_channel_id_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = _create_profile_fixture(Path(tmp), with_assets=False)
            profile = uyc.load_channel_profile(cfg_path, require_assets=False)

            uyc.verify_channel_guard(
                active_channel_id="UC_SAFE_TARGET_123456",
                active_channel_name="The Silent Chronicler",
                profile=profile,
            )
            uyc.verify_channel_guard(
                active_channel_id="UC_SAFE_TARGET_123456",
                active_channel_name="Folded Systems",
                profile=profile,
            )


class TestHandleNormalization(unittest.TestCase):
    def test_normalize_handle_and_dedupe(self) -> None:
        self.assertEqual(uyc.normalize_handle("FoldedSystems"), "@FoldedSystems")
        self.assertEqual(uyc.normalize_handle("  @FoldedSystemsHQ  "), "@FoldedSystemsHQ")
        self.assertEqual(uyc.normalize_handle("@@DoubleAt"), "@DoubleAt")
        with self.assertRaises(ValueError):
            uyc.normalize_handle("   ")
        with self.assertRaises(ValueError):
            uyc.normalize_handle("@")

        candidates = uyc.normalize_handle_candidates(
            ["FoldedSystems", "@foldedsystems", "@FoldedSystemsHQ", "FoldedSystemsTV"]
        )
        self.assertEqual(
            candidates,
            ["@FoldedSystems", "@FoldedSystemsHQ", "@FoldedSystemsTV"],
        )

    def test_handle_rejects_whitespace_and_keywords_and_option_matching(self) -> None:
        with self.assertRaises(ValueError):
            uyc.normalize_handle("@Folded Systems")

        self.assertEqual(
            uyc.parse_keywords_list("urban planning, Civil Engineering, urban planning , smart cities"),
            ["urban planning", "Civil Engineering", "smart cities"],
        )
        self.assertEqual(
            uyc.match_option_label(
                ["Tiếng Anh", "Tiếng Anh (Hoa Kỳ)", "Tiếng Anh (Úc)"],
                ["Tiếng Anh (Hoa Kỳ)", "English (United States)"],
            ),
            "Tiếng Anh (Hoa Kỳ)",
        )
        self.assertEqual(
            uyc.match_option_label(
                ["Education", "Entertainment"],
                ["Giáo dục", "Education"],
            ),
            "Education",
        )
        self.assertIsNone(uyc.match_option_label(["Việt Nam"], ["Hoa Kỳ", "United States"]))


class TestCLIAndMockedCDPLifecycle(unittest.TestCase):
    def test_cli_help_exit_zero(self) -> None:
        commands = [
            [sys.executable, str(REPO_ROOT / "tools" / "update_youtube_channel.py"), "--help"],
            [sys.executable, "-m", "tools.update_youtube_channel", "--help"],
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
            self.assertIn("--config", proc.stdout)
            self.assertIn("--dry-run", proc.stdout)
            self.assertIn("--apply", proc.stdout)

    def test_arg_parser_flags(self) -> None:
        parser = uyc.build_arg_parser()
        args = parser.parse_args(
            ["--config", "branding/folded-systems/channel-profile.json", "--dry-run", "--port", "9225", "--json"]
        )
        self.assertTrue(args.dry_run)
        self.assertFalse(args.apply)
        self.assertEqual(args.port, 9225)
        self.assertTrue(args.json)

        with self.assertRaises(SystemExit):
            parser.parse_args(
                ["--config", "x.json", "--dry-run", "--apply"]
            )

    def test_dry_run_cdp_lifecycle_never_closes_context(self) -> None:
        class _FakePage:
            def __init__(self) -> None:
                self.url = "https://studio.youtube.com/channel/UC_TARGET_001"
                self.closed = False

            def close(self) -> None:
                self.closed = True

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

        class _FakeBrowser:
            def __init__(self, ctx: _FakeContext) -> None:
                self.contexts = [ctx]
                self.closed = False

            def close(self) -> None:
                self.closed = True

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = _create_profile_fixture(root, with_assets=True)
            profile = uyc.load_channel_profile(cfg_path, require_assets=True)

            fake_page = _FakePage()
            fake_ctx = _FakeContext(fake_page)
            fake_browser = _FakeBrowser(fake_ctx)

            class _FakeSyncPlaywright:
                def __init__(self) -> None:
                    self.chromium = types.SimpleNamespace(
                        connect_over_cdp=lambda *_a, **_kw: fake_browser
                    )

                def __enter__(self):
                    return self

                def __exit__(self, *_a):
                    return False

            cdp_url = f"http://{browser_session.DEFAULT_CDP_HOST}:{browser_session.DEFAULT_CDP_PORT}"
            fake_pw_mod = types.SimpleNamespace(sync_playwright=lambda: _FakeSyncPlaywright())
            with (
                mock.patch.object(browser_session, "ensure_attached_cdp", return_value=cdp_url),
                mock.patch.object(
                    uyc,
                    "ensure_target_channel_active",
                    return_value=("UC_TARGET_001", "The Silent Chronicler"),
                ),
                mock.patch.dict(
                    sys.modules,
                    {
                        "playwright": types.SimpleNamespace(sync_api=fake_pw_mod),
                        "playwright.sync_api": fake_pw_mod,
                    },
                ),
            ):
                result = uyc.run_channel_update(
                    profile,
                    apply_changes=False,
                    port=browser_session.DEFAULT_CDP_PORT,
                    debug_dir=root / "debug",
                )

            self.assertEqual(result["channel_id"], "UC_TARGET_001")
            self.assertEqual(result["old_name"], "The Silent Chronicler")
            self.assertEqual(result["new_name"], "Folded Systems")
            self.assertTrue(result["dry_run"])
            self.assertFalse(result["published"])
            self.assertFalse(result["settings_saved"])
            self.assertEqual(fake_ctx.new_page_calls, 1)
            self.assertTrue(fake_page.closed)
            self.assertFalse(fake_ctx.closed)
            self.assertTrue(fake_browser.closed)


if __name__ == "__main__":
    unittest.main()
