"""Gemini Web ("Tạo nhạc" / Lyria 3.5) CDP music generator & 5-tier audio extractor.

Supports both direct CLI execution (``python tools/gemini_music.py ...``) and
module import (``python -m tools.gemini_music``), attaching over CDP to the
persistent system Chrome ``life`` profile via ``tools.browser_session.ensure_attached_cdp``.

Never launches Playwright's bundled Chromium and never calls ``context.close()``
on the shared CDP profile — only closes the temporary tabs it opens.
"""

from __future__ import annotations

import argparse
import array
import asyncio
import base64
import concurrent.futures
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Mapping, Sequence
import uuid
import wave

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import browser_session  # noqa: E402
from tools.browser_session import DEFAULT_CDP_PORT  # noqa: E402

DEFAULT_PROFILE = "life"
GEMINI_APP_URL = "https://gemini.google.com/app"
DEFAULT_DEBUG_DIR = REPO_ROOT / ".upload-debug" / "gemini-music"

DEFAULT_GENERATION_TIMEOUT_S = 300.0
MAX_GENERATION_TIMEOUT_S = 360.0
DEFAULT_POLL_INTERVAL_S = 1.0
DEFAULT_MIN_AUDIO_BYTES = 10_000
DEFAULT_MIN_WAVE_RMS = 1e-4
DEFAULT_MAX_ATTEMPTS = 3
MAX_PROMPT_CHARS = 520

VALID_GEMINI_MUSIC_GENRES: tuple[str, ...] = (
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

VALID_DURATIONS: tuple[str, ...] = ("short", "standard")
VALID_VOCALS: tuple[str, ...] = ("instrumental", "with_vocals", "custom")
VALID_AUDIO_FORMATS: tuple[str, ...] = ("wav", "mp3")


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class GeminiMusicError(RuntimeError):
    """Base error raised when Gemini Web music generation or extraction fails."""

    def __init__(
        self,
        message: str,
        *,
        recoverable: bool = True,
        is_blueprint: bool = False,
        debug_artifacts: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.recoverable = recoverable
        self.is_blueprint = is_blueprint
        self.debug_artifacts = debug_artifacts or {}


class NonRetryableGeminiMusicError(GeminiMusicError):
    """Fail-fast error that should not be retried with prompt rewriting."""

    def __init__(
        self,
        message: str,
        *,
        debug_artifacts: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message, recoverable=False, debug_artifacts=debug_artifacts)


class LoginRequiredError(NonRetryableGeminiMusicError):
    """Raised when the Chrome profile is not signed into Google/Gemini."""


class ChallengeBlockedError(NonRetryableGeminiMusicError):
    """Raised when Google/Gemini shows a CAPTCHA, verification, or service restriction."""


class QuotaExhaustedError(NonRetryableGeminiMusicError):
    """Raised when Gemini music generation quota or rate limit is exhausted."""


class PolicyRefusalError(GeminiMusicError):
    """Raised when Gemini refuses a music prompt due to policy/safety limits."""

    def __init__(
        self,
        message: str,
        *,
        recoverable: bool = True,
        debug_artifacts: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            message,
            recoverable=recoverable,
            is_blueprint=False,
            debug_artifacts=debug_artifacts,
        )


# ---------------------------------------------------------------------------
# Bilingual VN/EN Selectors & Regex Maps
# ---------------------------------------------------------------------------

DURATION_TRIGGER_SELECTORS: tuple[str, ...] = (
    'button:has-text("Thời lượng")',
    'button:has-text("Length")',
    'button:has-text("Duration")',
    'button[aria-label*="Thời lượng" i]',
    'button[aria-label*="Length" i]',
    'button[aria-label*="Duration" i]',
    'button:has-text("Ngắn")',
    'button:has-text("Short")',
    'button:has-text("Tiêu chuẩn")',
    'button:has-text("Standard")',
    '[role="button"]:has-text("Thời lượng")',
    '[role="button"]:has-text("Length")',
    '[role="button"]:has-text("Duration")',
    '[role="button"]:has-text("Ngắn")',
    'input-area-v2 button:has-text("Thời lượng")',
    'rich-textarea ~ * button:has-text("Thời lượng")',
    'input-area-v2 button:has-text("Ngắn")',
    'rich-textarea ~ * button:has-text("Ngắn")',
    'input-area-v2 button:has-text("Duration")',
    'input-area-v2 button:has-text("Short")',
    'input-area-v2 button:has-text("Tiêu chuẩn")',
    'rich-textarea ~ * button:has-text("Tiêu chuẩn")',
    'input-area-v2 [role="button"]:has-text("Tiêu chuẩn")',
    'input-area-v2 button:has-text("Standard")',
    'rich-textarea ~ * button:has-text("Standard")',
)

VOCALS_TRIGGER_SELECTORS: tuple[str, ...] = (
    'input-area-v2 button:has-text("Không lời")',
    'input-area-v2 button:has-text("Có giọng hát")',
    'input-area-v2 button:has-text("Có lời")',
    'input-area-v2 button:has-text("Instrumental")',
    'input-area-v2 button:has-text("Vocals")',
    'input-area-v2 button:has-text("With vocals")',
    'input-area-v2 button:has-text("With lyrics")',
    'rich-textarea ~ * button:has-text("Không lời")',
    'rich-textarea ~ * button:has-text("Có giọng hát")',
    'rich-textarea ~ * button:has-text("With vocals")',
    'rich-textarea ~ * button:has-text("With lyrics")',
    'button[aria-label*="giọng hát" i]',
    'button[aria-label*="vocal" i]',
    'button[aria-label*="lyric" i]',
    'button:has-text("Không lời")',
    'button:has-text("Có giọng hát")',
    'button:has-text("Có lời")',
    'button:has-text("Instrumental")',
    'button:has-text("Vocals")',
    'button:has-text("With vocals")',
    'button:has-text("With lyrics")',
)

GENRE_TRIGGER_SELECTORS: tuple[str, ...] = (
    'input-area-v2 button:has-text("Thể loại")',
    'input-area-v2 button:has-text("Genre")',
    'input-area-v2 button:has-text("Nhạc điện ảnh")',
    'input-area-v2 button:has-text("Cinematic")',
    'rich-textarea ~ * button:has-text("Thể loại")',
    'rich-textarea ~ * button:has-text("Genre")',
    'rich-textarea ~ * button:has-text("Nhạc điện ảnh")',
    'rich-textarea ~ * button:has-text("Cinematic")',
    'button[aria-label*="Thể loại" i]',
    'button[aria-label*="Genre" i]',
    'button:has-text("Thể loại")',
    'button:has-text("Genre")',
    'button:has-text("Nhạc điện ảnh")',
    'button:has-text("Cinematic")',
    'input-area-v2 .input-companion-chips-container button:has-text("Lo-fi")',
    'input-area-v2 .input-companion-chips-container button:has-text("Ambient")',
    'input-area-v2 .input-companion-chips-container button:has-text("Cổ điển")',
    'input-area-v2 .input-companion-chips-container button:has-text("Classical")',
    'input-area-v2 .input-companion-chips-container button:has-text("Acoustic")',
    'input-area-v2 .input-companion-chips-container button:has-text("Nhạc dân gian")',
    'input-area-v2 .input-companion-chips-container button:has-text("Folk")',
)

DURATION_OPTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "short": re.compile(r"\b(ngắn|short|30\s*(giây|s|sec)|30-second)\b", re.IGNORECASE),
    "standard": re.compile(r"\b(tiêu chuẩn|standard|3\s*(phút|m|min)|3-minute)\b", re.IGNORECASE),
}

DURATION_VERIFY_PATTERNS: dict[str, re.Pattern[str]] = {
    "short": re.compile(r"\b(ngắn|short|30s|30\s*giây)\b", re.IGNORECASE),
    "standard": re.compile(r"\b(tiêu chuẩn|standard|3m|3\s*phút)\b", re.IGNORECASE),
}

DURATION_MENU_OPEN_PATTERN = re.compile(
    r"thời lượng|ngắn|tiêu chuẩn|duration|short|standard|30\s*giây",
    re.IGNORECASE,
)

VOCALS_OPTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "instrumental": re.compile(r"\b(không lời|instrumental)\b", re.IGNORECASE),
    "with_vocals": re.compile(r"\b(có lời|có giọng hát|with vocals|with lyrics)\b", re.IGNORECASE),
    "custom": re.compile(r"\b(tuỳ chỉnh|tùy chỉnh|custom)\b", re.IGNORECASE),
}

VOCALS_MENU_OPEN_PATTERN = re.compile(
    r"không lời|có lời|giọng hát|vocals|instrumental",
    re.IGNORECASE,
)

GENRE_OPTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "Nhạc điện ảnh": re.compile(r"nhạc điện ảnh|cinematic|soundtrack", re.IGNORECASE),
    "Lo-fi": re.compile(r"lo-fi|lofi", re.IGNORECASE),
    "Ambient": re.compile(r"ambient", re.IGNORECASE),
    "Nhạc dân gian": re.compile(r"nhạc dân gian|folk", re.IGNORECASE),
    "Cổ điển": re.compile(r"cổ điển|classical", re.IGNORECASE),
    "Acoustic": re.compile(r"acoustic", re.IGNORECASE),
    "Điện tử": re.compile(r"điện tử|electronic", re.IGNORECASE),
    "Rock": re.compile(r"\brock\b", re.IGNORECASE),
    "Pop": re.compile(r"(?<![a-z-])\bpop\b", re.IGNORECASE),
    "Hip Hop và Rap": re.compile(r"hip\s*hop|rap", re.IGNORECASE),
    "Jazz và Blues": re.compile(r"jazz|blues", re.IGNORECASE),
    "Đồng quê": re.compile(r"đồng quê|country", re.IGNORECASE),
    "Nhạc K-pop": re.compile(r"nhạc k-pop|k-pop|kpop", re.IGNORECASE),
    "Latinh": re.compile(r"latinh|latin", re.IGNORECASE),
    "Afrobeat": re.compile(r"afrobeat", re.IGNORECASE),
    "Reggae": re.compile(r"reggae", re.IGNORECASE),
    "Tuỳ chỉnh": re.compile(r"tuỳ chỉnh|tùy chỉnh|custom", re.IGNORECASE),
}

GENRE_MENU_OPEN_PATTERN = re.compile(
    r"thể loại|genre|nhạc điện ảnh|cinematic|lo-fi|ambient|cổ điển|classical",
    re.IGNORECASE,
)

GENRE_ALIAS_TO_CANONICAL: dict[str, str] = {
    "nhạc điện ảnh": "Nhạc điện ảnh",
    "cinematic": "Nhạc điện ảnh",
    "soundtrack": "Nhạc điện ảnh",
    "lo-fi": "Lo-fi",
    "lofi": "Lo-fi",
    "ambient": "Ambient",
    "nhạc dân gian": "Nhạc dân gian",
    "folk": "Nhạc dân gian",
    "cổ điển": "Cổ điển",
    "classical": "Cổ điển",
    "acoustic": "Acoustic",
    "điện tử": "Điện tử",
    "electronic": "Điện tử",
    "edm": "Điện tử",
    "rock": "Rock",
    "pop": "Pop",
    "hip hop và rap": "Hip Hop và Rap",
    "hip hop": "Hip Hop và Rap",
    "hip-hop": "Hip Hop và Rap",
    "rap": "Hip Hop và Rap",
    "jazz và blues": "Jazz và Blues",
    "jazz": "Jazz và Blues",
    "blues": "Jazz và Blues",
    "đồng quê": "Đồng quê",
    "country": "Đồng quê",
    "nhạc k-pop": "Nhạc K-pop",
    "k-pop": "Nhạc K-pop",
    "kpop": "Nhạc K-pop",
    "latinh": "Latinh",
    "latin": "Latinh",
    "afrobeat": "Afrobeat",
    "reggae": "Reggae",
    "tuỳ chỉnh": "Tuỳ chỉnh",
    "tùy chỉnh": "Tuỳ chỉnh",
    "custom": "Tuỳ chỉnh",
}

GEMINI_EDITOR_SELECTORS: tuple[str, ...] = (
    "rich-textarea .ql-editor[contenteditable='true']",
    ".ql-editor[contenteditable='true']",
    'div[data-test-id="prompt-input"][role="textbox"]',
    '[data-test-id="prompt-input"][contenteditable="true"]',
    'div[role="textbox"][aria-label="Enter a prompt for Gemini"]',
    'div[role="textbox"][aria-label="Nhập câu lệnh cho Gemini"]',
    'div[role="textbox"][aria-label*="Gemini" i]',
    'div.ql-editor[role="textbox"]',
    'div[contenteditable="true"][role="textbox"]',
    'rich-textarea div[contenteditable="true"]',
    'rich-textarea [role="textbox"]',
    '[role="textbox"][contenteditable="true"]',
)

GEMINI_SEND_BUTTON_SELECTORS: tuple[str, ...] = (
    "gem-icon-button.send-button.submit button",
    "gem-icon-button.send-button.submit",
    "gem-icon-button.send-button:not(.stop) button",
    "gem-icon-button.send-button:not(.stop)",
    "button.send-button:not(.stop)",
    'button[data-test-id="send-button"]',
    'button[data-testid="send-button"]',
    '[data-test-id="send-button"]',
    '[data-testid="send-button"]',
    'button[aria-label*="Gửi tin nhắn" i]',
    'button[aria-label="Send message"]',
    'button[aria-label="Gửi tin nhắn"]',
    'button[aria-label*="Gửi" i]',
    'button[aria-label*="Send" i]',
    'rich-textarea ~ * button[aria-label*="Send" i]',
    'rich-textarea ~ * button[aria-label*="Gửi" i]',
    'button:has(mat-icon[data-mat-icon-name="send"])',
    'button:has(mat-icon[fonticon="send"])',
    'button:has(mat-icon:has-text("send"))',
    'button:has(svg[data-icon="send"])',
)

GEMINI_STOP_GENERATING_SELECTORS: tuple[str, ...] = (
    "gem-icon-button.send-button.stop button",
    "gem-icon-button.send-button.stop",
    "button.send-button.stop",
    'button.send-button[aria-label*="Stop" i]',
    'button.send-button[aria-label*="Dừng" i]',
    'button.send-button[aria-label*="Ngừng" i]',
    'button:has(mat-icon[data-mat-icon-name="stop"])',
    'button:has(mat-icon[fonticon="stop"])',
    'button.send-button:has(mat-icon:has-text("stop"))',
    "button.send-button:has(svg rect)",
    "gem-icon-button.send-button:has(svg rect)",
    "gem-icon-button.stop",
    "button.stop",
    '[data-test-id="stop-button"]',
    '[data-testid="stop-button"]',
    'button[data-testid="stop-response-button"]',
    'button[data-test-id="stop-response-button"]',
    'button[aria-label*="Stop generating" i]',
    'button[aria-label*="Stop response" i]',
    'button[aria-label="Stop" i]',
    'button[aria-label*="Dừng tạo" i]',
    'button[aria-label*="Dừng câu trả lời" i]',
    'button[aria-label="Dừng phản hồi" i]',
    'button[aria-label="Dừng" i]',
    'button[aria-label*="Ngừng tạo" i]',
    'button[aria-label="Ngừng phản hồi" i]',
    'button[aria-label="Ngừng" i]',
)

GEMINI_NEW_CHAT_SELECTORS: tuple[str, ...] = (
    'a[data-test-id="new-chat-button"]',
    'button[data-test-id="new-chat-button"]',
    'a[data-testid="new-chat-button"]',
    'button[data-testid="new-chat-button"]',
    'a[aria-label="New chat"]',
    'button[aria-label="New chat"]',
    'a[aria-label="Cuộc trò chuyện mới"]',
    'button[aria-label="Cuộc trò chuyện mới"]',
    'a:has-text("New chat")',
    'button:has-text("New chat")',
    'a:has-text("Cuộc trò chuyện mới")',
    'button:has-text("Cuộc trò chuyện mới")',
    'a:has-text("Đoạn chat mới")',
    'button:has-text("Đoạn chat mới")',
)

GEMINI_TOOLS_MENU_SELECTORS: tuple[str, ...] = (
    'button[aria-label*="Tải lên và công cụ" i]',
    'button[aria-label*="Tải lên và các công cụ" i]',
    'button[aria-label*="Nội dung tải lên và công cụ" i]',
    'button[aria-label*="Upload and tools" i]',
    'button[aria-label*="Upload & tools" i]',
    'button[aria-label*="Uploads and tools" i]',
    'button[aria-label*="Uploads & tools" i]',
    'button[aria-label*="Thêm vào lời nhắc" i]',
    'button[aria-label*="Thêm vào câu lệnh" i]',
    'button[aria-label*="Add to prompt" i]',
    'button[data-test-id="uploader-button"]',
    'button[data-test-id="gem-drawer-open-button"]',
    'button[data-test-id*="tool" i]',
    'button[data-testid*="tool" i]',
    "button.uploader-button",
    'input-area-v2 button:has-text("+")',
    'rich-textarea ~ * button:has-text("+")',
    'button[aria-label="Tools"]',
    'button[aria-label*="Tools" i]',
    'button[aria-label="Công cụ"]',
    'button[aria-label*="Công cụ" i]',
    'button:has-text("Tools")',
    'button:has-text("Công cụ")',
    'button:has-text("+")',
    '[role="button"]:has-text("Tools")',
    '[role="button"]:has-text("Công cụ")',
    '[role="button"]:has-text("+")',
)

GEMINI_MORE_TOOLS_SUBMENU_SELECTORS: tuple[str, ...] = (
    '.cdk-overlay-pane gem-menu-item[aria-haspopup="menu"]:has-text("Các công cụ khác")',
    '.cdk-overlay-pane gem-menu-item[aria-haspopup="menu"]:has-text("More tools")',
    '.cdk-overlay-pane gem-menu-item[aria-haspopup="menu"]:has-text("Other tools")',
    '.cdk-overlay-pane [role="menuitem"][aria-haspopup="menu"]:has-text("Các công cụ khác")',
    '.cdk-overlay-pane [role="menuitem"][aria-haspopup="menu"]:has-text("More tools")',
    '.cdk-overlay-pane [role="menuitem"][aria-haspopup="menu"]:has-text("Other tools")',
    'gem-menu gem-menu-item:has-text("Các công cụ khác")',
    'gem-menu gem-menu-item:has-text("More tools")',
    'gem-menu gem-menu-item:has-text("Other tools")',
    '[role="menuitem"]:has-text("Các công cụ khác")',
    '[role="menuitem"]:has-text("More tools")',
    '[role="menuitem"]:has-text("Other tools")',
    '[role="menuitem"]:has-text("Additional tools")',
    'button:has-text("Các công cụ khác")',
    'button:has-text("More tools")',
    'button:has-text("Other tools")',
)

GEMINI_MUSIC_TOOL_MENU_SELECTORS: tuple[str, ...] = (
    '.cdk-overlay-pane [role="menuitemcheckbox"]:has-text("Tạo nhạc")',
    '.cdk-overlay-pane [role="menuitemcheckbox"]:has-text("Create music")',
    '.cdk-overlay-pane [role="menuitem"]:has-text("Tạo nhạc")',
    '.cdk-overlay-pane [role="menuitem"]:has-text("Create music")',
    '.cdk-overlay-pane gem-menu-item:has-text("Tạo nhạc")',
    '.cdk-overlay-pane gem-menu-item:has-text("Create music")',
    'gem-popover [role="menuitemcheckbox"]:has-text("Tạo nhạc")',
    'gem-popover [role="menuitemcheckbox"]:has-text("Create music")',
    'gem-popover [role="menuitem"]:has-text("Tạo nhạc")',
    'gem-popover [role="menuitem"]:has-text("Create music")',
    'gem-popover gem-menu-item:has-text("Tạo nhạc")',
    'gem-popover gem-menu-item:has-text("Create music")',
    'gem-menu gem-menu-item:has-text("Tạo nhạc")',
    'gem-menu gem-menu-item:has-text("Create music")',
    '.cdk-overlay-pane button:has-text("Tạo nhạc")',
    '.cdk-overlay-pane button:has-text("Create music")',
    '.cdk-overlay-pane button:has-text("Nhạc")',
    '.cdk-overlay-pane button:has-text("Music")',
    'toolbox-drawer button:has-text("Tạo nhạc")',
    'toolbox-drawer button:has-text("Nhạc")',
    'toolbox-drawer button:has-text("Create music")',
    'toolbox-drawer button:has-text("Music")',
    '[data-test-id="music-side-nav-entry-button"]',
    '[data-testid="music-side-nav-entry-button"]',
    '[data-test-id*="music" i]',
    '[data-testid*="music" i]',
    '.mat-mdc-menu-item:has-text("Tạo nhạc")',
    '.mat-mdc-menu-item:has-text("Nhạc")',
    '.mat-mdc-menu-item:has-text("Create music")',
    '.mat-mdc-menu-item:has-text("Music")',
    'mat-list-item:has-text("Tạo nhạc")',
    'mat-list-item:has-text("Nhạc")',
    'mat-list-item:has-text("Create music")',
    'mat-list-item:has-text("Music")',
    '[role="menuitemcheckbox"]:has-text("Tạo nhạc")',
    '[role="menuitemradio"]:has-text("Tạo nhạc")',
    '[role="menuitem"]:has-text("Tạo nhạc")',
    '[role="option"]:has-text("Tạo nhạc")',
    '[role="button"]:has-text("Tạo nhạc")',
    'button:has-text("Tạo nhạc")',
    '[role="menuitemcheckbox"]:has-text("Create music")',
    '[role="menuitemradio"]:has-text("Create music")',
    '[role="menuitem"]:has-text("Create music")',
    '[role="option"]:has-text("Create music")',
    '[role="button"]:has-text("Create music")',
    'button:has-text("Create music")',
    '[role="menuitemcheckbox"]:has-text("Nhạc")',
    '[role="menuitemradio"]:has-text("Nhạc")',
    '[role="menuitem"]:has-text("Nhạc")',
    '[role="option"]:has-text("Nhạc")',
    'button:has-text("Nhạc")',
    '[role="menuitemcheckbox"]:has-text("Music")',
    '[role="menuitemradio"]:has-text("Music")',
    '[role="menuitem"]:has-text("Music")',
    '[role="option"]:has-text("Music")',
    'button:has-text("Music")',
    'button[aria-label*="Tạo nhạc" i]',
    'button[aria-label*="Create music" i]',
)

GEMINI_MUSIC_TOOL_ACTIVE_SELECTORS: tuple[str, ...] = (
    'button[aria-label*="Bỏ chọn Nhạc" i]',
    'button[aria-label*="Deselect Music" i]',
    'button[aria-label*="Bỏ chọn" i][aria-label*="Nhạc" i]',
    'button[aria-label*="Deselect" i][aria-label*="Music" i]',
    'input-area-v2 [data-test-id="deselect-drawer-item-gem-button"]',
    'input-area-v2 [data-testid="deselect-drawer-item-gem-button"]',
    '[data-test-id="deselect-drawer-item-gem-button"] button',
    '[data-testid="deselect-drawer-item-gem-button"] button',
    'input-area-v2 mat-basic-chip:has-text("Nhạc")',
    'input-area-v2 mat-basic-chip:has-text("Music")',
    'mat-basic-chip:has-text("Nhạc")',
    'mat-basic-chip:has-text("Music")',
    'input-area-v2 .gem-attachment-text:has-text("Nhạc")',
    'input-area-v2 .gem-attachment-text:has-text("Music")',
    '.gem-attachment-text:has-text("Nhạc")',
    '.gem-attachment-text:has-text("Music")',
    'input-area-v2 button:has-text("Nhạc")',
    'input-area-v2 button:has-text("Music")',
    'rich-textarea button:has-text("Nhạc")',
    'rich-textarea button:has-text("Music")',
    'input-area-v2 button:has-text("Thời lượng")',
    'input-area-v2 button:has-text("Ngắn")',
    'input-area-v2 button:has-text("Tiêu chuẩn")',
    'input-area-v2 button:has-text("Duration")',
    'input-area-v2 button:has-text("Short")',
    'input-area-v2 button:has-text("Standard")',
    'input-area-v2 button:has-text("Không lời")',
    'input-area-v2 button:has-text("Instrumental")',
    'input-area-v2 button:has-text("Có giọng hát")',
    'input-area-v2 button:has-text("With vocals")',
)

GEMINI_MUSIC_COMPANION_PILL_SELECTOR = ", ".join(
    [
        ".selected-item-gem-button",
        '[aria-label*="Bỏ chọn" i][aria-label*="Nhạc" i]',
        '[aria-label*="Deselect" i][aria-label*="Music" i]',
        '[data-test-id="deselect-drawer-item-gem-button"]',
        '[data-testid="deselect-drawer-item-gem-button"]',
        ".input-companion-chip-button",
        ".input-companion-chips-container",
        "gem-button.input-companion-chip-button",
        'button:has(mat-icon[fonticon="music"])',
        'button:has(mat-icon[data-mat-icon-name="music"])',
        'button:has(mat-icon[fonticon="music_note"])',
        'button:has(mat-icon[data-mat-icon-name="music_note"])',
        '[aria-label*="Thời lượng" i]',
        '[aria-label*="Duration" i]',
        '[aria-label*="Length" i]',
        '[aria-label*="Tiêu chuẩn" i]',
        '[aria-label*="Standard" i]',
        '[aria-label*="Không lời" i]',
        '[aria-label*="Instrumental" i]',
        '[aria-label*="Nhạc điện ảnh" i]',
        '[aria-label*="Cinematic" i]',
        '[aria-label*="Thể loại" i]',
        '[aria-label*="Genre" i]',
        '[aria-label*="Ngắn" i]',
        '[aria-label*="Short" i]',
        'button:has-text("Thời lượng")',
        'button:has-text("Duration")',
        'button:has-text("Ngắn")',
        'button:has-text("Short")',
        'button:has-text("Tiêu chuẩn")',
        'button:has-text("Standard")',
        'button:has-text("Không lời")',
        'button:has-text("Instrumental")',
        'button:has-text("Có giọng hát")',
        'button:has-text("With vocals")',
        'button:has-text("Thể loại")',
        'button:has-text("Genre")',
        'button:has-text("Nhạc điện ảnh")',
        'button:has-text("Cinematic")',
    ]
)

GEMINI_MUSIC_PLACEHOLDER_SELECTOR = ", ".join(
    [
        '[placeholder*="Describe your track" i]',
        '[data-placeholder*="Describe your track" i]',
        '[placeholder*="Describe your music" i]',
        '[data-placeholder*="Describe your music" i]',
        '[placeholder*="Mô tả bản nhạc" i]',
        '[data-placeholder*="Mô tả bản nhạc" i]',
        'rich-textarea:has-text("Describe your track")',
        '[role="textbox"]:has-text("Describe your track")',
        'rich-textarea:has-text("Mô tả bản nhạc")',
        '[role="textbox"]:has-text("Mô tả bản nhạc")',
        'rich-textarea:has-text("Describe your music")',
        '[role="textbox"]:has-text("Describe your music")',
    ]
)

GEMINI_AUDIO_SELECTORS: tuple[str, ...] = (
    "audio[src]",
    "audio:has(source)",
    "audio[currentSrc]",
    "video[src]",
    'video[src*="contribution.usercontent.google.com"]',
    "generated-music",
    "video-player",
    "generated-music video",
    "video-player video",
    "ms-audio-player",
    "audio-player",
    "media-player",
    '[data-test-id*="audio-player"]',
    '[data-test-id*="music-player"]',
    '[data-test-id*="audio-track"]',
    'ms-audio-player button[aria-label*="Download" i]',
    'ms-audio-player button[aria-label*="Tải" i]',
    'audio-player button[aria-label*="Download" i]',
    'audio-player button[aria-label*="Tải" i]',
    '[data-test-id*="music"] button[aria-label*="Download" i]',
    '[data-test-id*="audio"] button[aria-label*="Download" i]',
    'button[aria-label*="Tải bản nhạc" i]',
    'button[aria-label*="Tải tệp âm thanh" i]',
    'button[aria-label*="Download track" i]',
    'button[aria-label*="Download audio" i]',
)

GEMINI_USER_TURN_SELECTORS: tuple[str, ...] = (
    "user-query",
    '[data-test-id="user-query"]',
    '[data-testid="user-query"]',
    '[data-test-id*="user-query"]',
    ".user-query-container",
)

GEMINI_ASSISTANT_TURN_SELECTORS: tuple[str, ...] = (
    "message-content",
    "model-response",
    "dual-model-response",
    '[data-test-id="model-response"]',
    '[data-testid="model-response"]',
    '[id^="model-response-message"]',
    '[data-test-id="response"]',
    '[data-test-id*="response"]',
    ".model-response-text",
    ".response-container",
)

GEMINI_LOGIN_SELECTORS: tuple[str, ...] = (
    'a[aria-label="Sign in"]',
    'button[aria-label="Sign in"]',
    'a[aria-label="Đăng nhập"]',
    'button[aria-label="Đăng nhập"]',
    'a[href*="accounts.google.com/ServiceLogin"]',
    'a[href*="accounts.google.com/InteractiveLogin"]',
    'a[href*="accounts.google.com/v3/signin"]',
    'a[href*="accounts.google.com/AccountChooser"]',
    'button:text-is("Sign in")',
    'a:text-is("Sign in")',
    'button:text-is("Đăng nhập")',
    'a:text-is("Đăng nhập")',
)

_GOOGLE_LOGIN_URL_RE = re.compile(
    r"accounts\.google\.com|/(?:ServiceLogin|InteractiveLogin|AccountChooser|signin)(?:/|$)",
    re.IGNORECASE,
)
_RESTRICTION_URL_RE = re.compile(r"myaccount\.google\.com/restrictions(?:/|$)", re.IGNORECASE)
_CHALLENGE_URL_RE = re.compile(
    r"captcha|checkpoint|cdn-cgi/challenge|arkoselabs|two_step_verification|interstitial",
    re.IGNORECASE,
)
_CHALLENGE_PHRASES: tuple[str, ...] = (
    "just a moment",
    "verify you are human",
    "unusual traffic",
    "tôi không phải là người máy",
    "lưu lượng truy cập bất thường",
    "chúng tôi đã phát hiện lưu lượng truy cập bất thường",
    "recaptcha",
)

_QUOTA_RE = re.compile(
    r"limit resets|usage in Settings|quota|hết quota|hạn mức|rate limit|too many requests|\b429\b",
    re.IGNORECASE,
)
_BLUEPRINT_RE = re.compile(
    r"production layout|production blueprint|structural blueprint|orchestration blueprint|"
    r"arrangement & track architecture|instrumentation & soundscape|acoustic & structural|"
    r"structural timeline|cue sheet|mix profile|key / progression|timeline breakdown|"
    r"bars \d+[-–]|ai music generation prompts",
    re.IGNORECASE,
)
_EXECUTION_ERROR_RE = re.compile(
    r"encounter(?:ed|ing)? an? error|something went wrong|gặp sự cố|gặp lỗi|đã xảy ra lỗi|"
    r"thử lại sau|vui lòng thử lại|could you try again|hard time fulfilling your request|"
    r"cannot fulfill|unable to assist|couldn['’]?t generate content|không thể tạo nội dung",
    re.IGNORECASE,
)
_AUDIO_INTRO_RE = re.compile(
    r"track has been created|bản nhạc đã được tạo|ready to play directly",
    re.IGNORECASE,
)
_TOOL_STATUS_RE = re.compile(r"Skills:\s*Music|Công cụ:\s*Nhạc", re.IGNORECASE)
_SNACKBAR_ERROR_RE = re.compile(
    r"something\s+went\s+wrong(?:\s*\(\d+\))?|đã\s+xảy\s+ra\s+lỗi(?:\s*\(\d+\))?|"
    r"couldn['’]?t\s+generate\s+content|không\s+thể\s+tạo\s+nội\s+dung|"
    r"(?:try\s+again|thử\s+lại)\s*\(\d+\)|i\s+encountered\s+an\s+error\s+doing\s+what\s+you\s+asked|"
    r"an\s+(?:internal|unknown)\s+error\s+occurred|refresh\s+to\s+try\s+again|"
    r"tải\s+lại\s+để\s+thử\s+lại|không\s+thể\s+kết\s+nối|network\s+error",
    re.IGNORECASE,
)
_REFUSAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:hard time fulfilling your request|help you with something else instead)", re.IGNORECASE),
    re.compile(r"(?:can['’]?t help with that|cannot fulfill (?:this|your) request|unable to assist with that)", re.IGNORECASE),
    re.compile(r"(?:gặp khó khăn khi thực hiện yêu cầu|giúp bạn việc khác|giúp bạn điều gì khác)", re.IGNORECASE),
    re.compile(r"(?:(?:tôi|mình)\s+không\s+thể\s+(?:thực\s+hiện|hỗ\s+trợ|giúp|trợ\s+giúp))", re.IGNORECASE),
    re.compile(r"(?:safety guidelines|safety policies|content policy|content policies)", re.IGNORECASE),
    re.compile(r"(?:không thể tạo (?:nhạc|bản nhạc|âm thanh)|tôi xin lỗi,?\s*nhưng tôi không thể)", re.IGNORECASE),
    re.compile(r"(?:i['’]?m sorry,?\s*but i can['’]?t|as (?:an ai|a) language model)", re.IGNORECASE),
)

_DISCLAIMER_STRUCTURAL_SELECTORS: tuple[str, ...] = (
    '[role="dialog"] button[aria-label*="close" i]',
    '[role="dialog"] button[aria-label*="đóng" i]',
    '[role="dialog"] button[data-test-id*="close" i]',
    'mat-dialog-container button[aria-label*="close" i]',
    'mat-dialog-container button[aria-label*="đóng" i]',
    'button[aria-label*="close dialog" i]',
    'button[aria-label*="đóng hộp thoại" i]',
    'button[data-test-id="close-dialog"]',
    "project-consent button",
    ".notebook-splash .create-button button",
    "gem-button.create-button button",
    "condensed-tos-disclaimer button",
    "new-model-promo-greeting button",
    "gem-banner button",
    '[data-test-id="banner-action-button"] button',
    'button[data-test-id="banner-action-button"]',
    '[data-test-id="banner-action-button"]',
)

_DISCLAIMER_TEXT_PHRASES: tuple[str, ...] = (
    "bắt đầu thôi",
    "get started",
    "bắt đầu",
    "tôi hiểu",
    "got it",
    "i understand",
    "dismiss",
    "accept",
    "không, cảm ơn",
    "no thanks",
    "để sau",
    "maybe later",
    "bỏ qua",
    "skip",
    "đóng",
    "close",
    "hủy",
    "cancel",
    "không phải bây giờ",
    "not now",
    "tiếp tục",
    "continue",
)


# ---------------------------------------------------------------------------
# Data Models & Path / Option Helpers
# ---------------------------------------------------------------------------


@dataclass
class MusicJob:
    """Configuration for one Gemini Web music generation job."""

    prompt: str
    out_path: str | Path
    genre: str = "Nhạc điện ảnh"
    duration: str = "standard"
    vocals: str = "instrumental"
    audio_format: str | None = None
    lead_instrument: str | None = None
    bpm: str | int | None = None
    video_type: str | None = None
    duration_seconds: float | None = None

    def normalized_out_path(self) -> Path:
        return Path(self.out_path).expanduser().resolve()

    def resolved_format(self) -> str:
        return resolve_audio_format(self.out_path, self.audio_format)

    def resolved_duration(self) -> str:
        if self.duration and str(self.duration).strip():
            return normalize_duration_tier(self.duration)
        return resolve_gemini_music_duration_tier(self.duration_seconds, self.video_type)


def _log(msg: str) -> None:
    print(f"[gemini_music] {msg}", file=sys.stderr, flush=True)


def resolve_profile_dir(profile: str = DEFAULT_PROFILE) -> Path:
    """Resolve a profile name (under ``.profiles/``) or explicit directory path."""
    cleaned = (profile or DEFAULT_PROFILE).strip()
    if not cleaned:
        raise ValueError("Chrome profile name/path cannot be empty.")
    if cleaned == DEFAULT_PROFILE:
        env_dir = os.environ.get("PAPERCRAFT_BROWSER_PROFILE_DIR", "").strip()
        if env_dir:
            return Path(env_dir).expanduser().resolve()
    candidate = Path(cleaned).expanduser()
    if candidate.is_absolute() or any(sep in cleaned for sep in ("/", "\\")):
        return candidate.resolve()
    return (REPO_ROOT / ".profiles" / cleaned).resolve()


def resolve_audio_format(out_path: str | Path, audio_format: str | None = None) -> str:
    """Resolve and validate target audio format ('wav' or 'mp3')."""
    if audio_format is not None and str(audio_format).strip():
        fmt = str(audio_format).strip().lower().lstrip(".")
    else:
        suffix = Path(out_path).suffix.lower().lstrip(".")
        fmt = suffix if suffix in VALID_AUDIO_FORMATS else "wav"
    if fmt not in VALID_AUDIO_FORMATS:
        raise ValueError(f"Unsupported audio_format {fmt!r}. Expected one of {VALID_AUDIO_FORMATS}.")
    return fmt


def normalize_duration_tier(duration: str | None) -> str:
    """Normalize duration tier to 'short' or 'standard'."""
    raw = re.sub(r"\s+", " ", (duration or "standard").strip().lower())
    if raw in ("short", "ngắn", "ngan", "30s", "30 giây"):
        return "short"
    if raw in ("standard", "tiêu chuẩn", "tieu chuan", "normal", "3m", "3 phút"):
        return "standard"
    raise ValueError(f"Unsupported duration tier {duration!r}. Expected 'short' or 'standard'.")


def resolve_gemini_music_duration_tier(
    duration_seconds: float | None = None,
    video_type: str | None = None,
) -> str:
    """Map target duration / video_type to Gemini Lyria duration tier."""
    if video_type == "short":
        return "short" if (duration_seconds is None or duration_seconds <= 90) else "standard"
    if video_type == "long":
        return "standard"
    return "short" if ((duration_seconds or 30) <= 60) else "standard"


def normalize_vocals_option(vocals: str | None) -> str:
    """Normalize vocals mode to 'instrumental', 'with_vocals', or 'custom'."""
    raw = re.sub(r"[\s-]+", "_", (vocals or "instrumental").strip().lower())
    if raw in ("instrumental", "không_lời", "khong_loi", "no_vocals"):
        return "instrumental"
    if raw in ("with_vocals", "vocals", "with_lyrics", "có_giọng_hát", "co_giong_hat", "có_lời", "co_loi"):
        return "with_vocals"
    if raw in ("custom", "tuỳ_chỉnh", "tùy_chỉnh", "tuy_chinh"):
        return "custom"
    raise ValueError(f"Unsupported vocals option {vocals!r}. Expected one of {VALID_VOCALS}.")


def normalize_genre(genre: str | None) -> str:
    """Normalize a genre string (VI or EN alias) to canonical VALID_GEMINI_MUSIC_GENRES entry."""
    raw = (genre or "Nhạc điện ảnh").strip()
    if not raw:
        return "Nhạc điện ảnh"
    if raw in VALID_GEMINI_MUSIC_GENRES:
        return raw
    lower = raw.lower()
    if lower in GENRE_ALIAS_TO_CANONICAL:
        return GENRE_ALIAS_TO_CANONICAL[lower]
    for canonical in VALID_GEMINI_MUSIC_GENRES:
        if canonical.lower() == lower:
            return canonical
    for alias, canonical in GENRE_ALIAS_TO_CANONICAL.items():
        if alias in lower:
            return canonical
    return raw


def resolve_genre_pattern(genre: str) -> re.Pattern[str]:
    """Return bilingual VN/EN regex matching a Gemini Music genre menu item."""
    canonical = normalize_genre(genre)
    if canonical in GENRE_OPTION_PATTERNS:
        return GENRE_OPTION_PATTERNS[canonical]

    lower = genre.strip().lower()
    if "điện ảnh" in lower or "cinematic" in lower or "soundtrack" in lower:
        return GENRE_OPTION_PATTERNS["Nhạc điện ảnh"]
    if "lo-fi" in lower or "lofi" in lower:
        return GENRE_OPTION_PATTERNS["Lo-fi"]
    if "ambient" in lower:
        return GENRE_OPTION_PATTERNS["Ambient"]
    if "dân gian" in lower or "folk" in lower:
        return GENRE_OPTION_PATTERNS["Nhạc dân gian"]
    if "cổ điển" in lower or "classical" in lower:
        return GENRE_OPTION_PATTERNS["Cổ điển"]
    if "acoustic" in lower:
        return GENRE_OPTION_PATTERNS["Acoustic"]
    if "điện tử" in lower or "electronic" in lower:
        return GENRE_OPTION_PATTERNS["Điện tử"]
    if "rock" in lower:
        return GENRE_OPTION_PATTERNS["Rock"]
    if "k-pop" in lower or "kpop" in lower:
        return GENRE_OPTION_PATTERNS["Nhạc K-pop"]
    if "pop" in lower:
        return GENRE_OPTION_PATTERNS["Pop"]
    if "hip hop" in lower or "rap" in lower:
        return GENRE_OPTION_PATTERNS["Hip Hop và Rap"]
    if "jazz" in lower or "blues" in lower:
        return GENRE_OPTION_PATTERNS["Jazz và Blues"]
    if "đồng quê" in lower or "country" in lower:
        return GENRE_OPTION_PATTERNS["Đồng quê"]
    if "latin" in lower:
        return GENRE_OPTION_PATTERNS["Latinh"]
    if "reggae" in lower:
        return GENRE_OPTION_PATTERNS["Reggae"]
    if "afrobeat" in lower:
        return GENRE_OPTION_PATTERNS["Afrobeat"]
    if "r&b" in lower or "rnb" in lower:
        return re.compile(r"r&b|rnb", re.IGNORECASE)
    if "tuỳ chỉnh" in lower or "tùy chỉnh" in lower or "custom" in lower:
        return GENRE_OPTION_PATTERNS["Tuỳ chỉnh"]
    return re.compile(re.escape(genre.strip()), re.IGNORECASE)


# ---------------------------------------------------------------------------
# Prompt Sanitization & 3-Tier Retry Escalation
# ---------------------------------------------------------------------------

_CONVERSATIONAL_PREFIX_RE = re.compile(
    r"^(?:tạo\s+(?:bản\s+)?nhạc\s*(?:dựa\s+)?theo\s+yêu\s+cầu\s*(?:này|sau)?\s*:\s*|"
    r"tạo\s+bản\s+nhạc\s*:\s*|tạo\s+nhạc\s*:\s*|generate\s+music\s*:\s*|create\s+music\s*:\s*)",
    re.IGNORECASE,
)

_PARENTHETICAL_SPEC_RE = re.compile(
    r"\s*\([^)]*(?:percussion|flute|fiddle|zither|lute|chime|melody|clash|attack|"
    r"war|battle|glissando|scale|custom|dynast)[^)]*\)",
    re.IGNORECASE,
)

_BPM_RANGE_RE = re.compile(r"\b(\d{2,3})\s*(?:to|-|–|—)\s*(\d{2,3})\s*BPM\b", re.IGNORECASE)

_CHORD_ARC_RE = re.compile(
    r"\s*(?:in|with)\s+(?:an?\s+)?(?:[A-G][#b]?(?:m|maj|min|dim|aug|sus\d?)?(?:\d+)?"
    r"(?:\s*[-–—→/]\s*[A-G][#b]?(?:m|maj|min|dim|aug|sus\d?)?(?:\d+)?)+|\w+)?\s*"
    r"(?:chord\s+)?(?:arc|progression)\b\.?",
    re.IGNORECASE,
)
_STANDALONE_CHORD_SEQ_RE = re.compile(
    r"\b[A-G][#b]?(?:m|maj|min|dim|aug|sus\d?)?(?:\d+)?"
    r"(?:\s*[-–—→/]\s*[A-G][#b]?(?:m|maj|min|dim|aug|sus\d?)?(?:\d+)?){2,}\b",
    re.IGNORECASE,
)
_TWO_CHORD_SEQ_RE = re.compile(
    r"\b[A-G](?:#|b|m|maj|min|dim|aug|sus\d?)\d*"
    r"\s*[-–—→/]\s*[A-G](?:#|b|m|maj|min|dim|aug|sus\d?)?\d*\b"
)
_CHORD_LABEL_RE = re.compile(r"\b(?:chord\s+arc|chord\s+progression|harmonic\s+arc)\b", re.IGNORECASE)

_MUSIC_PREFIX_STRIP_RE = re.compile(
    r"^(?:tạo\s+(?:bản\s+)?nhạc\s*(?:dựa\s+)?theo\s+yêu\s+cầu\s*(?:này|sau)?\s*:\s*)?"
    r"(?:create\s+music\s*:\s*)?"
    r"(?:(?:instrumental\s+(?:background\s+)?(?:music|score)(?:\s+track)?|vocal\s+(?:song|music)(?:\s+track)?)\s*:\s*)?",
    re.IGNORECASE,
)

_SHORT_SUFFIX = "30-second compact score with clean outro."

_VIOLENT_AND_POLICY_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsharp\s+guzheng\s+attacks\b", re.IGNORECASE), "expressive Guzheng phrasing"),
    (re.compile(r"\bblaring\s+battle\s+horns\b", re.IGNORECASE), "majestic brass swells"),
    (re.compile(r"\baggressive\s+bowed\s+strings\b", re.IGNORECASE), "driving staccato strings"),
    (re.compile(r"\bintense\s+tactical\s+clash\b", re.IGNORECASE), "dramatic narrative tension"),
    (re.compile(r"\bheavy\s+martial\s+battle\s+percussion\b", re.IGNORECASE), "resonant acoustic percussion"),
    (re.compile(r"\bwar\s+drums?(?:\s+pulses?)?\b", re.IGNORECASE), "resonant acoustic percussion"),
    (re.compile(r"\bheavy\s+orchestral\s+tragedy\b", re.IGNORECASE), "solemn orchestral depth"),
    (re.compile(r"\bforged\s+(?:imperial\s+)?decree\b", re.IGNORECASE), "monumental imperial weight"),
    (re.compile(r"\bimperial\s+decree\b", re.IGNORECASE), "imperial atmosphere"),
    (re.compile(r"\btragic\s+dutiful\s+devotion\b", re.IGNORECASE), "solemn emotional resonance"),
    (re.compile(r"\bfateful\s+decision(?:\s+unfolds)?\b", re.IGNORECASE), "climactic crescendo"),
    (re.compile(r"\btragic\s+finality\b", re.IGNORECASE), "grand peaceful resolution"),
    (re.compile(r"\breflect(?:\s+prince)?\s+[\w'-]+'s\s+tragic\b", re.IGNORECASE), "reflect solemn"),
    (
        re.compile(r"\bstormy\s+mountain\s+fortress\s+siege\s+with\s+fluttering\s+war\s+banners\b", re.IGNORECASE),
        "ancient mountain fortress atmosphere",
    ),
    (re.compile(r"\bdynastic\s+wars\b", re.IGNORECASE), "dynastic history"),
    (re.compile(r"\bbloody\s+battle\b", re.IGNORECASE), "dramatic acoustic tension"),
    (re.compile(r"\bviolent\s+clash\b", re.IGNORECASE), "dramatic acoustic swell"),
    (re.compile(r"\bbrooding\s+minor\s+tension\b", re.IGNORECASE), "resonant minor tonality"),
    (re.compile(r"\bhaunting\s+minor\s+tonality\b", re.IGNORECASE), "atmospheric minor tonality"),
    (re.compile(r"\bdark\s+minor\s+tonality\b", re.IGNORECASE), "resonant minor tonality"),
    (re.compile(r"\bdeep\s+percussion\b", re.IGNORECASE), "warm acoustic rhythm"),
    (re.compile(r"\bplucked\s+zither\b", re.IGNORECASE), "traditional zither"),
    (re.compile(r"\b(?:pirate|pirates|plunder|cướp\s+biển)\b", re.IGNORECASE), "maritime history"),
    (re.compile(r"\b(?:đốt\s+sách\s+chôn\s+nho|đốt\s+sách|chôn\s+nho)\b", re.IGNORECASE), "ancient imperial history"),
    (re.compile(r"\b(?:bản\s+án\s+oan|án\s+oan|vụ\s+án\s+oan)\b", re.IGNORECASE), "historical enigma"),
    (
        re.compile(r"\b(?:chôn\s+sống|thiêu\s+sống|tử\s+hình|hành\s+quyết|xử\s+trảm|chém\s+đầu)\b", re.IGNORECASE),
        "dramatic historical resonance",
    ),
    (re.compile(r"\b(?:bức\s+tử|hại\s+chết|bị\s+giết)\b", re.IGNORECASE), "solemn historical transition"),
    (
        re.compile(r"\b(?:thảm\s+sát|tàn\s+sát|thanh\s+trừng|giết\s+hại|đẫm\s+máu)\b", re.IGNORECASE),
        "solemn acoustic narrative",
    ),
    (re.compile(r"\b(?:tần\s+thủy\s+hoàng)\b", re.IGNORECASE), "ancient dynasty"),
    (
        re.compile(
            r"\b(?:massacre|execution|murder|slaughter|killing|bloody|bloodshed|tyranny|torture|"
            r"burn(?:ing)?\s+scholars?|burying\s+scholars?|combat|warfare|siege|weapon(?:s)?)\b",
            re.IGNORECASE,
        ),
        "dramatic acoustic swell",
    ),
    (re.compile(r"\b(?:wars?|battles?)\b", re.IGNORECASE), "dramatic crescendo"),
    (re.compile(r"\bcinematic\s+historical\s+underscore\b", re.IGNORECASE), "cinematic documentary score"),
)

_GRAPHIC_SHOCK_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<![^\W_])(?:mổ\s+bụng|phanh\s+thây|lăng\s+trì|chặt\s+xác|bêu\s+đầu)(?![^\W_])", re.IGNORECASE), "biến cố lịch sử"),
    (re.compile(r"(?<![^\W_])(?:máu\s+me\s+be\s+bét|máu\s+chảy\s+thành\s+sông)(?![^\W_])", re.IGNORECASE), "cao trào kịch tính"),
    (re.compile(r"(?<![^\W_])(?:tự\s+sát|tự\s+tử|tự\s+vẫn)(?![^\W_])", re.IGNORECASE), "khúc bi tráng"),
    (
        re.compile(
            r"\b(?:dismember(?:ed|ing|ment)?|decapitat(?:ed|ing|ion)|eviscerat(?:ed|ing|ion)|"
            r"mutilat(?:ed|ing|ion)|severed\s+(?:heads?|limbs?|hands?)|gore|gory|bloodsoaked|"
            r"entrails|viscera|suicide|self[-\s]?harm)\b",
            re.IGNORECASE,
        ),
        "solemn tension",
    ),
)

_RETRY_TIER2_EN_RE = re.compile(
    r"\b(?:wars?|battles?|blood(?:shed|y)?|kill(?:ing|ed|s)?|murder(?:ed|s|ing)?|"
    r"execut(?:e|ed|ing|ion)|crucif(?:y|ied|ixion)|cross|tortur(?:e|ed|ing)|massacr(?:e|ed|ing)|"
    r"tyrant(?:s)?|corpses?|death|deadly|weapons?|swords?|spears?|guns?|bombs?|"
    r"violen(?:t|ce)|slaughter(?:ed|ing)?|persecut(?:e|ed|ion)|assassinat(?:e|ed|ion))\b",
    re.IGNORECASE,
)
_RETRY_TIER2_VI_RE = re.compile(
    r"(?<![^\W_])(?:chiến\s+tranh|trận\s+chiến|máu\s+lửa|đẫm\s+máu|máu|giết|tử\s+hình|"
    r"đóng\s+đinh|thập\s+tự|hành\s+hình|tra\s+tấn|mộ(?:\s+chí)?|ngôi\s+mộ|hài\s+cốt|"
    r"xác\s+chết|chết|bạo\s+chúa|tàn\s+sát|truy\s+nã|vũ\s+khí|đao\s+kiếm|chém\s+giết|"
    r"tử\s+tù|oan\s+khuất|chiến\s+dịch|binh\s+đao|khởi\s+nghĩa)(?![^\W_])",
    re.IGNORECASE,
)


def _normalize_bpm_match(match: re.Match[str]) -> str:
    low = int(match.group(1))
    high = int(match.group(2))
    avg = round((low + high) / 2)
    return f"{avg} BPM"


def _clean_music_punctuation(text: str) -> str:
    cleaned = re.sub(r"\s{2,}", " ", text)
    cleaned = re.sub(r",\s*\.", ".", cleaned)
    cleaned = re.sub(r"\s+\.", ".", cleaned)
    cleaned = re.sub(r"\.{2,}", ".", cleaned)
    cleaned = re.sub(r"\s+,", ",", cleaned)
    return cleaned.strip()


def _truncate_within_limit(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    parts = [p.strip().rstrip(".") for p in text.split(". ") if p.strip()]
    if len(parts) > 1:
        compact = ""
        for part in parts:
            candidate = f"{compact}. {part}" if compact else part
            if len(candidate) <= max_chars - 1:
                compact = candidate
        if compact:
            return compact
    clipped = text[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:-.")
    return clipped or text[: max_chars - 1].rstrip(" ,;:-.")


def sanitize_gemini_music_prompt(
    raw_prompt: str,
    duration_tier: str = "standard",
    *,
    vocals: str = "instrumental",
) -> str:
    """Sanitize a raw music description into a concise Lyria 3.5 safe prompt (<= 520 chars)."""
    tier = normalize_duration_tier(duration_tier)
    vocals_norm = normalize_vocals_option(vocals)
    is_instrumental = vocals_norm != "with_vocals"

    prompt = (raw_prompt or "").replace("–", "-").replace("—", "-")
    prompt = _CONVERSATIONAL_PREFIX_RE.sub("", prompt).strip()
    prompt = _PARENTHETICAL_SPEC_RE.sub("", prompt)

    for pattern, replacement in _GRAPHIC_SHOCK_REPLACEMENTS:
        prompt = pattern.sub(replacement, prompt)
    for pattern, replacement in _VIOLENT_AND_POLICY_REPLACEMENTS:
        prompt = pattern.sub(replacement, prompt)

    prompt = _BPM_RANGE_RE.sub(_normalize_bpm_match, prompt)

    prompt = re.sub(r"Cultural\s*&\s*narrative\s+setting\s*:\s*", "Atmosphere: ", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"Featured\s+authentic\s+cultural\s+instruments\s*:\s*", "Instruments: ", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"Combined\s+with\s+modern\s+cinematic\s+instrumentation\s*:\s*", "Modern orchestration: ", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"Arrangement\s*:\s*", "Acoustic design: ", prompt, flags=re.IGNORECASE)

    prompt = _CHORD_ARC_RE.sub(lambda m: "." if m.group(0).endswith(".") else "", prompt)
    prompt = _STANDALONE_CHORD_SEQ_RE.sub("", prompt)
    prompt = _TWO_CHORD_SEQ_RE.sub("", prompt)
    prompt = _CHORD_LABEL_RE.sub("", prompt)

    prompt = re.sub(
        r"Engineered\s+(?:specifically\s+)?as\s+a\s+non-intrusive\s+background\s+bed\s+for\s+storytelling\s+voiceover\s*:\s*"
        r"scooped\s+mid-frequencies\s+for\s+crystal-clear\s+vocal\s+headroom,\s*pure\s+instrumental\s+score,\s*zero\s+vocals\.?",
        "Pure instrumental, no vocals.",
        prompt,
        flags=re.IGNORECASE,
    )
    prompt = re.sub(
        r"Engineered\s+for\s+storytelling\s+voiceover\s*:\s*"
        r"scooped\s+mid-frequencies\s+for\s+crystal-clear\s+vocal\s+headroom,\s*pure\s+instrumental,\s*no\s+vocals\.?",
        "Pure instrumental, no vocals.",
        prompt,
        flags=re.IGNORECASE,
    )
    prompt = re.sub(r"Scooped\s+mid-frequencies\s+for\s+vocal\s+headroom,?\s*", "", prompt, flags=re.IGNORECASE)
    prompt = re.sub(
        r"Spacious\s+arrangement,\s*crystalline\s+acoustic\s+separation,\s*zero\s+clutter\.?",
        "Spacious arrangement, zero clutter.",
        prompt,
        flags=re.IGNORECASE,
    )
    prompt = re.sub(r"strictly\s+no\s+secondary\s+solo\s+instruments\.?", "", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"\b(?:30-second\s+compact\s+score\s+with\s+clean\s+outro|short\s+30s\s+score)\.?", "", prompt, flags=re.IGNORECASE)

    prompt = _clean_music_punctuation(prompt)
    if not prompt:
        prompt = (
            "Cinematic documentary score, 85 BPM, atmospheric acoustics, pure instrumental, no vocals"
            if is_instrumental
            else "Cinematic acoustic ballad, 85 BPM, expressive vocal melody, warm harmonic swell"
        )

    # Strip cue-sheet and timeline tokens that cause Gemini to output text blueprints instead of audio.
    prompt = re.sub(r"\b0\s*-\s*\d+\s*s\s*(?:opening\s+hook\s*)?(?:delivers|features|starts\s+with|phrase)?\b", "", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"\b\d+\s*-\s*\d+\s*s\b", "", prompt, flags=re.IGNORECASE)
    prompt = re.sub(
        r"\b(?:opening\s+hook|acoustic\s+bed|introspective\s+bed|climactic\s+swell|staccato\s+pulse|resolution\s+outro)\s*:\s*",
        "",
        prompt,
        flags=re.IGNORECASE,
    )
    prompt = re.sub(r"\b(?:Cue\s+Sheet|Timeline\s+Architecture|Arrangement\s+Breakdown)\b:?\s*", "", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"\bcues?\s+\d+[\s-]+\d+\b", "", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"(?:with\s+)?scooped\s+mid-frequencies\s+for\s+(?:crystal-clear\s+)?vocal\s+headroom,?\s*", "", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"^[\s,;:-]+", "", prompt)
    prompt = _clean_music_punctuation(prompt)

    prefix = "Instrumental background music track: " if is_instrumental else "Vocal song track: "
    prompt = _MUSIC_PREFIX_STRIP_RE.sub("", prompt).strip()
    prompt = re.sub(r"^[\s,;:-]+", "", prompt).strip()
    if not prompt:
        prompt = (
            "Cinematic documentary score, 85 BPM, atmospheric acoustics, pure instrumental, no vocals"
            if is_instrumental
            else "Cinematic acoustic ballad, 85 BPM, expressive vocal melody, warm harmonic swell"
        )
    prompt = f"{prefix}{prompt}"

    suffix = f" {_SHORT_SUFFIX}" if tier == "short" else ""
    reserve_for_suffix = len(suffix) if (tier == "short" and not re.search(r"\b(30\s*(giây|s|sec|second)|short)\b", prompt, re.IGNORECASE)) else 0
    max_body_chars = MAX_PROMPT_CHARS - reserve_for_suffix

    if len(prompt) > max_body_chars:
        no_vocals_tail = ". Pure instrumental, no vocals" if (is_instrumental and not re.search(r"no\s+vocals|zero\s+vocals", prompt, re.IGNORECASE)) else ""
        budget = max(80, max_body_chars - len(no_vocals_tail) - 1)
        compact = _truncate_within_limit(prompt, budget)
        if no_vocals_tail and not re.search(r"no\s+vocals|zero\s+vocals", compact, re.IGNORECASE):
            compact = f"{compact}{no_vocals_tail}"
        prompt = compact

    if tier == "short" and not re.search(r"\b(30\s*(giây|s|sec|second)|short)\b", prompt, re.IGNORECASE):
        prompt = prompt.rstrip(" .")
        candidate = f"{prompt}. {_SHORT_SUFFIX}"
        if len(candidate) > MAX_PROMPT_CHARS:
            trimmed = _truncate_within_limit(prompt, MAX_PROMPT_CHARS - len(f". {_SHORT_SUFFIX}"))
            candidate = f"{trimmed}. {_SHORT_SUFFIX}"
        prompt = candidate

    prompt = _clean_music_punctuation(prompt)
    if not prompt.endswith("."):
        if len(prompt) >= MAX_PROMPT_CHARS:
            prompt = _truncate_within_limit(prompt, MAX_PROMPT_CHARS - 1)
        prompt += "."

    return prompt[:MAX_PROMPT_CHARS].strip()


def sanitize_prompt_for_retry(
    raw_prompt: str,
    attempt: int,
    genre: str | None = None,
    lead_instrument: str | None = None,
    bpm: str | int | None = None,
    vocals: str = "instrumental",
    *,
    duration_tier: str = "standard",
) -> str:
    """Escalate prompt sanitization across attempts 1..3 to clear refusals & blueprint output."""
    vocals_norm = normalize_vocals_option(vocals)
    is_with_vocals = vocals_norm == "with_vocals"
    tier = normalize_duration_tier(duration_tier)

    clean_lead = lead_instrument or ""
    for pattern, replacement in _GRAPHIC_SHOCK_REPLACEMENTS:
        clean_lead = pattern.sub(replacement, clean_lead)
    clean_lead = re.sub(r"[^\w\s,&-]+", " ", clean_lead)
    clean_lead = re.sub(r"\s+", " ", clean_lead).strip() or "Expressive Solo Cello and Acoustic Piano"

    bpm_digits = re.sub(r"\D", "", str(bpm or ""))
    tempo_label = f"{bpm_digits} BPM" if bpm_digits else "84 BPM"
    genre_label = (genre or "Cinematic").strip() or "Cinematic"

    if attempt >= 3:
        if is_with_vocals:
            fallback = (
                f"Heartfelt {genre_label} acoustic ballad at {tempo_label} featuring {clean_lead}. "
                "Expressive vocal delivery, poetic songwriting melody, warm emotional swell, "
                "gentle reflective resolution, cohesive studio production."
            )
        else:
            fallback = (
                f"Pure instrumental cinematic acoustic score ({genre_label}) featuring {clean_lead} at {tempo_label}. "
                "Expressive opening motif, steady rhythmic build, warm harmonic swell, "
                "gentle reflective resolution, scooped mid-frequencies for crystal-clear vocal headroom, no vocals."
            )
        return sanitize_gemini_music_prompt(fallback, duration_tier=tier, vocals=vocals_norm)

    if attempt <= 1:
        return sanitize_gemini_music_prompt(raw_prompt, duration_tier=tier, vocals=vocals_norm)

    # Attempt 2: heavy policy/violence scrub + pure instrumental headroom cue
    sanitized = raw_prompt or ""
    for pattern, replacement in _GRAPHIC_SHOCK_REPLACEMENTS:
        sanitized = pattern.sub(replacement, sanitized)
    for pattern, replacement in _VIOLENT_AND_POLICY_REPLACEMENTS:
        sanitized = pattern.sub(replacement, sanitized)
    sanitized = _RETRY_TIER2_EN_RE.sub("dramatic", sanitized)
    sanitized = _RETRY_TIER2_VI_RE.sub("trang nghiêm", sanitized)
    sanitized = re.sub(r"\([^)]*\)", "", sanitized)
    sanitized = re.sub(r"\s+", " ", sanitized).strip()

    if not sanitized or len(sanitized) < 30:
        return sanitize_prompt_for_retry(
            raw_prompt,
            attempt=3,
            genre=genre,
            lead_instrument=lead_instrument,
            bpm=bpm,
            vocals=vocals_norm,
            duration_tier=tier,
        )

    if not is_with_vocals and not re.search(r"no\s+vocals", sanitized, re.IGNORECASE):
        sanitized = f"{sanitized.rstrip('.')}, pure instrumental score, no vocals."

    return sanitize_gemini_music_prompt(sanitized, duration_tier=tier, vocals=vocals_norm)


# ---------------------------------------------------------------------------
# Audio Format Sniffing, URL Filtering & FFmpeg Transcode + Validation
# ---------------------------------------------------------------------------


def sniff_audio_format(data: bytes | bytearray | memoryview) -> str | None:
    """Detect audio container/codec format from magic bytes, or return None."""
    if not data or len(data) < 4:
        return None
    buf = bytes(data[:16])

    # MP3 ID3 tag
    if buf[:3] == b"ID3":
        return "mp3"

    # AAC ADTS vs MP3 MPEG frame sync (both start with 0xFF and 0xE0 mask)
    if buf[0] == 0xFF and (buf[1] & 0xE0) == 0xE0:
        layer = (buf[1] >> 1) & 0x03
        version = (buf[1] >> 3) & 0x03
        if layer != 0 and version != 1:
            return "mp3"
        if (buf[1] & 0xF6) == 0xF0:
            return "aac"

    # RIFF WAVE
    if len(buf) >= 12 and buf[:4] == b"RIFF" and buf[8:12] == b"WAVE":
        return "wav"

    # WebM / Matroska EBML
    if buf[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"

    # Ogg
    if buf[:4] == b"OggS":
        return "ogg"

    # FLAC
    if buf[:4] == b"fLaC":
        return "flac"

    # MP4 / M4A ('ftyp' at offset 4)
    if len(buf) >= 8 and buf[4:8] == b"ftyp":
        return "m4a"

    return None


_REJECT_URL_RE = re.compile(
    r"lh[3-6]\.googleusercontent\.com|"
    r"googleusercontent\.com/(?:a|pw|og|p)/|"
    r"\.(?:png|jpe?g|gif|webp|svg|ico|css|js|json|woff2?|ttf|otf|html)(?:[?#]|$)|"
    r"=s\d+(?:-c)?|=w\d+-h\d+|"
    r"play\.google\.com/log|clients6\.google\.com|google\.com/(?:complete|search|async|upload)",
    re.IGNORECASE,
)
_ACCEPT_AUDIO_EXT_RE = re.compile(r"\.(?:mp3|wav|ogg|webm|m4a|aac|opus|flac)(?:[?#]|$)", re.IGNORECASE)


def is_likely_audio_url(url: str) -> bool:
    """Return True if URL looks like a real audio/media stream and not an avatar/static asset."""
    if not url or not isinstance(url, str):
        return False
    trimmed = url.strip()
    if len(trimmed) < 8:
        return False
    if _REJECT_URL_RE.search(trimmed):
        return False
    lower = trimmed.lower()
    if lower.startswith("blob:") or lower.startswith("data:audio/"):
        return True
    if _ACCEPT_AUDIO_EXT_RE.search(trimmed):
        return True
    if "contribution.usercontent.google.com" in lower:
        return True
    return False


def is_potentially_audio_response(content_type: str, url: str) -> bool:
    """Return True if an HTTP response's Content-Type/URL could contain generated audio."""
    ct = (content_type or "").strip().lower()
    u = (url or "").strip().lower()
    if not u:
        return False

    if _REJECT_URL_RE.search(u):
        return False

    if u.startswith("blob:") or u.startswith("data:audio/"):
        return True

    if any(
        token in ct
        for token in (
            "audio/",
            "video/mp4",
            "video/webm",
            "application/ogg",
            "application/x-mpegurl",
            "application/vnd.apple.mpegurl",
        )
    ):
        return True

    clean_url = u.split("?", 1)[0].split("#", 1)[0]
    if clean_url.endswith((".mp3", ".wav", ".ogg", ".m4a", ".aac", ".webm", ".opus", ".flac", ".mp4")):
        return True

    if "contribution.usercontent.google.com" in u:
        return True

    if (
        any(
            host in u
            for host in (
                "googleusercontent.com",
                "usercontent.google.com",
                "contribution.usercontent",
                "play.google.com",
                "gemini.google.com",
                "alkalimakersuite",
            )
        )
        and (
            any(tok in ct for tok in ("audio", "octet-stream", "media", "video"))
            or any(tok in u for tok in ("audio", "sound", "music", "stream", "speech"))
        )
    ):
        return True

    if (
        any(tok in u for tok in ("/audio", "/sound", "/music", "generate_music", "get_audio", "soundtrack"))
        and (ct == "" or any(tok in ct for tok in ("octet-stream", "audio", "binary")))
    ):
        return True

    return False


def _resolve_binary(env_key: str, default_name: str) -> str:
    return os.environ.get(env_key, "").strip() or default_name


def probe_audio_duration(file_path: str | Path, *, ffprobe_path: str | None = None) -> float:
    """Return audio duration in seconds via ffprobe, or 0.0 if unreadable."""
    ffprobe = ffprobe_path or _resolve_binary("FFPROBE_PATH", "ffprobe")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=creationflags,
        )
    except (OSError, subprocess.SubprocessError):
        return 0.0

    if proc.returncode != 0:
        return 0.0
    for line in proc.stdout.splitlines():
        cleaned = line.strip()
        if cleaned:
            try:
                val = float(cleaned)
            except ValueError:
                continue
            if math.isfinite(val) and val > 0:
                return round(val, 3)
    return 0.0


def _rms_from_pcm_s16le_wave(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        sampwidth = wf.getsampwidth()
        nframes = wf.getnframes()
        if sampwidth != 2 or nframes <= 0:
            raise wave.Error(f"Unexpected WAV sample width={sampwidth}, frames={nframes}")
        total_sq = 0.0
        total_samples = 0
        chunk_frames = 65536
        while True:
            raw = wf.readframes(chunk_frames)
            if not raw:
                break
            arr = array.array("h")
            arr.frombytes(raw)
            if sys.byteorder != "little":
                arr.byteswap()
            n = len(arr)
            if n:
                total_sq += sum(s * s for s in arr)
                total_samples += n
        if total_samples == 0:
            return 0.0
        return math.sqrt(total_sq / total_samples) / 32768.0


def measure_audio_rms(file_path: str | Path, *, ffmpeg_path: str | None = None) -> float:
    """Return normalized [0..1] audio RMS amplitude across the full file."""
    path_obj = Path(file_path)
    if path_obj.suffix.lower() == ".wav":
        try:
            return _rms_from_pcm_s16le_wave(path_obj)
        except (wave.Error, OSError, EOFError):
            pass

    ffmpeg = ffmpeg_path or _resolve_binary("FFMPEG_PATH", "ffmpeg")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        proc = subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-i",
                str(path_obj),
                "-vn",
                "-f",
                "s16le",
                "-acodec",
                "pcm_s16le",
                "-ac",
                "1",
                "-ar",
                "16000",
                "pipe:1",
            ],
            capture_output=True,
            timeout=30,
            creationflags=creationflags,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GeminiMusicError(f"Failed to decode audio for RMS validation ({path_obj}): {exc}") from exc

    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise GeminiMusicError(f"FFmpeg RMS decode failed for {path_obj}: {err or proc.returncode}")

    pcm = proc.stdout
    usable_len = len(pcm) - (len(pcm) % 2)
    if usable_len < 2:
        return 0.0
    arr = array.array("h")
    arr.frombytes(pcm[:usable_len])
    if sys.byteorder != "little":
        arr.byteswap()
    n = len(arr)
    if n == 0:
        return 0.0
    total_sq = sum(s * s for s in arr)
    return math.sqrt(total_sq / n) / 32768.0


def transcode_audio(
    source_or_bytes: bytes | bytearray | memoryview | str | Path,
    out_path: str | Path,
    audio_format: str = "wav",
    *,
    min_size_bytes: int = DEFAULT_MIN_AUDIO_BYTES,
    min_rms: float = DEFAULT_MIN_WAVE_RMS,
    timeout_s: float = 45.0,
) -> dict[str, Any]:
    """Transcode audio bytes or file to 48kHz stereo PCM WAV or 192k MP3 with atomic write & validation.

    Validates: size >= 10KB, ffprobe duration > 0, and normalized wave RMS > 1e-4.
    Raises ``GeminiMusicError`` immediately on silent, corrupt, or undersized output.
    """
    fmt = str(audio_format or "wav").strip().lower().lstrip(".")
    if fmt not in VALID_AUDIO_FORMATS:
        raise ValueError(f"Unsupported audio_format {audio_format!r}. Expected 'wav' or 'mp3'.")

    target_path = Path(out_path).expanduser().resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg = _resolve_binary("FFMPEG_PATH", "ffmpeg")
    ffprobe = _resolve_binary("FFPROBE_PATH", "ffprobe")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0

    rand_id = f"{os.getpid()}_{uuid.uuid4().hex[:8]}"
    temp_input_path: Path | None = None
    temp_output_path = target_path.with_name(f".{target_path.stem}.{rand_id}.tmp.{fmt}")

    try:
        if isinstance(source_or_bytes, (bytes, bytearray, memoryview)):
            raw_bytes = bytes(source_or_bytes)
            if len(raw_bytes) < 500:
                raise GeminiMusicError(
                    f"transcode_audio: raw input buffer too small ({len(raw_bytes)} bytes < 500)."
                )
            sniffed = sniff_audio_format(raw_bytes)
            ext = f".{sniffed}" if sniffed else ".raw"
            temp_input_path = Path(tempfile.gettempdir()) / f"gemini_music_in_{rand_id}{ext}"
            temp_input_path.write_bytes(raw_bytes)
            source_path = temp_input_path
        else:
            source_path = Path(source_or_bytes).expanduser().resolve()
            if not source_path.is_file() or source_path.stat().st_size < 500:
                size = source_path.stat().st_size if source_path.is_file() else 0
                raise GeminiMusicError(
                    f"transcode_audio: input file missing or too small ({source_path}, size={size})."
                )

        if fmt == "wav":
            codec_args = ["-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
        else:
            codec_args = ["-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2"]

        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(source_path),
            "-vn",
            *codec_args,
            str(temp_output_path),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
                creationflags=creationflags,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise GeminiMusicError(f"transcode_audio: FFmpeg execution failed: {exc}") from exc

        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise GeminiMusicError(
                f"transcode_audio: FFmpeg exited with {proc.returncode}: {detail or 'unknown error'}"
            )

        if not temp_output_path.is_file():
            raise GeminiMusicError("transcode_audio: FFmpeg did not produce an output file.")

        out_size = temp_output_path.stat().st_size
        if out_size < min_size_bytes:
            raise GeminiMusicError(
                f"transcode_audio: output size {out_size} bytes < required minimum {min_size_bytes} bytes."
            )

        duration_s = probe_audio_duration(temp_output_path, ffprobe_path=ffprobe)
        if duration_s <= 0:
            raise GeminiMusicError(
                f"transcode_audio: ffprobe reported invalid duration ({duration_s}s) for {target_path.name}."
            )

        rms = measure_audio_rms(temp_output_path, ffmpeg_path=ffmpeg)
        if rms <= min_rms:
            raise GeminiMusicError(
                f"transcode_audio: silent/near-silent track detected (RMS={rms:.6e} <= {min_rms:.1e}) "
                f"for {target_path.name}."
            )

        os.replace(temp_output_path, target_path)
        return {
            "success": True,
            "output_path": str(target_path),
            "format": fmt,
            "size_bytes": out_size,
            "duration_seconds": duration_s,
            "sample_rate": 48000,
            "channels": 2,
            "rms": round(rms, 6),
        }
    finally:
        if temp_input_path is not None:
            try:
                temp_input_path.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            temp_output_path.unlink(missing_ok=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Async Playwright Page Automation Helpers
# ---------------------------------------------------------------------------


async def capture_debug_artifacts(
    page: Any,
    prefix: str,
    *,
    debug_dir: Path = DEFAULT_DEBUG_DIR,
) -> dict[str, str]:
    """Save full-page screenshot PNG and HTML snapshot to ``.upload-debug/gemini-music``."""
    if page is None:
        return {}
    try:
        resolved_dir = Path(debug_dir).resolve()
        if ".profiles" in resolved_dir.parts:
            resolved_dir = DEFAULT_DEBUG_DIR
        resolved_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe_prefix = re.sub(r"[^a-zA-Z0-9._-]+", "_", prefix or "gemini-music").strip("_") or "gemini-music"
        png_path = resolved_dir / f"{safe_prefix}-{ts}-{uuid.uuid4().hex[:6]}.png"
        html_path = resolved_dir / f"{safe_prefix}-{ts}-{uuid.uuid4().hex[:6]}.html"
        artifacts: dict[str, str] = {}

        async def _save_png() -> None:
            await page.screenshot(path=str(png_path), full_page=True)
            artifacts["screenshot_path"] = str(png_path)

        async def _save_html() -> None:
            content = await page.content()
            html_path.write_text(content, encoding="utf-8")
            artifacts["html_path"] = str(html_path)

        await asyncio.gather(_save_png(), _save_html(), return_exceptions=True)
        return artifacts
    except Exception:
        return {}


async def _find_first_visible(page: Any, selectors: Sequence[str]) -> tuple[Any, str] | tuple[None, None]:
    for selector in selectors:
        try:
            loc = page.locator(selector).first
            if await loc.is_visible():
                return loc, selector
        except Exception:
            continue
    return None, None


async def _is_visible_selector(page: Any, selectors: Sequence[str]) -> bool:
    loc, _ = await _find_first_visible(page, selectors)
    return loc is not None


async def _read_control_label(locator: Any, fallback: str = "") -> str:
    parts: list[str] = []
    for getter in (
        locator.get_attribute("aria-label"),
        locator.get_attribute("title"),
        locator.inner_text(timeout=500),
    ):
        try:
            val = await getter
            if val:
                cleaned = re.sub(r"\s+", " ", str(val)).strip()
                if cleaned and cleaned not in parts:
                    parts.append(cleaned)
        except Exception:
            continue
    return " ".join(parts) if parts else fallback


async def _is_control_checked(locator: Any) -> bool:
    for attr in ("aria-checked", "aria-selected", "aria-pressed"):
        try:
            if (await locator.get_attribute(attr)) == "true":
                return True
        except Exception:
            continue
    return False


async def count_gemini_user_turns(page: Any) -> int:
    for selector in (
        "user-query",
        "[data-test-id='user-query'], [data-testid='user-query'], [data-test-id*='user-query']",
        ".user-query-container",
    ):
        try:
            cnt = await page.locator(selector).count()
            if cnt > 0:
                return int(cnt)
        except Exception:
            continue
    return 0


async def count_gemini_assistant_turns(page: Any) -> int:
    for selector in (
        "model-response:not(dual-model-response model-response), dual-model-response",
        "message-content",
        "[data-test-id='response'], [data-testid='response'], [id^='model-response-message']",
    ):
        try:
            cnt = await page.locator(selector).count()
            if cnt > 0:
                return int(cnt)
        except Exception:
            continue
    return 0


async def is_gemini_stop_button_visible(page: Any) -> bool:
    try:
        user_turns = await count_gemini_user_turns(page)
        if user_turns == 0:
            loc = page.locator(
                ", ".join(
                    [
                        "gem-icon-button.send-button.stop",
                        "button.send-button.stop",
                        'button.send-button[aria-label*="Stop" i]',
                        'button.send-button[aria-label*="Dừng" i]',
                        'button.send-button[aria-label*="Ngừng" i]',
                        '[data-test-id="stop-button"]',
                        '[data-testid="stop-button"]',
                    ]
                )
            ).first
            return bool(await loc.is_visible())
    except Exception:
        pass

    for selector in GEMINI_STOP_GENERATING_SELECTORS:
        try:
            loc = page.locator(selector).first
            if not await loc.is_visible():
                continue
            in_nav = await loc.evaluate(
                """(el) => Boolean(el.closest("nav, side-nav, [data-test-id*='side-nav'], .side-nav-container, chat-history, conversation-list"))"""
            )
            if not in_nav:
                return True
        except Exception:
            continue
    return False


async def check_gemini_auth_or_challenge(page: Any) -> None:
    """Fail fast with LoginRequiredError or ChallengeBlockedError if blocked."""
    url = str(getattr(page, "url", "") or "")
    if _RESTRICTION_URL_RE.search(url):
        raise ChallengeBlockedError(f"Google restricted Gemini service access on this account ({url}).")
    if _CHALLENGE_URL_RE.search(url):
        raise ChallengeBlockedError(f"Gemini challenge page detected ({url}).")
    if _GOOGLE_LOGIN_URL_RE.search(url):
        raise LoginRequiredError(f"Gemini login required (redirected to {url}).")

    try:
        expired = await page.locator(
            '[role="dialog"]:has-text("session expired"), [role="dialog"]:has-text("phiên đã hết hạn")'
        ).first.is_visible()
        if expired:
            raise LoginRequiredError("Gemini session expired dialog detected.")
    except LoginRequiredError:
        raise
    except Exception:
        pass

    try:
        has_captcha = (
            await page.locator(
                "iframe[src*='recaptcha' i], iframe[title*='reCAPTCHA' i], div.g-recaptcha, "
                "iframe[src*='hcaptcha' i], iframe[src*='turnstile' i], .cf-turnstile"
            ).count()
        ) > 0
        if has_captcha:
            raise ChallengeBlockedError("CAPTCHA challenge widget detected on Gemini page.")
    except ChallengeBlockedError:
        raise
    except Exception:
        pass

    try:
        title = await page.title()
        body_text = await page.locator("body").inner_text(timeout=2500)
    except Exception:
        title, body_text = "", ""

    combined_lower = f"{title}\n{body_text}".lower()
    if (
        ("review service restriction" in combined_lower and "entire service unavailable" in combined_lower)
        or ("xem hạn chế về dịch vụ" in combined_lower and "toàn bộ dịch vụ không hoạt động" in combined_lower)
    ):
        raise ChallengeBlockedError("Google restricted Gemini service access on this account.")

    for phrase in _CHALLENGE_PHRASES:
        if phrase in combined_lower:
            raise ChallengeBlockedError(f"Gemini challenge detected ({phrase}).")

    if "sign in to try tools" in combined_lower:
        raise LoginRequiredError('Gemini profile is not signed in ("Sign in to try tools" detected).')

    has_composer = await _is_visible_selector(page, GEMINI_EDITOR_SELECTORS)
    has_login_cta = await _is_visible_selector(page, GEMINI_LOGIN_SELECTORS)
    if has_login_cta and not has_composer:
        raise LoginRequiredError("Gemini Sign in CTA is visible without workspace composer.")


async def dismiss_gemini_disclaimers_and_overlays(page: Any) -> bool:
    """Dismiss Gemini welcome/consent/disclaimer overlays without closing active generation."""
    dismissed = False
    candidate_attr = "data-agy-gemini-dismiss-idx"

    try:
        scan = await page.evaluate(
            """({ structuralSelectors, textPhrases, candidateAttr }) => {
                const doc = document;
                const win = window;
                if (!doc || !win) return { candidateCount: 0, hasStopButton: false, hasOverlayPane: false, hasBackdrop: false };
                for (const stale of Array.from(doc.querySelectorAll(`[${candidateAttr}]`))) {
                    stale.removeAttribute(candidateAttr);
                }
                const candidates = [];
                const seen = new Set();
                for (const selector of structuralSelectors) {
                    try {
                        for (const el of Array.from(doc.querySelectorAll(selector))) {
                            if (!el || el.hidden || seen.has(el)) continue;
                            const st = win.getComputedStyle(el);
                            if (st && (st.display === "none" || st.visibility === "hidden" || Number(st.opacity || "1") === 0)) continue;
                            const rect = el.getBoundingClientRect();
                            if (!rect || rect.width <= 0 || rect.height <= 0) continue;
                            seen.add(el);
                            candidates.push(el);
                            break;
                        }
                    } catch {}
                    if (candidates.length >= 3) break;
                }
                if (candidates.length < 3) {
                    const clickable = [];
                    for (const el of Array.from(doc.querySelectorAll('button, [role="button"], a'))) {
                        if (!el || el.hidden) continue;
                        if (el.closest('gem-menu, [role="menu"], input-area-v2, rich-textarea, .send-button.stop, bard-sidenav, side-nav')) continue;
                        const st = win.getComputedStyle(el);
                        if (st && (st.display === "none" || st.visibility === "hidden" || Number(st.opacity || "1") === 0)) continue;
                        const rect = el.getBoundingClientRect();
                        if (!rect || rect.width <= 0 || rect.height <= 0) continue;
                        clickable.push(el);
                    }
                    for (const phrase of textPhrases) {
                        for (const el of clickable) {
                            if (seen.has(el)) continue;
                            if (String(el.tagName || "").toLowerCase() === "a" && phrase !== "bắt đầu thôi") continue;
                            const txt = String(el.innerText || el.textContent || "").replace(/\\s+/g, " ").trim().toLowerCase();
                            if (!txt || txt.length > 120) continue;
                            if (txt.includes(phrase)) {
                                seen.add(el);
                                candidates.push(el);
                                break;
                            }
                        }
                        if (candidates.length >= 3) break;
                    }
                }
                candidates.forEach((el, idx) => el.setAttribute(candidateAttr, String(idx)));
                let hasStopButton = false;
                for (const el of Array.from(doc.querySelectorAll('gem-icon-button.send-button.stop, button.send-button.stop, [data-test-id="stop-button"], button[aria-label*="Stop" i], button[aria-label*="Dừng" i]'))) {
                    const st = win.getComputedStyle(el);
                    const r = el.getBoundingClientRect();
                    if (st && st.display !== "none" && st.visibility !== "hidden" && r && r.width > 0 && r.height > 0) {
                        hasStopButton = true;
                        break;
                    }
                }
                let hasOverlayPane = false;
                for (const el of Array.from(doc.querySelectorAll('.cdk-overlay-pane, [role="dialog"], mat-dialog-container'))) {
                    const st = win.getComputedStyle(el);
                    const r = el.getBoundingClientRect();
                    if (!st || st.display === "none" || st.visibility === "hidden" || !r || r.width <= 0 || r.height <= 0) continue;
                    const isTooltip = el.classList.contains("mat-mdc-tooltip-panel") || /tooltip/i.test(String(el.className || "")) || el.getAttribute("role") === "tooltip";
                    if (!isTooltip) { hasOverlayPane = true; break; }
                }
                let hasBackdrop = false;
                for (const el of Array.from(doc.querySelectorAll('.cdk-overlay-backdrop'))) {
                    const st = win.getComputedStyle(el);
                    const r = el.getBoundingClientRect();
                    if (st && st.display !== "none" && st.visibility !== "hidden" && r && r.width > 0 && r.height > 0) {
                        hasBackdrop = true;
                        break;
                    }
                }
                return { candidateCount: candidates.length, hasStopButton, hasOverlayPane, hasBackdrop };
            }""",
            {
                "structuralSelectors": list(_DISCLAIMER_STRUCTURAL_SELECTORS),
                "textPhrases": list(_DISCLAIMER_TEXT_PHRASES),
                "candidateAttr": candidate_attr,
            },
        )
    except Exception:
        return False

    candidate_count = int((scan or {}).get("candidateCount", 0))
    if candidate_count > 0:
        for idx in range(candidate_count):
            try:
                btn = page.locator(f'[{candidate_attr}="{idx}"]').first
                if await btn.is_visible():
                    await btn.click(timeout=1500, force=True)
                    await page.wait_for_timeout(250)
                    dismissed = True
            except Exception:
                continue
        try:
            await page.evaluate(
                """(attr) => { for (const el of Array.from(document.querySelectorAll(`[${attr}]`))) el.removeAttribute(attr); }""",
                candidate_attr,
            )
        except Exception:
            pass

    if not scan.get("hasStopButton") and (scan.get("hasOverlayPane") or scan.get("hasBackdrop")):
        if not await is_gemini_stop_button_visible(page):
            try:
                if scan.get("hasOverlayPane"):
                    pane = page.locator('.cdk-overlay-pane:visible, [role="dialog"]:visible, mat-dialog-container:visible').first
                    if await pane.is_visible():
                        await page.keyboard.press("Escape")
                        await page.wait_for_timeout(200)
                        dismissed = True
                if scan.get("hasBackdrop"):
                    backdrop = page.locator(".cdk-overlay-backdrop:visible").first
                    if await backdrop.is_visible():
                        await backdrop.click(timeout=1000, force=True)
                        await page.wait_for_timeout(200)
                        dismissed = True
            except Exception:
                pass

    return dismissed


async def dismiss_gemini_floating_menu(page: Any) -> None:
    """Close lingering Gemini floating menus, backdrops, or onboarding tooltips."""
    for sel in (
        'button:has-text("Got it")',
        'button:has-text("Đã hiểu")',
        'button[aria-label*="Got it" i]',
        'button[aria-label*="Đã hiểu" i]',
        'button[aria-label*="Dismiss" i]',
    ):
        try:
            btn = page.locator(sel).first
            if await btn.is_visible():
                await btn.click(timeout=1500)
                await page.wait_for_timeout(120)
                break
        except Exception:
            continue

    try:
        backdrop = page.locator(".cdk-overlay-backdrop, [data-base-ui-backdrop]").first
        if await backdrop.is_visible():
            await backdrop.click(timeout=1000, force=True)
            await page.wait_for_timeout(120)
    except Exception:
        pass

    try:
        panel = page.locator(
            ".mat-mdc-menu-panel, gem-menu, gem-popover, [role='menu'], [data-base-ui-portal] [role='menu'], "
            "periodic-table-easter-egg .ptable-modal"
        ).first
        if await panel.is_visible():
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(120)
    except Exception:
        pass


async def resolve_gemini_choice_evaluation_if_visible(page: Any) -> bool:
    """Click Choice A if Gemini presents a side-by-side preference evaluation."""
    for sel in (
        "dual-model-response response-selection-panel:first-of-type button",
        "response-selection-panel:first-of-type button",
        'button:has-text("Câu trả lời này hữu ích hơn")',
        'button:has-text("This response is more helpful")',
        'button:has-text("This response is better")',
        'button:has-text("Choose this response")',
    ):
        try:
            btn = page.locator(sel).first
            if await btn.is_visible() and await btn.is_enabled():
                await btn.click(timeout=3000)
                await page.wait_for_timeout(400)
                return True
        except Exception:
            continue
    return False


async def read_gemini_composer_text(page: Any) -> str:
    loc, _ = await _find_first_visible(page, GEMINI_EDITOR_SELECTORS)
    if loc is None:
        return ""
    try:
        val = await loc.evaluate(
            """(el) => {
                const rt = el.closest("rich-textarea");
                const q = rt?.__quill || el.parentElement?.__quill || el.__quill;
                if (q && typeof q.getText === "function") return String(q.getText() || "");
                if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") return String(el.value || "");
                return String(el.innerText || el.textContent || "");
            }"""
        )
        return str(val or "").replace("\u200b", "").strip()
    except Exception:
        return ""


async def wait_for_gemini_composer(page: Any, timeout_s: float = 30.0) -> Any | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        await check_gemini_auth_or_challenge(page)
        loc, _ = await _find_first_visible(page, GEMINI_EDITOR_SELECTORS)
        if loc is not None:
            return loc
        await page.wait_for_timeout(400)
    return None


def _has_conversation_id_in_url(url: str) -> bool:
    return bool(re.search(r"gemini\.google\.com(?:/u/\d+)?/(?:app|task|tasks|notebook|notebooks)/[^/?#]+", url or "", re.IGNORECASE))


async def ensure_gemini_fresh_chat(page: Any, *, timeout_s: float = 30.0) -> None:
    """Open https://gemini.google.com/app, dismiss overlays, and ensure a clean New Chat."""
    await page.goto(GEMINI_APP_URL, wait_until="domcontentloaded", timeout=int(timeout_s * 1000))
    await page.wait_for_timeout(1200)
    await check_gemini_auth_or_challenge(page)
    await dismiss_gemini_disclaimers_and_overlays(page)

    needs_new_chat = (
        _has_conversation_id_in_url(str(page.url or ""))
        or (await count_gemini_user_turns(page)) > 0
        or (await count_gemini_assistant_turns(page)) > 0
        or bool(await read_gemini_composer_text(page))
    )
    if needs_new_chat:
        clicked = False
        for selector in GEMINI_NEW_CHAT_SELECTORS:
            try:
                btn = page.locator(selector).first
                if await btn.is_visible():
                    await btn.click(timeout=3000)
                    clicked = True
                    await page.wait_for_timeout(800)
                    break
            except Exception:
                continue
        if not clicked or _has_conversation_id_in_url(str(page.url or "")):
            await page.goto(GEMINI_APP_URL, wait_until="domcontentloaded", timeout=int(timeout_s * 1000))
            await page.wait_for_timeout(1000)
        await dismiss_gemini_disclaimers_and_overlays(page)

    composer = await wait_for_gemini_composer(page, timeout_s=timeout_s)
    if composer is None:
        raise GeminiMusicError("Could not locate Gemini composer after opening fresh New Chat.")

    if await read_gemini_composer_text(page):
        await composer.click(timeout=2000)
        await page.keyboard.press("Control+a")
        await page.keyboard.press("Backspace")
        await page.wait_for_timeout(150)


_EXCLUDED_CONTROL_ANCESTOR_JS = (
    """(el) => { """
    """if (el.closest('[data-test-id*="conversation-turn"], [data-testid*="conversation-turn"], """
    """model-response, user-query, .conversation-container, message-content')) return true; """
    """if (el.closest('input-area-v2, rich-textarea, .input-area-container')) return false; """
    """return Boolean(el.closest('nav, aside, side-nav, bard-sidenav, [data-test-id*="side-nav"], """
    """.side-nav-container, chat-history, conversation-list, project-sidenav-list-item, """
    """gem-nav-list-item, mat-nav-list, [role="navigation"]')); }"""
)


async def _is_excluded_control(locator: Any) -> bool:
    try:
        return bool(await locator.evaluate(_EXCLUDED_CONTROL_ANCESTOR_JS))
    except Exception:
        return False


async def is_gemini_music_tool_active(page: Any) -> bool:
    """Check whether the Lyria 3.5 Music tool chip, pills, or placeholder is active in composer."""
    for selector in GEMINI_MUSIC_TOOL_ACTIVE_SELECTORS:
        try:
            group = page.locator(selector)
            cnt = min(await group.count(), 12)
            for idx in range(cnt):
                loc = group.nth(idx)
                if not await loc.is_visible():
                    continue
                if await _is_excluded_control(loc):
                    continue
                label = (await _read_control_label(loc, selector)).lower()
                if "nhạc" in label or "music" in label or any(
                    k in label for k in ("thời lượng", "duration", "ngắn", "short", "tiêu chuẩn", "standard", "không lời", "instrumental", "có giọng hát", "with vocals")
                ):
                    return True
        except Exception:
            continue

    for selector in (GEMINI_MUSIC_COMPANION_PILL_SELECTOR, GEMINI_MUSIC_PLACEHOLDER_SELECTOR):
        try:
            group = page.locator(selector)
            cnt = min(await group.count(), 8)
            for idx in range(cnt):
                loc = group.nth(idx)
                if await loc.is_visible() and not await _is_excluded_control(loc):
                    return True
        except Exception:
            continue
    return False


async def _scan_music_tool_menu_control(
    page: Any,
    timeout_s: float,
) -> tuple[Any, str, str, bool] | tuple[None, str, str, bool]:
    """Scan open menus/popovers for the 'Tạo nhạc' / 'Create music' item, excluding sidebar & chat turns."""
    deadline = time.monotonic() + timeout_s
    while True:
        for selector in GEMINI_MUSIC_TOOL_MENU_SELECTORS:
            try:
                group = page.locator(selector)
                cnt = min(await group.count(), 15)
                for idx in range(cnt):
                    loc = group.nth(idx)
                    if not await loc.is_visible():
                        continue
                    if await _is_excluded_control(loc):
                        continue
                    label = await _read_control_label(loc, selector)
                    norm = re.sub(r"\s+", " ", label).strip().lower()
                    if any(
                        bad in norm
                        for bad in ("more options", "tùy chọn khác", "options for", "tùy chọn cho", "delete", "xóa", "share", "chia sẻ")
                    ):
                        continue
                    if any(ok in norm for ok in ("tạo nhạc", "create music", "nhạc", "music")):
                        return loc, selector, label, await _is_control_checked(loc)
            except Exception:
                continue
        if time.monotonic() >= deadline:
            break
        await page.wait_for_timeout(200)
    return None, "", "", False


async def _expand_more_tools_submenu(page: Any) -> bool:
    """Hover/click 'Các công cụ khác' / 'More tools' / 'Other tools' to reveal nested tool items."""
    for selector in GEMINI_MORE_TOOLS_SUBMENU_SELECTORS:
        try:
            group = page.locator(selector)
            cnt = min(await group.count(), 6)
            for idx in range(cnt):
                loc = group.nth(idx)
                if not await loc.is_visible() or await _is_excluded_control(loc):
                    continue
                try:
                    await loc.scroll_into_view_if_needed()
                    await loc.hover(timeout=2000)
                except Exception:
                    pass
                await page.wait_for_timeout(450)
                found_loc, _, _, _ = await _scan_music_tool_menu_control(page, timeout_s=0.6)
                if found_loc is not None:
                    return True
                if (await loc.get_attribute("aria-expanded")) != "true":
                    try:
                        await loc.click(timeout=2500, force=True)
                    except Exception:
                        pass
                    await page.wait_for_timeout(450)
                return True
        except Exception:
            continue
    return False


async def activate_gemini_music_tool(page: Any) -> dict[str, Any]:
    """Open Tools menu (and 'Các công cụ khác' / 'More tools' submenu if needed) and activate 'Tạo nhạc' / 'Create music'."""
    if await is_gemini_music_tool_active(page):
        return {"status": "already_active"}

    await dismiss_gemini_disclaimers_and_overlays(page)
    await dismiss_gemini_floating_menu(page)

    tools_btn, _ = await _find_first_visible(page, GEMINI_TOOLS_MENU_SELECTORS)
    if tools_btn is None:
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline and tools_btn is None:
            await page.wait_for_timeout(300)
            tools_btn, _ = await _find_first_visible(page, GEMINI_TOOLS_MENU_SELECTORS)
    if tools_btn is None:
        raise GeminiMusicError("Could not find Gemini composer Tools button (Tải lên và công cụ / Tools / +).")

    await tools_btn.click(timeout=5000, force=True)
    await page.wait_for_timeout(350)

    try:
        matched_loc, matched_sel, matched_label, matched_checked = await _scan_music_tool_menu_control(
            page, timeout_s=1.2
        )
        if matched_loc is None and await _expand_more_tools_submenu(page):
            matched_loc, matched_sel, matched_label, matched_checked = await _scan_music_tool_menu_control(
                page, timeout_s=4.5
            )
        if matched_loc is None:
            matched_loc, matched_sel, matched_label, matched_checked = await _scan_music_tool_menu_control(
                page, timeout_s=1.0
            )

        if matched_loc is None:
            # Inspect open menu & popover candidates to detect "Sign in to try tools" fail-fast
            candidates: list[str] = []
            try:
                menu_items = page.locator(
                    '.cdk-overlay-pane [role="menuitem"], .cdk-overlay-pane [role="menuitemcheckbox"], '
                    '.cdk-overlay-pane [role="option"], .cdk-overlay-pane gem-menu-item, '
                    '.cdk-overlay-pane button, gem-popover [role="menuitem"], '
                    'gem-popover [role="menuitemcheckbox"], gem-popover gem-menu-item, '
                    'toolbox-drawer button, [role="menu"] button'
                )
                for idx in range(min(await menu_items.count(), 25)):
                    item = menu_items.nth(idx)
                    if await item.is_visible() and not await _is_excluded_control(item):
                        lbl = await _read_control_label(item)
                        if lbl and lbl not in candidates:
                            candidates.append(lbl)
            except Exception:
                pass
            if any(re.search(r"sign in to try tools|đăng nhập", c, re.IGNORECASE) for c in candidates):
                raise LoginRequiredError(
                    f'Gemini profile is not signed in ("Sign in to try tools"). Candidates: {" | ".join(candidates)}'
                )
            raise GeminiMusicError(
                f'Could not find Gemini composer music tool ("Tạo nhạc" / "Create music"). Candidates: {" | ".join(candidates) or "none"}'
            )

        if matched_checked:
            return {"status": "already_active", "selector": matched_sel, "label": matched_label}

        try:
            await matched_loc.click(timeout=3000)
        except Exception:
            await matched_loc.click(timeout=3000, force=True)
        await page.wait_for_timeout(400)

        confirm_deadline = time.monotonic() + 10.0
        confirmed = False
        while time.monotonic() < confirm_deadline:
            if await is_gemini_music_tool_active(page):
                confirmed = True
                break
            await page.wait_for_timeout(300)
        if not confirmed:
            await dismiss_gemini_floating_menu(page)
            await page.wait_for_timeout(300)
            confirmed = await is_gemini_music_tool_active(page)
        if not confirmed:
            raise GeminiMusicError(
                f"Could not confirm Gemini music tool active after clicking {matched_label!r} ({matched_sel})."
            )
        return {"status": "selected", "selector": matched_sel, "label": matched_label}
    finally:
        await dismiss_gemini_floating_menu(page)


async def _find_visible_trigger_outside_menu(page: Any, selectors: Sequence[str]) -> Any | None:
    for selector in selectors:
        try:
            group = page.locator(selector)
            cnt = min(await group.count(), 8)
            for idx in range(cnt):
                loc = group.nth(idx)
                if not await loc.is_visible():
                    continue
                if await _is_excluded_control(loc):
                    continue
                inside_menu = await loc.evaluate(
                    """(el) => Boolean(el.closest('[role="menu"], [role="listbox"], gem-menu, gem-popover, mat-menu-panel, .mat-mdc-menu-panel, .cdk-overlay-pane'))"""
                )
                if not inside_menu:
                    return loc
        except Exception:
            continue
    return None


async def _find_and_click_menu_item(page: Any, pattern: re.Pattern[str], timeout_s: float = 2.5) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for role in ("menuitemradio", "radio", "menuitemcheckbox", "menuitem", "option"):
            try:
                item = page.get_by_role(role, name=pattern).first
                if await item.is_visible() and not await _is_excluded_control(item):
                    await item.scroll_into_view_if_needed()
                    await item.click(timeout=1000, force=True)
                    return True
            except Exception:
                continue

        try:
            panes = page.locator(
                '.cdk-overlay-pane:visible, gem-menu:visible, gem-popover:visible, '
                '[role="menu"]:visible, .mat-mdc-menu-panel:visible, mat-menu-panel:visible, [role="listbox"]:visible'
            )
            pane_count = await panes.count()
            for p_idx in range(pane_count - 1, -1, -1):
                pane = panes.nth(p_idx)
                items = pane.locator(
                    'gem-menu-item, [role="menuitem"], [role="option"], [role="menuitemradio"], '
                    '[role="menuitemcheckbox"], button, .mat-mdc-menu-item, mat-list-item, [role="button"], div[tabindex]'
                )
                item_count = await items.count()
                for j in range(item_count):
                    item = items.nth(j)
                    if not await item.is_visible():
                        continue
                    txt = (await item.inner_text()) or ""
                    if pattern.search(txt):
                        await item.scroll_into_view_if_needed()
                        await item.click(timeout=1000, force=True)
                        return True

                text_targets = pane.locator("span, div, p").filter(has_text=pattern)
                for k in range(await text_targets.count()):
                    el = text_targets.nth(k)
                    if await el.is_visible():
                        await el.scroll_into_view_if_needed()
                        await el.click(timeout=1000, force=True)
                        return True
        except Exception:
            pass

        try:
            fallback = page.locator(
                'gem-menu-item:visible, [role="menuitem"]:visible, [role="menuitemradio"]:visible, '
                '[role="menuitemcheckbox"]:visible, [role="option"]:visible, [role="button"]:visible, '
                'button.mat-mdc-menu-item:visible, .mat-mdc-menu-item:visible, mat-list-item:visible'
            ).filter(has_text=pattern).first
            if await fallback.is_visible() and not await _is_excluded_control(fallback):
                await fallback.scroll_into_view_if_needed()
                await fallback.click(timeout=1000, force=True)
                return True
        except Exception:
            pass

        await page.wait_for_timeout(150)
    return False


async def _apply_dropdown_option(
    page: Any,
    *,
    trigger_selectors: Sequence[str],
    target_pattern: re.Pattern[str],
    menu_open_pattern: re.Pattern[str],
    already_matches_fn: Callable[[str], bool],
    verify_fn: Callable[[str], bool] | None = None,
) -> bool:
    trigger = await _find_visible_trigger_outside_menu(page, trigger_selectors)
    if trigger is None:
        return False

    combined = await _read_control_label(trigger)
    if already_matches_fn(combined):
        return True

    menu_already_open = False
    try:
        menu_already_open = await page.locator(
            '.cdk-overlay-pane:visible, gem-menu:visible, gem-popover:visible, [role="menu"]:visible, .mat-mdc-menu-panel:visible'
        ).filter(has_text=menu_open_pattern).first.is_visible()
    except Exception:
        menu_already_open = False

    if not menu_already_open:
        try:
            await trigger.click(timeout=3000)
        except Exception:
            pass
        try:
            await page.locator(
                '.cdk-overlay-pane:visible, gem-menu:visible, gem-popover:visible, [role="menu"]:visible, .mat-mdc-menu-panel:visible'
            ).first.wait_for(state="visible", timeout=2000)
        except Exception:
            pass
        await page.wait_for_timeout(200)

    clicked = await _find_and_click_menu_item(page, target_pattern)
    if not clicked:
        await dismiss_gemini_floating_menu(page)
        return False

    await page.wait_for_timeout(300)
    await dismiss_gemini_floating_menu(page)

    if verify_fn is None:
        return True

    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        updated = await _find_visible_trigger_outside_menu(page, trigger_selectors)
        if updated is not None and verify_fn(await _read_control_label(updated)):
            return True
        await page.wait_for_timeout(200)
    return False


async def configure_gemini_music_options(
    page: Any,
    *,
    duration: str = "standard",
    vocals: str = "instrumental",
    genre: str = "Nhạc điện ảnh",
) -> dict[str, bool]:
    """Configure Duration, Vocals, and Genre pills in Gemini Lyria 3.5 composer."""
    tier = normalize_duration_tier(duration)
    vocals_norm = normalize_vocals_option(vocals)
    genre_norm = normalize_genre(genre)

    duration_applied = await _apply_dropdown_option(
        page,
        trigger_selectors=DURATION_TRIGGER_SELECTORS,
        target_pattern=DURATION_OPTION_PATTERNS[tier],
        menu_open_pattern=DURATION_MENU_OPEN_PATTERN,
        already_matches_fn=lambda txt: bool(
            DURATION_VERIFY_PATTERNS[tier].search(txt)
            and not DURATION_VERIFY_PATTERNS["standard" if tier == "short" else "short"].search(txt)
        ),
        verify_fn=lambda txt: bool(DURATION_VERIFY_PATTERNS[tier].search(txt)),
    )
    if not duration_applied:
        await dismiss_gemini_floating_menu(page)
        await page.wait_for_timeout(250)
        duration_applied = await _apply_dropdown_option(
            page,
            trigger_selectors=DURATION_TRIGGER_SELECTORS,
            target_pattern=DURATION_OPTION_PATTERNS[tier],
            menu_open_pattern=DURATION_MENU_OPEN_PATTERN,
            already_matches_fn=lambda txt: bool(
                DURATION_VERIFY_PATTERNS[tier].search(txt)
                and not DURATION_VERIFY_PATTERNS["standard" if tier == "short" else "short"].search(txt)
            ),
            verify_fn=lambda txt: bool(DURATION_VERIFY_PATTERNS[tier].search(txt)),
        )

    vocals_applied = await _apply_dropdown_option(
        page,
        trigger_selectors=VOCALS_TRIGGER_SELECTORS,
        target_pattern=VOCALS_OPTION_PATTERNS[vocals_norm],
        menu_open_pattern=VOCALS_MENU_OPEN_PATTERN,
        already_matches_fn=lambda txt: bool(VOCALS_OPTION_PATTERNS[vocals_norm].search(txt)),
    )

    genre_pattern = resolve_genre_pattern(genre_norm)
    genre_applied = await _apply_dropdown_option(
        page,
        trigger_selectors=GENRE_TRIGGER_SELECTORS,
        target_pattern=genre_pattern,
        menu_open_pattern=GENRE_MENU_OPEN_PATTERN,
        already_matches_fn=lambda txt: (genre_norm.lower() in txt.lower() or bool(genre_pattern.search(txt))),
    )

    return {
        "duration_applied": duration_applied,
        "vocals_applied": vocals_applied,
        "genre_applied": genre_applied,
    }


async def fill_gemini_composer(page: Any, prompt_text: str) -> bool:
    """Fill `.ql-editor[contenteditable='true']` and trigger Angular/Quill input events."""
    editor, _ = await _find_first_visible(page, GEMINI_EDITOR_SELECTORS)
    if editor is None:
        return False

    async def _pulse_angular_input() -> None:
        try:
            await editor.click(timeout=2000)
            await editor.focus()
            await page.keyboard.press("End")
            await page.keyboard.type(" ")
            await page.keyboard.press("Backspace")
            await page.wait_for_timeout(200)
        except Exception:
            pass

    for attempt in range(3):
        try:
            await editor.scroll_into_view_if_needed()
            await editor.click(timeout=2000)
            await editor.focus()
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.wait_for_timeout(100)

            # Strategy 1: Quill native setText + Angular InputEvent/change dispatch
            quill_ok = await editor.evaluate(
                """(el, text) => {
                    try {
                        const richText = el.closest("rich-textarea");
                        const quill = richText?.__quill || el.parentElement?.__quill || el.__quill;
                        if (quill && typeof quill.setText === "function") {
                            el.focus();
                            quill.setText(text, "user");
                            if (typeof quill.update === "function") quill.update();
                            if (typeof quill.setSelection === "function") {
                                const len = typeof quill.getLength === "function" ? quill.getLength() : text.length;
                                quill.setSelection(Math.max(0, len - 1), 0, "user");
                            }
                            const InputEventCtor = window.InputEvent || window.Event;
                            try {
                                el.dispatchEvent(new InputEventCtor("beforeinput", { bubbles: true, cancelable: true, composed: true, inputType: "insertText", data: text }));
                                el.dispatchEvent(new InputEventCtor("input", { bubbles: true, cancelable: true, composed: true, inputType: "insertText", data: text }));
                            } catch {
                                el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
                            }
                            el.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
                            if (richText) {
                                richText.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
                                richText.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
                            }
                            return true;
                        }
                    } catch {}
                    return false;
                }""",
                prompt_text,
            )
            if quill_ok:
                await _pulse_angular_input()
                if await read_gemini_composer_text(page):
                    return True

            # Strategy 2: keyboard.insert_text + space + Backspace pulse
            await editor.click(timeout=2000)
            await editor.focus()
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.wait_for_timeout(80)
            await page.keyboard.insert_text(prompt_text)
            await _pulse_angular_input()
            if await read_gemini_composer_text(page):
                return True

            # Strategy 3: locator.fill fallback + space + Backspace pulse
            await editor.fill(prompt_text, timeout=4000)
            await _pulse_angular_input()
            if await read_gemini_composer_text(page):
                return True
        except Exception:
            if attempt < 2:
                await page.wait_for_timeout(300)
    return bool(await read_gemini_composer_text(page))


async def submit_gemini_music_prompt(
    page: Any,
    prompt_text: str,
    *,
    duration: str = "standard",
    vocals: str = "instrumental",
    genre: str = "Nhạc điện ảnh",
) -> None:
    """Fill prompt, re-verify music chip STILL active before Send, click Send, and verify submission."""
    if not await fill_gemini_composer(page, prompt_text):
        raise GeminiMusicError("Could not enter music prompt into Gemini .ql-editor composer.")

    # Re-verify music chip STILL active before Send (activating tool clears composer, so re-fill if needed)
    still_active = await is_gemini_music_tool_active(page)
    if not still_active:
        await activate_gemini_music_tool(page)
        await configure_gemini_music_options(page, duration=duration, vocals=vocals, genre=genre)
        still_active = await is_gemini_music_tool_active(page)
        if still_active:
            await fill_gemini_composer(page, prompt_text)
    if not still_active:
        raise GeminiMusicError(
            "Gemini music tool chip is not active before Send; aborting to prevent text-only chat response."
        )

    if not await read_gemini_composer_text(page):
        if not await fill_gemini_composer(page, prompt_text):
            raise GeminiMusicError("Gemini composer became empty before Send.")

    before_user_turns = await count_gemini_user_turns(page)
    editor, _ = await _find_first_visible(page, GEMINI_EDITOR_SELECTORS)

    for send_attempt in range(1, 4):
        send_btn, _ = await _find_first_visible(page, GEMINI_SEND_BUTTON_SELECTORS)
        if send_btn is None and editor is not None:
            try:
                await editor.click(timeout=2000)
                await page.keyboard.press("End")
                await page.keyboard.type(" ")
                await page.keyboard.press("Backspace")
                await page.wait_for_timeout(400)
            except Exception:
                pass
            send_btn, _ = await _find_first_visible(page, GEMINI_SEND_BUTTON_SELECTORS)

        clicked_send = False
        if send_btn is not None:
            try:
                if await send_btn.is_enabled():
                    await send_btn.click(timeout=5000, force=True)
                    clicked_send = True
            except Exception:
                clicked_send = False

        if not clicked_send and editor is not None:
            try:
                await editor.click(timeout=3000)
                await page.keyboard.press("Enter")
            except Exception:
                pass

        for _ in range(12):
            await page.wait_for_timeout(500)
            stop_visible = await is_gemini_stop_button_visible(page)
            generating = await is_gemini_music_generating(page)
            after_user_turns = await count_gemini_user_turns(page)
            composer_cleared = not bool(await read_gemini_composer_text(page))
            if stop_visible or generating or (
                after_user_turns > before_user_turns and (clicked_send or composer_cleared)
            ):
                return

        if send_attempt < 3 and not await read_gemini_composer_text(page):
            await fill_gemini_composer(page, prompt_text)

    raise GeminiMusicError("Prompt submission failed to trigger Gemini music generation after 3 attempts.")


async def find_gemini_audios(page: Any) -> list[Any]:
    """Return visible audio/player locators inside assistant turns (outside composer)."""
    combined = ", ".join(GEMINI_AUDIO_SELECTORS)
    scope = page.locator("model-response, message-content, chat-window-content").locator(combined)
    try:
        count = min(await scope.count(), 50)
    except Exception:
        return []
    audios: list[Any] = []
    for idx in range(count):
        loc = scope.nth(idx)
        try:
            in_composer = await loc.evaluate(
                """(el) => Boolean(el.closest("input-area-v2, input-container, rich-textarea, .input-area-container, .input-area-switch"))"""
            )
            if not in_composer and await loc.is_visible():
                audios.append(loc)
        except Exception:
            continue
    return audios


async def is_gemini_music_generating(page: Any) -> bool:
    """Detect active Lyria 3.5 synthesis (Stop button, progress bars, Skills: Music, status text)."""
    if await is_gemini_stop_button_visible(page):
        return True

    progress_selectors = (
        '[data-test-id*="music-generating"]',
        '[data-test-id*="audio-generating"]',
        '[data-test-id*="generating"]:not([data-test-id="loading-content-spinner"]):not([data-test-id*="thinking"])',
        "ms-audio-player mat-progress-bar",
        "audio-player mat-progress-bar",
        '[data-test-id*="music"] mat-progress-bar',
        '[data-test-id*="audio"] mat-progress-bar',
        '[data-is-generating="true"]',
        '[data-is-streaming="true"]',
    )
    for selector in progress_selectors:
        try:
            loc = page.locator(selector).first
            if await loc.is_visible():
                in_sidebar = await loc.evaluate(
                    """(el) => Boolean(el.closest("nav, side-nav, [data-test-id*='side-nav'], .side-nav-container, chat-history, conversation-list"))"""
                )
                if not in_sidebar:
                    return True
        except Exception:
            continue

    try:
        latest_turn = page.locator("model-response").last
        if await latest_turn.count() > 0:
            has_skill = await latest_turn.locator(
                'thinking-overlay:has-text("Music"), thinking-overlay:has-text("Nhạc"), '
                '[data-test-id*="thinking-overlay-content"]:has-text("Music"), '
                '[data-test-id*="thinking-overlay-content"]:has-text("Nhạc"), '
                'span:has-text("Skills: Music"), span:has-text("Công cụ: Nhạc"), '
                'div:has-text("Skills: Music"), div:has-text("Công cụ: Nhạc")'
            ).first.is_visible()
            if has_skill:
                is_processing = await latest_turn.locator(
                    "thinking-dots-animation, [aria-busy='true'], .processing-state-visible, .response-container-header-processing-state"
                ).first.is_visible()
                if is_processing:
                    return True
                has_audio = (await latest_turn.locator(", ".join(GEMINI_AUDIO_SELECTORS)).count()) > 0
                turn_text = (await latest_turn.inner_text()).strip()
                is_err = bool(_QUOTA_RE.search(turn_text) or _EXECUTION_ERROR_RE.search(turn_text))
                if not has_audio and not is_err:
                    return True
    except Exception:
        pass

    try:
        status_loc = page.locator(
            'div:has-text("Đang tạo bản nhạc"), div:has-text("Generating music"), '
            'div:has-text("Đang tạo nhạc"), div:has-text("Creating music"), '
            'div:has-text("Generating your track"), div:has-text("Đang tạo bản nhạc của bạn"), '
            'span:has-text("Generating your track"), span:has-text("Đang tạo bản nhạc của bạn"), '
            '[data-test-id*="thinking"]:has-text("Composing"), [data-test-id*="thinking"]:has-text("sáng tác"), '
            'span:has-text("Skills: Music"), span:has-text("Công cụ: Nhạc"), '
            'div:has-text("Skills: Music"), div:has-text("Công cụ: Nhạc")'
        ).first
        if await status_loc.is_visible():
            return True
    except Exception:
        pass

    return False


async def _detect_gemini_music_refusal_or_error(
    page: Any,
    previous_assistant_turns: int,
) -> tuple[str, str] | None:
    """Return (kind, message) if latest assistant turn shows refusal/error/quota/blueprint."""
    try:
        turns = page.locator(", ".join(GEMINI_ASSISTANT_TURN_SELECTORS))
        count = await turns.count()
        if count <= previous_assistant_turns:
            return None
        text = (await turns.nth(count - 1).inner_text()).strip()
    except Exception:
        return None
    if not text:
        return None

    normalized = re.sub(r"\s+", " ", text).strip()
    if _QUOTA_RE.search(normalized):
        return "quota", f"Gemini music quota exhausted: {normalized[:160]}"
    if _EXECUTION_ERROR_RE.search(normalized):
        return "execution", f"Gemini execution error during music generation: {normalized[:160]}"
    for pattern in _REFUSAL_PATTERNS:
        m = pattern.search(normalized)
        if m:
            snippet = normalized[max(0, m.start() - 60) : min(len(normalized), m.end() + 120)]
            return "refusal", f"Gemini refused this music request due to policy/safety limits: {snippet}"
    return None


async def _read_visible_snackbar_error(page: Any) -> str | None:
    try:
        texts = await page.evaluate(
            """() => {
                const sels = ['[matsnackbarlabel]', '.mat-mdc-snack-bar-label', '.mdc-snackbar__label', 'mat-snack-bar-container', 'simple-snack-bar', '[role="alert"]', '[role="status"]'];
                const out = [];
                for (const el of Array.from(document.querySelectorAll(sels.join(','))).slice(0, 8)) {
                    const st = window.getComputedStyle(el);
                    const r = el.getBoundingClientRect();
                    if (!st || st.display === 'none' || st.visibility === 'hidden' || r.width <= 0 || r.height <= 0) continue;
                    const t = String(el.innerText || el.textContent || '').trim();
                    if (t && t.length <= 300) out.push(t);
                }
                return out;
            }"""
        )
        for text in texts or ():
            if _SNACKBAR_ERROR_RE.search(str(text)):
                return str(text)
    except Exception:
        pass
    return None


async def wait_for_gemini_generated_audio(
    page: Any,
    *,
    timeout_s: float = DEFAULT_GENERATION_TIMEOUT_S,
    poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
    previous_assistant_turns: int = 0,
    initial_audio_count: int = 0,
    get_intercepted_buffers: Callable[[], list[bytes]] | None = None,
) -> Any | None:
    """Poll Gemini page up to 300-360s until audio element or stream buffer is ready."""
    effective_timeout_s = min(max(float(timeout_s), 180.0), MAX_GENERATION_TIMEOUT_S)
    started = time.monotonic()

    while True:
        elapsed = time.monotonic() - started
        if elapsed >= effective_timeout_s:
            return None
        if page.is_closed():
            raise GeminiMusicError("Gemini page closed while waiting for music generation.")

        await resolve_gemini_choice_evaluation_if_visible(page)
        await check_gemini_auth_or_challenge(page)

        stop_visible = await is_gemini_stop_button_visible(page)
        generating = stop_visible or await is_gemini_music_generating(page)
        if generating and elapsed + 45.0 > effective_timeout_s and effective_timeout_s < MAX_GENERATION_TIMEOUT_S:
            effective_timeout_s = min(MAX_GENERATION_TIMEOUT_S, effective_timeout_s + 45.0)
            _log(f"Music synthesis actively in progress; extending timeout to {int(effective_timeout_s)}s.")

        audios = await find_gemini_audios(page)
        has_audio_in_dom = len(audios) > initial_audio_count
        if has_audio_in_dom and not stop_visible:
            return audios[-1]

        buffers = get_intercepted_buffers() if get_intercepted_buffers else []
        valid_buf = next(
            (b for b in buffers if b and (len(b) >= 20_000 or (len(b) >= 5000 and sniff_audio_format(b) is not None))),
            None,
        )
        if valid_buf is not None and not stop_visible:
            return audios[-1] if audios else page.locator("body")

        if not has_audio_in_dom and valid_buf is None and not stop_visible and elapsed >= 2.0:
            toast_err = await _read_visible_snackbar_error(page)
            if toast_err and _QUOTA_RE.search(toast_err):
                raise QuotaExhaustedError(f"Gemini quota/rate limit toast: {toast_err}")

            detected = await _detect_gemini_music_refusal_or_error(page, previous_assistant_turns)
            if detected:
                kind, msg = detected
                if kind == "quota":
                    raise QuotaExhaustedError(msg)
                if kind == "refusal":
                    raise PolicyRefusalError(msg)
                raise GeminiMusicError(msg, recoverable=True)

            try:
                latest_turn = page.locator("model-response").last
                if await latest_turn.count() > 0:
                    turn_text = (await latest_turn.inner_text()).strip()
                    if len(turn_text) > 5:
                        if _QUOTA_RE.search(turn_text):
                            raise QuotaExhaustedError(f"Gemini music quota exhausted: {turn_text[:160]}")
                        if _EXECUTION_ERROR_RE.search(turn_text):
                            raise GeminiMusicError(f"Gemini execution error: {turn_text[:160]}", recoverable=True)
                        is_blueprint = bool(_BLUEPRINT_RE.search(turn_text))
                        is_audio_intro = bool(_AUDIO_INTRO_RE.search(turn_text))
                        is_tool_status = bool(_TOOL_STATUS_RE.search(turn_text))
                        if not is_audio_intro and not is_tool_status and (
                            is_blueprint or (elapsed >= 20.0 and len(turn_text) > 80)
                        ):
                            raise GeminiMusicError(
                                f"Gemini responded with musical blueprint text instead of audio: {turn_text[:160]}",
                                recoverable=True,
                                is_blueprint=True,
                            )
            except GeminiMusicError:
                raise
            except Exception:
                pass

            if elapsed >= 45.0 and not await is_gemini_music_generating(page):
                raise GeminiMusicError(
                    "Gemini completed generation without producing an audio element or media stream (idle composer).",
                    recoverable=True,
                )

        if not generating and elapsed > 10.0 and audios and len(audios) > initial_audio_count:
            candidate_urls = await _extract_candidate_audio_urls_from_page(page)
            if any(is_likely_audio_url(u) for u in candidate_urls):
                return audios[-1]

        await page.wait_for_timeout(int(poll_interval_s * 1000))


# ---------------------------------------------------------------------------
# 5-Tier Audio Extraction Engine
# ---------------------------------------------------------------------------


async def _extract_candidate_audio_urls_from_page(page: Any) -> list[str]:
    """Tier 3 DOM + Shadow DOM TreeWalker + performance.getEntriesByType('resource') scan."""
    try:
        urls = await page.evaluate(
            """() => {
                const doc = document;
                if (!doc) return [];
                const matched = [];
                const roots = [doc];
                while (roots.length > 0) {
                    const root = roots.shift();
                    try {
                        matched.push(...Array.from(root.querySelectorAll(
                            "audio, video, source, a[download], a[href^='blob:'], " +
                            "[data-audio-url], [data-src], [data-url], [data-audio], " +
                            "ms-audio-player, audio-player, media-player, video-player, generated-music"
                        )));
                    } catch {}
                    try {
                        const walker = doc.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
                        let node = walker.nextNode();
                        while (node) {
                            if (node.shadowRoot) roots.push(node.shadowRoot);
                            node = walker.nextNode();
                        }
                    } catch {}
                }
                const urls = [];
                for (const el of matched) {
                    const vals = [
                        el.currentSrc, el.src, el.href,
                        el.getAttribute?.("data-audio-url"), el.getAttribute?.("data-src"),
                        el.getAttribute?.("data-url"), el.getAttribute?.("data-audio"),
                        el.getAttribute?.("src"), el.getAttribute?.("href"),
                        el.audioUrl, el.mediaSrc, el.source
                    ];
                    for (const v of vals) {
                        if (typeof v === "string" && v.trim().length > 5) {
                            const s = v.trim();
                            if (/^(?:blob:|data:|https?:)/i.test(s)) urls.push(s);
                        }
                    }
                }
                try {
                    const resources = performance?.getEntriesByType?.("resource") || [];
                    for (const res of resources) {
                        const rawName = String(res?.name || "");
                        const low = rawName.toLowerCase();
                        if (/\\.(?:png|jpe?g|svg|gif|webp|css|js|woff2?)(?:[?#]|$)/.test(low)) continue;
                        if (low.includes("lh3.googleusercontent") || low.includes("googleusercontent.com/a/")) continue;
                        if (/\\.(?:mp3|wav|ogg|webm|m4a)(?:[?#]|$)/.test(low) || low.includes("contribution.usercontent")) {
                            urls.push(rawName);
                        }
                    }
                } catch {}
                return Array.from(new Set(urls));
            }"""
        )
        return [str(u) for u in (urls or []) if isinstance(u, str)]
    except Exception:
        return []


async def _fetch_url_as_bytes(page: Any, url: str) -> bytes | None:
    if url.startswith(("http://", "https://")):
        try:
            resp = await page.request.get(url, timeout=30_000)
            if resp.ok:
                body = await resp.body()
                if body and len(body) >= 1000:
                    return bytes(body)
        except Exception:
            pass

    try:
        b64 = await page.evaluate(
            """async (srcUrl) => {
                try {
                    if (srcUrl.startsWith("data:")) {
                        const parts = srcUrl.split(",");
                        return parts.length > 1 ? parts[1] : null;
                    }
                    const opts = srcUrl.startsWith("blob:") ? undefined : { mode: "cors", credentials: "include" };
                    const resp = await fetch(srcUrl, opts);
                    if (!resp.ok && resp.status !== 0) return null;
                    const blob = await resp.blob();
                    return await new Promise((resolve) => {
                        const reader = new FileReader();
                        reader.onloadend = () => {
                            resolve(typeof reader.result === "string" ? (reader.result.split(",")[1] || null) : null);
                        };
                        reader.onerror = () => resolve(null);
                        reader.readAsDataURL(blob);
                    });
                } catch {
                    return null;
                }
            }""",
            url,
        )
        if b64 and isinstance(b64, str):
            raw = base64.b64decode(b64)
            if len(raw) >= 1000:
                return raw
    except Exception:
        pass
    return None


def _try_transcode_candidate(
    source_or_bytes: bytes | Path,
    out_path: Path,
    audio_format: str,
    errors: list[str],
) -> dict[str, Any] | None:
    try:
        return transcode_audio(source_or_bytes, out_path, audio_format=audio_format)
    except GeminiMusicError as exc:
        errors.append(str(exc))
        return None


async def _trigger_download_and_transcode(
    page: Any,
    out_path: Path,
    audio_format: str,
    errors: list[str],
) -> dict[str, Any] | None:
    """Tier 4: Click Download buttons or More-options -> Download."""
    download_btns = page.locator(
        'button[aria-label*="Download" i], button[aria-label*="Tải xuống" i], '
        'button[aria-label*="Tải bản nhạc" i], button[aria-label*="Tải tệp" i], '
        'button[aria-label*="Tải" i], a[download], [data-test-id*="download"], '
        '[data-test-id*="audio-download"], [data-tooltip*="Download" i], [data-tooltip*="Tải" i], '
        'button:has(mat-icon:has-text("download"))'
    )
    try:
        count = await download_btns.count()
    except Exception:
        count = 0

    for idx in range(count - 1, -1, -1):
        btn = download_btns.nth(idx)
        try:
            if not await btn.is_visible():
                continue
        except Exception:
            continue
        tmp_dl = Path(tempfile.gettempdir()) / f"gemini_dl_{os.getpid()}_{uuid.uuid4().hex[:8]}.tmp"
        try:
            async with page.expect_download(timeout=8000) as dl_info:
                await btn.click(force=True, timeout=3000)
            download = await dl_info.value
            await download.save_as(str(tmp_dl))
            res = _try_transcode_candidate(tmp_dl, out_path, audio_format, errors)
            if res is not None:
                res["extraction_tier"] = "tier4_download_button"
                return res
        except Exception as exc:
            errors.append(f"tier4_btn[{idx}]: {exc}")
        finally:
            try:
                tmp_dl.unlink(missing_ok=True)
            except OSError:
                pass

    more_btns = page.locator(
        'button[aria-label*="More" i], button[aria-label*="Tùy chọn khác" i], '
        'button:has(mat-icon:has-text("more_vert")), button:has(mat-icon:has-text("more_horiz"))'
    )
    try:
        menu_count = await more_btns.count()
    except Exception:
        menu_count = 0

    for j in range(menu_count - 1, -1, -1):
        menu_btn = more_btns.nth(j)
        try:
            if not await menu_btn.is_visible():
                continue
            await menu_btn.click(timeout=2000)
            await page.wait_for_timeout(300)
            dl_item = page.locator(
                '[role="menuitem"]:has-text("Download"), [role="menuitem"]:has-text("Tải"), '
                'button:has-text("Download"), button:has-text("Tải")'
            ).first
            if await dl_item.is_visible():
                tmp_dl = Path(tempfile.gettempdir()) / f"gemini_menu_dl_{os.getpid()}_{uuid.uuid4().hex[:8]}.tmp"
                try:
                    async with page.expect_download(timeout=8000) as dl_info:
                        await dl_item.click(force=True, timeout=3000)
                    download = await dl_info.value
                    await download.save_as(str(tmp_dl))
                    res = _try_transcode_candidate(tmp_dl, out_path, audio_format, errors)
                    if res is not None:
                        res["extraction_tier"] = "tier4_more_menu_download"
                        return res
                finally:
                    try:
                        tmp_dl.unlink(missing_ok=True)
                    except OSError:
                        pass
        except Exception as exc:
            errors.append(f"tier4_menu[{j}]: {exc}")
    return None


async def _trigger_muted_playback_and_rescan(
    page: Any,
    audio_locator: Any,
    out_path: Path,
    intercepted_buffers: list[bytes],
    audio_format: str,
    errors: list[str],
) -> dict[str, Any] | None:
    """Tier 5: Muted media .play() across light + Shadow DOM, click Play, buffer wait, and rescan."""
    try:
        await page.evaluate(
            """() => {
                const doc = document;
                if (!doc) return;
                const mediaEls = [];
                const roots = [doc];
                while (roots.length > 0) {
                    const root = roots.shift();
                    try { mediaEls.push(...Array.from(root.querySelectorAll("audio, video"))); } catch {}
                    try {
                        const walker = doc.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
                        let node = walker.nextNode();
                        while (node) {
                            if (node.shadowRoot) roots.push(node.shadowRoot);
                            node = walker.nextNode();
                        }
                    } catch {}
                }
                for (const m of mediaEls) {
                    try {
                        m.muted = true;
                        m.play?.()?.catch?.(() => {});
                    } catch {}
                }
            }"""
        )
    except Exception:
        pass

    if audio_locator is not None:
        try:
            play_btn = audio_locator.locator(
                'button[aria-label*="Play" i], button[aria-label*="Phát nhạc" i], '
                'button[aria-label*="Phát" i], button:has(mat-icon:has-text("play_arrow")), '
                'button:has(mat-icon:has-text("music_note")), button, [role="button"]'
            ).first
            if await play_btn.is_visible():
                await play_btn.click(force=True, timeout=2000)
        except Exception:
            pass

    await page.wait_for_timeout(3000)

    for buf in sorted(intercepted_buffers, key=len, reverse=True):
        if len(buf) >= 1000:
            res = _try_transcode_candidate(buf, out_path, audio_format, errors)
            if res is not None:
                res["extraction_tier"] = "tier5_playback_network_buffer"
                return res

    for url in [u for u in await _extract_candidate_audio_urls_from_page(page) if is_likely_audio_url(u)]:
        raw = await _fetch_url_as_bytes(page, url)
        if raw:
            res = _try_transcode_candidate(raw, out_path, audio_format, errors)
            if res is not None:
                res["extraction_tier"] = "tier5_playback_rescan_url"
                return res
    return None


async def save_audio_from_page(
    page: Any,
    audio_locator: Any,
    out_path: Path,
    intercepted_buffers: list[bytes],
    *,
    audio_format: str = "wav",
) -> dict[str, Any]:
    """Run the 5-tier audio extraction pipeline and transcode to validated WAV/MP3."""
    errors: list[str] = []

    # Tier 1: Network intercepted buffers (largest first)
    for buf in sorted(intercepted_buffers, key=len, reverse=True):
        if buf and len(buf) >= 1000:
            res = _try_transcode_candidate(buf, out_path, audio_format, errors)
            if res is not None:
                res["extraction_tier"] = "tier1_network_buffer"
                return res

    # Tier 2: Direct DOM <audio>/<video>/<source> src
    try:
        media_locs = page.locator(
            "video[src], audio[src], video-player video, ms-audio-player audio, "
            "generated-music audio, generated-music video, source[src]"
        )
        for idx in range(await media_locs.count()):
            el = media_locs.nth(idx)
            src = await el.evaluate("(node) => node.currentSrc || node.src || ''")
            if isinstance(src, str) and is_likely_audio_url(src):
                raw = await _fetch_url_as_bytes(page, src)
                if raw:
                    res = _try_transcode_candidate(raw, out_path, audio_format, errors)
                    if res is not None:
                        res["extraction_tier"] = "tier2_dom_media_src"
                        return res
    except Exception as exc:
        errors.append(f"tier2: {exc}")

    # Tier 3: Shadow DOM TreeWalker + performance.getEntriesByType('resource')
    for url in [u for u in await _extract_candidate_audio_urls_from_page(page) if is_likely_audio_url(u)]:
        raw = await _fetch_url_as_bytes(page, url)
        if raw:
            res = _try_transcode_candidate(raw, out_path, audio_format, errors)
            if res is not None:
                res["extraction_tier"] = "tier3_shadow_dom_or_perf_resource"
                return res

    # Tier 4: Download button click / more-options menu
    tier4_res = await _trigger_download_and_transcode(page, out_path, audio_format, errors)
    if tier4_res is not None:
        return tier4_res

    # Tier 5: Muted .play() + 3s buffer + rescan
    tier5_res = await _trigger_muted_playback_and_rescan(
        page, audio_locator, out_path, intercepted_buffers, audio_format, errors
    )
    if tier5_res is not None:
        return tier5_res

    detail = "; ".join(errors[:4]) if errors else "no candidate audio stream or download succeeded"
    raise GeminiMusicError(
        f"5-tier audio extraction failed for {out_path.name}: {detail}",
        recoverable=True,
    )


# ---------------------------------------------------------------------------
# Single-Tab Generation & Turbo Multi-Tab Batch Orchestration
# ---------------------------------------------------------------------------


async def _run_single_attempt_on_context(
    context: Any,
    job: MusicJob,
    *,
    attempt: int,
    prompt_text: str,
    timeout_s: float = DEFAULT_GENERATION_TIMEOUT_S,
    debug_dir: Path = DEFAULT_DEBUG_DIR,
) -> dict[str, Any]:
    """Open one tab in ``context``, generate & extract audio, and always close ONLY that tab."""
    out_path = job.normalized_out_path()
    audio_format = job.resolved_format()
    duration_tier = job.resolved_duration()
    vocals_norm = normalize_vocals_option(job.vocals)
    genre_norm = normalize_genre(job.genre)

    page = await context.new_page()
    intercepted_buffers: list[bytes] = []
    pending_tasks: set[asyncio.Task[Any]] = set()

    async def _handle_response(response: Any) -> None:
        try:
            status = int(response.status)
            if 200 <= status < 400:
                headers = response.headers or {}
                content_type = str(headers.get("content-type", "")).lower()
                url = str(response.url or "")
                if is_potentially_audio_response(content_type, url):
                    body = await response.body()
                    if body and len(body) >= 1000:
                        intercepted_buffers.append(bytes(body))
        except Exception:
            pass

    def _on_response(response: Any) -> None:
        task = asyncio.create_task(_handle_response(response))
        pending_tasks.add(task)
        task.add_done_callback(pending_tasks.discard)

    page.on("response", _on_response)
    try:
        await ensure_gemini_fresh_chat(page)
        previous_assistant_turns = await count_gemini_assistant_turns(page)
        initial_audio_count = len(await find_gemini_audios(page))

        await activate_gemini_music_tool(page)
        options_status = await configure_gemini_music_options(
            page,
            duration=duration_tier,
            vocals=vocals_norm,
            genre=genre_norm,
        )

        await submit_gemini_music_prompt(
            page,
            prompt_text,
            duration=duration_tier,
            vocals=vocals_norm,
            genre=genre_norm,
        )

        audio_locator = await wait_for_gemini_generated_audio(
            page,
            timeout_s=timeout_s,
            previous_assistant_turns=previous_assistant_turns,
            initial_audio_count=initial_audio_count,
            get_intercepted_buffers=lambda: intercepted_buffers,
        )

        # Let any in-flight response.body() tasks settle briefly before extraction.
        if pending_tasks:
            await asyncio.gather(*list(pending_tasks), return_exceptions=True)

        has_valid_buf = any(
            len(b) >= 20_000 or (len(b) >= 5000 and sniff_audio_format(b) is not None)
            for b in intercepted_buffers
        )
        if audio_locator is None and not has_valid_buf:
            raise GeminiMusicError(
                f"Timed out waiting for Gemini to generate music track ({int(timeout_s)}s).",
                recoverable=True,
            )

        target_loc = audio_locator or page.locator("body")
        try:
            saved = await save_audio_from_page(
                page,
                target_loc,
                out_path,
                intercepted_buffers,
                audio_format=audio_format,
            )
        except GeminiMusicError:
            await page.wait_for_timeout(1200)
            retry_loc = await wait_for_gemini_generated_audio(
                page,
                timeout_s=15.0,
                previous_assistant_turns=previous_assistant_turns,
                initial_audio_count=initial_audio_count,
                get_intercepted_buffers=lambda: intercepted_buffers,
            )
            saved = await save_audio_from_page(
                page,
                retry_loc or target_loc,
                out_path,
                intercepted_buffers,
                audio_format=audio_format,
            )

        saved.update(
            {
                "prompt": prompt_text,
                "genre": genre_norm,
                "duration_tier": duration_tier,
                "vocals": vocals_norm,
                "attempt": attempt,
                "options": options_status,
            }
        )
        return saved
    except Exception as exc:
        artifacts = await capture_debug_artifacts(
            page,
            f"music-err-{out_path.stem}-a{attempt}",
            debug_dir=debug_dir,
        )
        if isinstance(exc, GeminiMusicError) and not exc.debug_artifacts:
            exc.debug_artifacts = artifacts
        raise
    finally:
        try:
            page.remove_listener("response", _on_response)
        except Exception:
            pass
        for task in list(pending_tasks):
            if not task.done():
                task.cancel()
        if pending_tasks:
            await asyncio.gather(*list(pending_tasks), return_exceptions=True)
        # Close ONLY the temporary tab we opened; never call context.close().
        try:
            await page.close()
        except Exception:
            pass


async def _generate_job_with_retries(
    context: Any,
    job: MusicJob,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_s: float = DEFAULT_GENERATION_TIMEOUT_S,
    debug_dir: Path = DEFAULT_DEBUG_DIR,
) -> dict[str, Any]:
    """Run up to ``max_attempts`` attempts for one job on an already-connected CDP context."""
    duration_tier = job.resolved_duration()
    vocals_norm = normalize_vocals_option(job.vocals)
    genre_norm = normalize_genre(job.genre)
    prompt_text = sanitize_gemini_music_prompt(job.prompt, duration_tier=duration_tier, vocals=vocals_norm)

    last_exc: Exception | None = None
    for attempt in range(1, max(1, int(max_attempts)) + 1):
        try:
            return await _run_single_attempt_on_context(
                context,
                job,
                attempt=attempt,
                prompt_text=prompt_text,
                timeout_s=timeout_s,
                debug_dir=debug_dir,
            )
        except NonRetryableGeminiMusicError:
            raise
        except GeminiMusicError as exc:
            last_exc = exc
            if not exc.recoverable or attempt >= max_attempts:
                raise
            next_attempt = attempt + 1
            if isinstance(exc, PolicyRefusalError) or exc.is_blueprint:
                prompt_text = sanitize_prompt_for_retry(
                    job.prompt,
                    attempt=next_attempt,
                    genre=genre_norm,
                    lead_instrument=job.lead_instrument,
                    bpm=job.bpm,
                    vocals=vocals_norm,
                    duration_tier=duration_tier,
                )
            _log(
                f"Attempt {attempt}/{max_attempts} failed for {job.normalized_out_path().name}: {exc}. "
                f"Retrying attempt {next_attempt}..."
            )
            await asyncio.sleep(1.5)

    assert last_exc is not None
    raise last_exc


def _coerce_music_job(item: MusicJob | Mapping[str, Any]) -> MusicJob:
    if isinstance(item, MusicJob):
        return item
    if isinstance(item, Mapping):
        out_path = item.get("out_path") or item.get("output_path")
        if not out_path:
            raise ValueError("Music job dict must define 'out_path' or 'output_path'.")
        prompt = str(item.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("Music job dict must define non-empty 'prompt'.")
        return MusicJob(
            prompt=prompt,
            out_path=out_path,
            genre=str(item.get("genre") or "Nhạc điện ảnh"),
            duration=str(item.get("duration") or ("short" if item.get("video_type") == "short" else "standard")),
            vocals=str(item.get("vocals") or "instrumental"),
            audio_format=item.get("audio_format"),
            lead_instrument=item.get("lead_instrument"),
            bpm=item.get("bpm"),
            video_type=item.get("video_type"),
            duration_seconds=item.get("duration_seconds"),
        )
    raise TypeError(f"Expected MusicJob or Mapping, got {type(item).__name__}.")


async def async_generate_track(
    prompt: str,
    out_path: str | Path,
    *,
    genre: str = "Nhạc điện ảnh",
    duration: str = "standard",
    vocals: str = "instrumental",
    audio_format: str | None = None,
    profile: str = DEFAULT_PROFILE,
    port: int = DEFAULT_CDP_PORT,
    minimized: bool = True,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_s: float = DEFAULT_GENERATION_TIMEOUT_S,
    debug_dir: Path = DEFAULT_DEBUG_DIR,
) -> dict[str, Any]:
    """Attach via CDP to system Chrome and generate a single validated music track."""
    job = MusicJob(
        prompt=prompt,
        out_path=out_path,
        genre=genre,
        duration=duration,
        vocals=vocals,
        audio_format=audio_format,
    )
    results = await async_generate_tracks_batch(
        [job],
        profile=profile,
        port=port,
        concurrency=1,
        stagger_s=0.0,
        minimized=minimized,
        max_attempts=max_attempts,
        timeout_s=timeout_s,
        debug_dir=debug_dir,
        raise_on_error=True,
    )
    return results[0]


async def async_generate_tracks_batch(
    jobs: Sequence[MusicJob | Mapping[str, Any]],
    *,
    profile: str = DEFAULT_PROFILE,
    port: int = DEFAULT_CDP_PORT,
    concurrency: int = 3,
    stagger_s: float = 15.0,
    minimized: bool = True,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_s: float = DEFAULT_GENERATION_TIMEOUT_S,
    debug_dir: Path = DEFAULT_DEBUG_DIR,
    raise_on_error: bool = True,
) -> list[dict[str, Any]]:
    """Turbo Multi-Tab batch generator with staggered launches, parallel polling & adaptive downshift."""
    coerced = [_coerce_music_job(j) for j in jobs]
    if not coerced:
        return []

    from playwright.async_api import async_playwright

    profile_dir = resolve_profile_dir(profile)
    cdp_url = browser_session.ensure_attached_cdp(
        profile_dir=str(profile_dir),
        port=port,
        auto_start=True,
        minimized=minimized,
    )

    state_lock = asyncio.Lock()
    slot_cond = asyncio.Condition(state_lock)
    active_limit = max(1, int(concurrency))
    active_count = 0
    last_launch_ts = 0.0
    abort_reason: BaseException | None = None
    results: list[dict[str, Any] | None] = [None] * len(coerced)

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(cdp_url, timeout=30_000, is_local=True)
        try:
            contexts = browser.contexts
            if not contexts:
                raise RuntimeError(f"Attached Chrome at {cdp_url} exposed no default persistent context.")
            context = contexts[0]

            async def _acquire_staggered_slot() -> None:
                nonlocal active_count, last_launch_ts
                sleep_s = 0.0
                async with slot_cond:
                    while active_count >= active_limit and abort_reason is None:
                        await slot_cond.wait()
                    if abort_reason is not None:
                        raise abort_reason
                    active_count += 1
                    now = time.monotonic()
                    if stagger_s > 0 and last_launch_ts > 0:
                        scheduled = max(now, last_launch_ts + stagger_s)
                        sleep_s = scheduled - now
                        last_launch_ts = scheduled
                    else:
                        last_launch_ts = now
                if sleep_s > 0:
                    try:
                        await asyncio.sleep(sleep_s)
                    except BaseException:
                        await _release_slot()
                        raise

            async def _release_slot() -> None:
                nonlocal active_count
                async with slot_cond:
                    active_count = max(0, active_count - 1)
                    slot_cond.notify_all()

            async def _downshift_concurrency(reason: str) -> bool:
                nonlocal active_limit
                async with slot_cond:
                    if active_limit > 1:
                        new_limit = max(1, active_limit - 1)
                        _log(f"Rate-limit/quota pressure ({reason}); adaptive downshift concurrency {active_limit} -> {new_limit}.")
                        active_limit = new_limit
                        slot_cond.notify_all()
                        return True
                    return False

            async def _run_job(idx: int, job: MusicJob) -> None:
                nonlocal abort_reason
                duration_tier = job.resolved_duration()
                vocals_norm = normalize_vocals_option(job.vocals)
                genre_norm = normalize_genre(job.genre)
                prompt_text = sanitize_gemini_music_prompt(
                    job.prompt, duration_tier=duration_tier, vocals=vocals_norm
                )

                downshift_retries = 0
                max_downshift_retries = max(0, int(concurrency) - 1)
                attempt = 1

                while True:
                    if abort_reason is not None:
                        raise abort_reason

                    await _acquire_staggered_slot()
                    try:
                        res = await _run_single_attempt_on_context(
                            context,
                            job,
                            attempt=attempt,
                            prompt_text=prompt_text,
                            timeout_s=timeout_s,
                            debug_dir=debug_dir,
                        )
                        results[idx] = res
                        return
                    except (LoginRequiredError, ChallengeBlockedError) as fatal_exc:
                        abort_reason = fatal_exc
                        async with slot_cond:
                            slot_cond.notify_all()
                        raise
                    except QuotaExhaustedError as q_exc:
                        downshifted = await _downshift_concurrency(str(q_exc))
                        if downshifted and downshift_retries < max_downshift_retries:
                            downshift_retries += 1
                            cooldown_s = min(max(stagger_s, 2.0), 15.0) if stagger_s > 0 else 0.0
                            if cooldown_s > 0:
                                await asyncio.sleep(cooldown_s)
                            continue
                        if raise_on_error:
                            raise
                        results[idx] = {
                            "success": False,
                            "output_path": str(job.normalized_out_path()),
                            "error": str(q_exc),
                            "error_type": type(q_exc).__name__,
                        }
                        return
                    except GeminiMusicError as rec_exc:
                        if not rec_exc.recoverable or attempt >= max_attempts:
                            if raise_on_error:
                                raise
                            results[idx] = {
                                "success": False,
                                "output_path": str(job.normalized_out_path()),
                                "error": str(rec_exc),
                                "error_type": type(rec_exc).__name__,
                                "debug_artifacts": rec_exc.debug_artifacts,
                            }
                            return
                        attempt += 1
                        if isinstance(rec_exc, PolicyRefusalError) or rec_exc.is_blueprint:
                            prompt_text = sanitize_prompt_for_retry(
                                job.prompt,
                                attempt=attempt,
                                genre=genre_norm,
                                lead_instrument=job.lead_instrument,
                                bpm=job.bpm,
                                vocals=vocals_norm,
                                duration_tier=duration_tier,
                            )
                        await asyncio.sleep(1.5)
                    finally:
                        await _release_slot()

            tasks = [asyncio.create_task(_run_job(idx, job)) for idx, job in enumerate(coerced)]
            await asyncio.gather(*tasks)
        finally:
            try:
                await browser.close()
            except Exception:
                pass

    return [r for r in results if r is not None]


def _run_coro_sync(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def generate_track(
    prompt: str,
    out_path: str | Path,
    *,
    genre: str = "Nhạc điện ảnh",
    duration: str = "standard",
    vocals: str = "instrumental",
    audio_format: str | None = None,
    profile: str = DEFAULT_PROFILE,
    port: int = DEFAULT_CDP_PORT,
    minimized: bool = True,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_s: float = DEFAULT_GENERATION_TIMEOUT_S,
    debug_dir: Path = DEFAULT_DEBUG_DIR,
) -> dict[str, Any]:
    """Synchronously attach via CDP and generate a single validated music track."""
    return _run_coro_sync(
        async_generate_track(
            prompt,
            out_path,
            genre=genre,
            duration=duration,
            vocals=vocals,
            audio_format=audio_format,
            profile=profile,
            port=port,
            minimized=minimized,
            max_attempts=max_attempts,
            timeout_s=timeout_s,
            debug_dir=debug_dir,
        )
    )


def generate_tracks_batch(
    jobs: Sequence[MusicJob | Mapping[str, Any]],
    *,
    profile: str = DEFAULT_PROFILE,
    port: int = DEFAULT_CDP_PORT,
    concurrency: int = 3,
    stagger_s: float = 15.0,
    minimized: bool = True,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout_s: float = DEFAULT_GENERATION_TIMEOUT_S,
    debug_dir: Path = DEFAULT_DEBUG_DIR,
    raise_on_error: bool = True,
) -> list[dict[str, Any]]:
    """Synchronously run Turbo Multi-Tab batch generation via attached Chrome CDP."""
    return _run_coro_sync(
        async_generate_tracks_batch(
            jobs,
            profile=profile,
            port=port,
            concurrency=concurrency,
            stagger_s=stagger_s,
            minimized=minimized,
            max_attempts=max_attempts,
            timeout_s=timeout_s,
            debug_dir=debug_dir,
            raise_on_error=raise_on_error,
        )
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gemini_music",
        description="Generate Lyria 3.5 background music via Gemini Web over attached Chrome CDP.",
    )
    parser.add_argument("--prompt", required=True, help="Music generation prompt.")
    parser.add_argument(
        "--genre",
        default="Nhạc điện ảnh",
        help=f"Music genre (default: 'Nhạc điện ảnh'). Supported: {', '.join(VALID_GEMINI_MUSIC_GENRES)}",
    )
    parser.add_argument(
        "--duration",
        choices=VALID_DURATIONS,
        default="standard",
        help="Gemini duration tier: 'short' (~30s) or 'standard' (~3m).",
    )
    parser.add_argument(
        "--vocals",
        choices=VALID_VOCALS,
        default="instrumental",
        help="Vocals option: 'instrumental', 'with_vocals', or 'custom'.",
    )
    parser.add_argument("--out", required=True, help="Output audio path (.wav or .mp3).")
    parser.add_argument(
        "--format",
        choices=VALID_AUDIO_FORMATS,
        default=None,
        help="Explicit output format ('wav' or 'mp3'). Defaults to --out suffix or 'wav'.",
    )
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE,
        help=f"Chrome profile name or path (default: {DEFAULT_PROFILE}).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_CDP_PORT,
        help=f"Attached Chrome CDP port (default: {DEFAULT_CDP_PORT}).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_GENERATION_TIMEOUT_S,
        help=f"Generation timeout in seconds (default: {int(DEFAULT_GENERATION_TIMEOUT_S)}).",
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=DEFAULT_MAX_ATTEMPTS,
        help=f"Max attempts with prompt sanitization escalation (default: {DEFAULT_MAX_ATTEMPTS}).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON result to stdout.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        result = generate_track(
            args.prompt,
            args.out,
            genre=args.genre,
            duration=args.duration,
            vocals=args.vocals,
            audio_format=args.format,
            profile=args.profile,
            port=args.port,
            max_attempts=args.max_attempts,
            timeout_s=args.timeout,
        )
    except Exception as exc:
        err_payload: dict[str, Any] = {
            "success": False,
            "error": str(exc),
            "type": type(exc).__name__,
        }
        if isinstance(exc, GeminiMusicError) and exc.debug_artifacts:
            err_payload["debug_artifacts"] = exc.debug_artifacts
        print(json.dumps(err_payload, indent=2, ensure_ascii=False), file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(
            f"Generated {result['output_path']} "
            f"({result['duration_seconds']}s, {result['size_bytes']} bytes, RMS={result['rms']})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
