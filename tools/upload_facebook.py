"""Facebook & Meta Business Suite Playwright/CDP uploader for Folded Systems.

Supports running both directly (`python tools/upload_facebook.py`) and as a
module (`python -m tools.upload_facebook`). Controls system Google Chrome on
`.profiles/life` using explicit visible foreground focus for one-time manual
login and hidden off-focus execution for automated uploads, attaching via
Playwright CDP and `DOM.setFileInputFiles` so 1080p MP4 masters (1.0-1.6 GB)
and Reels (60-105 MB) upload cleanly without Playwright's 50 MiB file cap.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
from typing import Any, Awaitable, Callable, Sequence, TypeVar
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.browser_session import (  # noqa: E402
    DEFAULT_CDP_HOST,
    DEFAULT_CDP_PORT,
    cdp_state_path,
    query_cdp_version,
    resolve_chrome_executable,
    sanitize_chrome_exit_state,
    stop_attached_chrome,
)
from tools.upload_youtube import (  # noqa: E402
    DEFAULT_PROFILE,
    DEFAULT_TARGET_CHANNEL_ID,
    parse_youtube_package,
    resolve_profile_dir,
)

DEFAULT_PAGE_NAME = "Folded Systems"
DEFAULT_PAGE_USERNAME = "foldedsystems"
DEFAULT_PAGE_URL = "https://www.facebook.com/foldedsystems"
DEFAULT_PAGE_PROFILE_ID = "61597448036266"
DEFAULT_ASSET_ID = "1484190744782083"
DEFAULT_FORBIDDEN_PAGES: tuple[str, ...] = (
    "Euro Echoes",
    "Viral Hub",
    "Islamic Lore",
    "Paper Cities & Battles",
    "Wealth History",
)
FORBIDDEN_EPISODE_IDS: frozenset[str] = frozenset({"ep01-carcassonne"})

DEFAULT_YOUTUBE_CHANNEL_URL = f"https://www.youtube.com/channel/{DEFAULT_TARGET_CHANNEL_ID}"
DEFAULT_SCHEDULE_PATH = REPO_ROOT / "studio" / "schedule.json"
DEFAULT_FB_SCHEDULE_PATH = REPO_ROOT / "studio" / "facebook_schedule.json"
DEFAULT_EXPORTS_DIR = REPO_ROOT / "exports"
DEBUG_DIR = REPO_ROOT / ".upload-debug" / "facebook"

META_BASE_URL = "https://business.facebook.com"
FACEBOOK_HOME_URL = "https://www.facebook.com/"
META_PLANNER_URL_TMPL = f"{META_BASE_URL}/latest/content_calendar?asset_id={{asset_id}}"
META_SCHEDULED_URL_TMPL = f"{META_BASE_URL}/latest/posts/scheduled_posts?asset_id={{asset_id}}"
META_POST_COMPOSER_URL_TMPL = f"{META_BASE_URL}/latest/composer?asset_id={{asset_id}}"
META_REEL_COMPOSER_URL_TMPL = f"{META_BASE_URL}/latest/reels_composer?asset_id={{asset_id}}"

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")
META_MAX_SCHEDULE_DAYS = 29
CDP_FILE_TRANSFER_THRESHOLD_BYTES = 45 * 1024 * 1024
DEFAULT_UPLOAD_TIMEOUT_S = 45 * 60.0
DEFAULT_STALL_TIMEOUT_S = 10 * 60.0

T = TypeVar("T")

_FB_LOGIN_URL_RE = re.compile(
    r"facebook\.com/(?:login(?:\.php)?|login_with_facebook)|business\.facebook\.com/business/loginpage",
    re.IGNORECASE,
)
_FB_CHALLENGE_URL_RE = re.compile(
    r"two_step_verification|checkpoint|captcha|arkoselabs|cdn-cgi/challenge",
    re.IGNORECASE,
)
_FB_LOGIN_TEXT_RE = re.compile(
    r"get started with business tools|log in to (?:meta )?business (?:suite|tools)|"
    r"you are not logged in|please log in to continue|your session has expired|"
    r"log into facebook|create new account|đăng nhập facebook|tạo tài khoản mới|"
    r"bạn chưa đăng nhập|vui lòng đăng nhập để tiếp tục|phiên đăng nhập(?: của bạn)? đã hết hạn",
    re.IGNORECASE,
)
_FB_CHALLENGE_TEXT_RE = re.compile(
    r"confirm your identity|two-factor authentication|enter the code|verify it'?s you|"
    r"security check|xác minh danh tính|xác thực hai yếu tố|nhập mã bảo mật",
    re.IGNORECASE,
)
_HORIZON_ERROR_RE = re.compile(
    r"can'?t be scheduled more than|cannot be scheduled more than|"
    r"more than \d+ days in advance|between \d+ minutes and \d+ days|"
    r"within \d+ days|too far in the future|must be scheduled between|"
    r"không thể lên lịch quá \d+ ngày|chọn ngày trong vòng \d+ ngày",
    re.IGNORECASE,
)
_SCHEDULED_CONFIRM_TEXT_RE = re.compile(
    r"your (?:post|video|reel) (?:has been |is )?scheduled|"
    r"post scheduled|reel scheduled|successfully scheduled|"
    r"đã lên lịch (?:bài viết|video|thước phim)",
    re.IGNORECASE,
)
_UPLOAD_ACTIVITY_TEXT_RE = re.compile(
    r"\b(?:uploading|processing|saving|checking)\b\s*(?:\d{1,3}%|\.{3}|…)|"
    r"\b(?:uploading|processing|saving|checking)\s+(?:media|video|reel|post|draft|changes|audio|copyright)\b|"
    r"đang tải|đang xử lý|đang lưu",
    re.IGNORECASE,
)

_EN_MONTHS_LONG = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)
_EN_MONTHS_SHORT = (
    "jan", "feb", "mar", "apr", "may", "jun",
    "jul", "aug", "sep", "oct", "nov", "dec",
)


class NonRetryableFacebookError(RuntimeError):
    """Error that must fail fast without retrying UI steps."""


class LoginRequiredError(NonRetryableFacebookError):
    """Raised when `.profiles/life` is not logged into Facebook / Meta Business Suite."""


class ChallengeBlockedError(NonRetryableFacebookError):
    """Raised when Facebook shows CAPTCHA, 2FA, or an identity checkpoint."""


class PageGuardError(NonRetryableFacebookError):
    """Raised when active Meta Business Suite asset does not match Folded Systems."""


class ForbiddenEpisodeError(NonRetryableFacebookError):
    """Raised when attempting to upload a local-only forbidden episode."""


class ScheduleHorizonExceededError(NonRetryableFacebookError):
    """Raised when target publish timestamp exceeds Meta's forward scheduling window."""

    def __init__(self, message: str, *, earliest_schedulable_on: str | None = None) -> None:
        super().__init__(message)
        self.earliest_schedulable_on = earliest_schedulable_on


@dataclass
class FacebookUploadJob:
    """Normalized metadata and asset paths for one Facebook Video or Reel upload."""

    episode_id: str
    asset: str  # main | short01 | short02
    media_kind: str  # video_16x9 | reel_9x16
    video_path: Path
    title: str
    description: str
    tags: list[str] = field(default_factory=list)
    thumbnail_path: Path | None = None
    subtitles_path: Path | None = None
    schedule_at: str | None = None  # ISO-8601 aware timestamp
    target_page_name: str = DEFAULT_PAGE_NAME
    target_asset_id: str = DEFAULT_ASSET_ID
    forbidden_page_names: tuple[str, ...] = DEFAULT_FORBIDDEN_PAGES
    package_path: Path | None = None

    def to_summary(self) -> dict[str, Any]:
        """Return a JSON-serializable summary of this Facebook job."""
        data = asdict(self)
        for key in ("video_path", "thumbnail_path", "subtitles_path", "package_path"):
            if data[key] is not None:
                data[key] = str(data[key])
        data["forbidden_page_names"] = list(self.forbidden_page_names)
        data["video_size_bytes"] = (
            self.video_path.stat().st_size if self.video_path.is_file() else 0
        )
        data["title_chars"] = len(self.title)
        data["description_chars"] = len(self.description)
        return data


@dataclass
class ManagedChromeProcess:
    """Handle for a Playwright-controlled external system Chrome session."""

    cdp_url: str
    port: int
    profile_dir: Path
    pid: int | None
    watchdog_pid: int | None
    visible: bool

    def stop(self) -> None:
        if sys.platform == "win32":
            for target_pid in (self.watchdog_pid, self.pid):
                if target_pid:
                    try:
                        subprocess.run(
                            ["taskkill", "/PID", str(target_pid), "/T", "/F"],
                            capture_output=True,
                            timeout=5,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                    except Exception:
                        pass
        stop_attached_chrome(profile_dir=str(self.profile_dir), port=self.port)


def _log(msg: str) -> None:
    print(f"[upload_facebook] {msg}", file=sys.stderr, flush=True)


def _norm_text(raw: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", raw or "")).strip()


def _normalize_editable_text(raw: str) -> str:
    cleaned = re.sub(r"[\u200b-\u200f\ufeff]", "", raw or "")
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", cleaned)).strip()


def _ps_encoded_command(script: str) -> str:
    return base64.b64encode(script.encode("utf-16le")).decode("ascii")


def build_chrome_launch_args(
    profile_dir: str | os.PathLike[str],
    port: int,
    *,
    visible: bool,
    window_size: str = "1920,1080",
    mute_audio: bool = True,
) -> list[str]:
    """Build Chrome flags matching create-video-headless-ui externalChromeContext."""
    resolved_dir = str(Path(profile_dir).expanduser().resolve())
    args = [
        f"--user-data-dir={resolved_dir}",
        f"--remote-debugging-address={DEFAULT_CDP_HOST}",
        f"--remote-debugging-port={int(port)}",
        f"--window-size={window_size}",
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--disable-backgrounding-occluded-windows",
        "--disable-blink-features=AutomationControlled",
        "--disable-session-crashed-bubble",
        "--hide-crash-restore-bubble",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-infobars",
        "--disable-save-password-bubble",
        "--enforce-webrtc-ip-permission-check",
    ]
    if mute_audio:
        args.append("--mute-audio")
    if visible:
        args.extend(["--window-position=0,0", "--start-maximized"])
    else:
        args.extend(["--window-position=0,0"])
    args.append("about:blank")
    return args


def _reserve_cdp_port(preferred_port: int = DEFAULT_CDP_PORT) -> int:
    for candidate in (preferred_port, 0):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind((DEFAULT_CDP_HOST, candidate))
                return int(sock.getsockname()[1])
        except OSError:
            continue
    raise RuntimeError(f"Could not bind loopback CDP port (preferred={preferred_port}).")


_WIN_LAUNCH_CHROME_PS = r"""
$ErrorActionPreference = "Stop"
$chrome = [Environment]::GetEnvironmentVariable("PAPERCRAFT_CHROME_EXECUTABLE")
$arguments = [Environment]::GetEnvironmentVariable("PAPERCRAFT_CHROME_ARGUMENTS") | ConvertFrom-Json
$show = [int][Environment]::GetEnvironmentVariable("PAPERCRAFT_CHROME_SHOW")
$parentPid = [int][Environment]::GetEnvironmentVariable("PAPERCRAFT_CHROME_PARENT_PID")
$windowStyle = if ($show -eq 1) { "Maximized" } else { "Hidden" }

$process = Start-Process -FilePath $chrome -ArgumentList $arguments -WindowStyle $windowStyle -PassThru
if (-not $process) { throw "Chrome process could not be started." }
$chromePid = $process.Id

if ($show -eq 0) {
  $hideScript = @'
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -Name WinHide -Namespace PapercraftNative -MemberDefinition '[DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr h, int c); [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow(); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);'
$orig = [PapercraftNative.WinHide]::GetForegroundWindow()
$deadline = [DateTime]::UtcNow.AddSeconds(6)
while ([DateTime]::UtcNow -lt $deadline) {
  $p = Get-Process -Id __CHROME_PID__ -ErrorAction SilentlyContinue
  if (-not $p) { break }
  $p.Refresh()
  if ($p.MainWindowHandle -ne [IntPtr]::Zero) {
    [PapercraftNative.WinHide]::ShowWindowAsync($p.MainWindowHandle, 0) | Out-Null
    if ($orig -ne [IntPtr]::Zero -and [PapercraftNative.WinHide]::GetForegroundWindow() -eq $p.MainWindowHandle) {
      [PapercraftNative.WinHide]::SetForegroundWindow($orig) | Out-Null
    }
    break
  }
  Start-Sleep -Milliseconds 50
}
'@
  $hideBody = $hideScript.Replace('__CHROME_PID__', [string]$chromePid)
  $hideEnc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($hideBody))
  Start-Process -FilePath "powershell" -ArgumentList @(
    "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-EncodedCommand", $hideEnc
  ) -WindowStyle Hidden | Out-Null
}

$watchCmd = '$parent = ' + $parentPid + '; $chrome = ' + $chromePid + '; while (Get-Process -Id $parent -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 1 }; taskkill /PID $chrome /T /F | Out-Null'
$watchdog = Start-Process -FilePath "powershell" -ArgumentList @(
  "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-Command", $watchCmd
) -WindowStyle Hidden -PassThru
Write-Output "$chromePid|$($watchdog.Id)"
"""

_WIN_BRING_FRONT_PS = r"""
$ErrorActionPreference = "SilentlyContinue"
$profileDir = [Environment]::GetEnvironmentVariable("PAPERCRAFT_FOCUS_PROFILE_DIR")
if ([string]::IsNullOrWhiteSpace($profileDir)) { exit 0 }
$normalized = $profileDir.Replace("/", "\").ToLowerInvariant()
$rows = Get-CimInstance Win32_Process -Filter "name='chrome.exe'" |
  Where-Object { $_.CommandLine -and $_.CommandLine.Replace("/", "\").ToLowerInvariant().Contains($normalized) }
if (-not $rows) { exit 0 }

Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class PapercraftWinFocus {
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);
}
"@

foreach ($row in $rows) {
  $p = Get-Process -Id $row.ProcessId -ErrorAction SilentlyContinue
  if ($null -eq $p -or $p.MainWindowHandle -eq 0) { continue }
  [PapercraftWinFocus]::ShowWindow($p.MainWindowHandle, 3) | Out-Null
  [PapercraftWinFocus]::SetWindowPos($p.MainWindowHandle, [IntPtr](-1), 0, 0, 0, 0, 0x0013) | Out-Null
  [PapercraftWinFocus]::SetWindowPos($p.MainWindowHandle, [IntPtr](-2), 0, 0, 0, 0, 0x0013) | Out-Null
  [PapercraftWinFocus]::BringWindowToTop($p.MainWindowHandle) | Out-Null
  [PapercraftWinFocus]::SetForegroundWindow($p.MainWindowHandle) | Out-Null
}
"""


def _bring_chrome_windows_to_front_win32(profile_dir: Path) -> None:
    if sys.platform != "win32":
        return
    env = dict(os.environ)
    env["PAPERCRAFT_FOCUS_PROFILE_DIR"] = str(profile_dir.resolve())
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-EncodedCommand",
                _ps_encoded_command(_WIN_BRING_FRONT_PS),
            ],
            env=env,
            capture_output=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


async def _show_playwright_window_async(page: Any, profile_dir: Path) -> None:
    """Restore, maximize, and bring Playwright Chrome window to the user's foreground."""
    ctx = getattr(page, "context", None)
    if ctx is not None and hasattr(ctx, "new_cdp_session"):
        try:
            cdp = await ctx.new_cdp_session(page)
            try:
                win = await cdp.send("Browser.getWindowForTarget")
                win_id = win.get("windowId") if isinstance(win, dict) else None
                if isinstance(win_id, int):
                    bounds = (win.get("bounds") or {}) if isinstance(win, dict) else {}
                    if bounds.get("windowState") != "maximized":
                        await cdp.send(
                            "Browser.setWindowBounds",
                            {"windowId": win_id, "bounds": {"windowState": "maximized"}},
                        )
                    await cdp.send(
                        "Browser.setWindowBounds",
                        {"windowId": win_id, "bounds": {"left": 0, "top": 0}},
                    )
            finally:
                await cdp.detach()
        except Exception:
            pass
    try:
        await page.bring_to_front()
    except Exception:
        pass
    _bring_chrome_windows_to_front_win32(profile_dir)


def launch_managed_chrome(
    profile_dir: Path,
    *,
    preferred_port: int = DEFAULT_CDP_PORT,
    visible: bool,
    wait_timeout_s: float = 25.0,
    mute_audio: bool = True,
) -> ManagedChromeProcess:
    """Start external system Chrome with explicit visible or hidden window focus policy."""
    abs_profile = Path(profile_dir).expanduser().resolve()
    stop_attached_chrome(profile_dir=str(abs_profile), port=preferred_port)
    sanitize_chrome_exit_state(str(abs_profile))

    chrome_exe = resolve_chrome_executable()
    port = _reserve_cdp_port(preferred_port)
    args = build_chrome_launch_args(abs_profile, port, visible=visible, mute_audio=mute_audio)

    pid: int | None = None
    watchdog_pid: int | None = None
    if sys.platform == "win32":
        env = dict(os.environ)
        env["PAPERCRAFT_CHROME_EXECUTABLE"] = chrome_exe
        env["PAPERCRAFT_CHROME_ARGUMENTS"] = json.dumps(args)
        env["PAPERCRAFT_CHROME_SHOW"] = "1" if visible else "0"
        env["PAPERCRAFT_CHROME_PARENT_PID"] = str(os.getpid())
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-EncodedCommand",
                _ps_encoded_command(_WIN_LAUNCH_CHROME_PS),
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"Failed to launch Chrome for {abs_profile}: {res.stderr.strip() or res.stdout.strip()}"
            )
        parts = res.stdout.strip().splitlines()[-1].split("|")
        if len(parts) == 2:
            pid = int(parts[0])
            watchdog_pid = int(parts[1])
    else:
        proc = subprocess.Popen(
            [chrome_exe, *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
        pid = proc.pid

    deadline = time.monotonic() + wait_timeout_s
    version: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        version = query_cdp_version(DEFAULT_CDP_HOST, port, timeout_s=1.0)
        if version is not None:
            break
        time.sleep(0.25)

    if version is None:
        raise RuntimeError(f"Chrome CDP did not become ready on {DEFAULT_CDP_HOST}:{port} within {wait_timeout_s}s.")

    cdp_url = f"http://{DEFAULT_CDP_HOST}:{port}"
    state_payload = {
        "profile_dir": str(abs_profile),
        "host": DEFAULT_CDP_HOST,
        "port": port,
        "cdp_url": cdp_url,
        "pid": pid,
        "chrome_exe": chrome_exe,
        "browser": version.get("Browser"),
        "webSocketDebuggerUrl": version.get("webSocketDebuggerUrl"),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "minimized": not visible,
    }
    atomic_write_json(Path(cdp_state_path(str(abs_profile))), state_payload)
    return ManagedChromeProcess(
        cdp_url=cdp_url,
        port=port,
        profile_dir=abs_profile,
        pid=pid,
        watchdog_pid=watchdog_pid,
        visible=visible,
    )


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically write JSON via temp file + fsync + os.replace."""
    target = Path(path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(target.parent),
            prefix=f".{target.stem}_",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_path = fh.name
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def build_facebook_main_description(yt_description: str) -> str:
    """Append Facebook Page + YouTube playlist cross-link to the documentary description."""
    base = (yt_description or "").strip()
    footer = (
        f"Follow {DEFAULT_PAGE_NAME} on Facebook & watch full playlists on YouTube: "
        f"{DEFAULT_YOUTUBE_CHANNEL_URL}"
    )
    if DEFAULT_YOUTUBE_CHANNEL_URL in base:
        return base
    return f"{base}\n\n{footer}".strip()


def _extract_short_caption_from_package(package_md: Path, asset: str) -> str:
    """Extract the Description or Caption line for short01/short02 from youtube-package.md."""
    text = package_md.read_text(encoding="utf-8-sig")
    m_sec6 = re.search(r"##\s*6\.\s*YouTube Shorts.*?(?=\n##\s*7\.|\Z)", text, flags=re.S | re.I)
    if not m_sec6:
        return ""
    sec6 = m_sec6.group(0)
    short_num = "1" if asset == "short01" else "2"
    m_block = re.search(
        rf"(?ms)^\s*{short_num}\.\s+\*\*Short\s+0*{short_num}\b(.+?)(?=^\s*\d+\.\s+\*\*Short|\Z)",
        sec6,
    )
    if not m_block:
        return ""
    block = m_block.group(1)
    desc_m = re.search(r"\*\*Description:\*\*\s*`([^`]+)`", block)
    cap_m = re.search(r"\*\*Caption:\*\*\s*`([^`]+)`", block)
    if desc_m:
        return desc_m.group(1).strip()
    if cap_m:
        return cap_m.group(1).strip()
    return ""


def build_facebook_reel_text(title: str, raw_body: str, *, max_chars: int = 495) -> str:
    """Build concise, hashtag-deduplicated Facebook Reel copy from a Short title and body."""
    clean_title = re.sub(r"\s*#shorts\b", "", title or "", flags=re.I).strip()
    adapted = (raw_body or "").strip()
    adapted = re.sub(
        r"(Watch the full [^.]*|Full [^.]*)\s+in Related Video\.?",
        f"Watch the full documentary on {DEFAULT_PAGE_NAME}!",
        adapted,
        flags=re.I,
    )
    adapted = re.sub(r"\bRelated Video\b", DEFAULT_PAGE_NAME, adapted, flags=re.I)

    existing_tags = re.findall(r"#[A-Za-z0-9_]+", adapted)
    body_without_tags = re.sub(r"(?:^|\s)#[A-Za-z0-9_]+", "", adapted).strip()
    body_without_tags = re.sub(r"\s{2,}", " ", body_without_tags).strip()

    dedup_tags: list[str] = []
    seen_lower: set[str] = set()
    for raw_tag in [*existing_tags, "#FoldedSystems", "#Reels", "#Engineering"]:
        if raw_tag.casefold() == "#shorts":
            continue
        key = raw_tag.casefold()
        if key not in seen_lower:
            seen_lower.add(key)
            dedup_tags.append(raw_tag)

    tag_line = " ".join(dedup_tags)
    pieces = [p for p in (clean_title, body_without_tags) if p]
    if len(pieces) == 2:
        combined = f"{pieces[0]}\n\n{pieces[1]} {tag_line}".strip()
    elif len(pieces) == 1:
        combined = f"{pieces[0]} {tag_line}".strip()
    else:
        combined = tag_line

    if len(combined) <= max_chars:
        return combined

    budget = max(40, max_chars - len(clean_title) - len(tag_line) - 6)
    trimmed_body = body_without_tags[:budget].rstrip(" ,.;:-") + "..."
    return f"{clean_title}\n\n{trimmed_body} {tag_line}".strip()[:max_chars]


def build_facebook_job(
    episode_id: str,
    asset: str,
    *,
    exports_dir: Path = DEFAULT_EXPORTS_DIR,
    schedule_path: Path = DEFAULT_SCHEDULE_PATH,
    schedule_at: str | None = None,
) -> FacebookUploadJob:
    """Parse an episode's youtube-package.md and schedule.json slot into a FacebookUploadJob."""
    ep_id = episode_id.strip()
    if ep_id in FORBIDDEN_EPISODE_IDS:
        raise ForbiddenEpisodeError(
            f"Episode {ep_id!r} is local-only and strictly forbidden from social upload."
        )
    if asset not in ("main", "short01", "short02"):
        raise ValueError(f"Unsupported asset {asset!r}; expected main, short01, or short02.")

    pkg_path = (Path(exports_dir) / ep_id / "youtube-package.md").resolve()
    if not pkg_path.is_file():
        raise FileNotFoundError(f"Package markdown not found: {pkg_path}")

    yt_job = parse_youtube_package(pkg_path, asset=asset)

    sched_time = schedule_at
    if sched_time is None and Path(schedule_path).is_file():
        sched_data = json.loads(Path(schedule_path).read_text(encoding="utf-8-sig"))
        ep_entry = next((e for e in sched_data.get("episodes", []) if e.get("id") == ep_id), None)
        if ep_entry:
            slot = ep_entry.get(f"publish_{asset}") or {}
            sched_time = slot.get("vn_local") or slot.get("utc")

    if asset == "main":
        desc = build_facebook_main_description(yt_job.description)
        title = yt_job.title
        media_kind = "video_16x9"
        thumb = yt_job.thumbnail_path
        subs = yt_job.subtitles_path
    else:
        raw_cap = _extract_short_caption_from_package(pkg_path, asset) or yt_job.description
        title = re.sub(r"\s*#shorts\b", "", yt_job.title, flags=re.I).strip()
        desc = build_facebook_reel_text(yt_job.title, raw_cap)
        media_kind = "reel_9x16"
        thumb = None
        subs = None

    job = FacebookUploadJob(
        episode_id=ep_id,
        asset=asset,
        media_kind=media_kind,
        video_path=yt_job.video_path,
        title=title,
        description=desc,
        tags=list(yt_job.tags[:8]),
        thumbnail_path=thumb,
        subtitles_path=subs,
        schedule_at=sched_time,
        package_path=pkg_path,
    )
    validate_facebook_job(job)
    return job


def validate_facebook_job(job: FacebookUploadJob) -> None:
    """Validate required local files, title/description constraints, and guard rules."""
    if job.episode_id in FORBIDDEN_EPISODE_IDS:
        raise ForbiddenEpisodeError(f"Forbidden local-only episode: {job.episode_id!r}")
    if not job.video_path.is_file() or job.video_path.stat().st_size <= 0:
        raise FileNotFoundError(f"Video file missing or empty: {job.video_path}")
    if job.media_kind == "video_16x9":
        if job.thumbnail_path and (not job.thumbnail_path.is_file() or job.thumbnail_path.stat().st_size <= 0):
            raise FileNotFoundError(f"Thumbnail file missing or empty: {job.thumbnail_path}")
        if job.subtitles_path and (not job.subtitles_path.is_file() or job.subtitles_path.stat().st_size <= 0):
            raise FileNotFoundError(f"Subtitles file missing or empty: {job.subtitles_path}")
    if not job.title.strip():
        raise ValueError(f"Empty title for {job.episode_id}/{job.asset}")
    if job.schedule_at:
        parse_aware_iso(job.schedule_at)
    if job.target_page_name.casefold() in {p.casefold() for p in job.forbidden_page_names}:
        raise PageGuardError(f"Target page {job.target_page_name!r} is in forbidden list.")


def parse_aware_iso(raw: str) -> datetime:
    """Parse ISO-8601 timestamp requiring an explicit timezone offset."""
    cleaned = raw.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        raise ValueError(f"Schedule timestamp must include timezone offset: {raw!r}")
    return dt


def compute_earliest_schedulable_on(
    target_dt: datetime,
    *,
    max_days: int = META_MAX_SCHEDULE_DAYS,
) -> str:
    """Return earliest local VN date when target_dt enters Meta's max_days schedule window."""
    target_vn = target_dt.astimezone(TZ_VN)
    return (target_vn.date() - timedelta(days=max_days)).isoformat()


def evaluate_schedule_horizon(
    schedule_at: str | None,
    *,
    now_vn: datetime | None = None,
    max_days: int = META_MAX_SCHEDULE_DAYS,
) -> dict[str, Any] | None:
    """Return a `deferred_horizon` patch dict if `schedule_at` exceeds Meta's forward window, else None."""
    if not schedule_at:
        return None
    target_dt = parse_aware_iso(schedule_at)
    if now_vn is None:
        ref_now = datetime.now(TZ_VN)
    elif now_vn.tzinfo is None:
        ref_now = now_vn.replace(tzinfo=TZ_VN)
    else:
        ref_now = now_vn.astimezone(TZ_VN)
    max_allowed_date = ref_now.date() + timedelta(days=max_days)
    if target_dt.astimezone(TZ_VN).date() > max_allowed_date:
        earliest = compute_earliest_schedulable_on(target_dt, max_days=max_days)
        return {
            "status": "deferred_horizon",
            "scheduled_at": None,
            "earliest_schedulable_on": earliest,
            "notes": f"Exceeds Meta {max_days}-day schedule horizon from {ref_now.date().isoformat()}.",
        }
    return None


def infer_date_format(prefill_value: str, reference_now: datetime | None = None) -> tuple[str, str]:
    """Infer Meta date order ('DMY'|'MDY'|'YMD') and separator from a prefilled input string."""
    val = (prefill_value or "").strip()
    m_ymd = re.match(r"^(\d{4})([/-])(\d{1,2})\2(\d{1,2})$", val)
    if m_ymd:
        return "YMD", m_ymd.group(2)

    m = re.match(r"^(\d{1,2})([/-])(\d{1,2})\2(\d{4})$", val)
    if not m:
        return "DMY", "/"
    a, sep, b, year = int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4))
    if a > 12 >= b:
        return "DMY", sep
    if b > 12 >= a:
        return "MDY", sep
    if a == b:
        return "DMY", sep

    ref = (reference_now or datetime.now(TZ_VN)).date()
    candidates: list[tuple[int, str]] = []
    for order, (day, month) in (("DMY", (a, b)), ("MDY", (b, a))):
        try:
            cand = datetime(year, month, day).date()
        except ValueError:
            continue
        candidates.append((abs((cand - ref).days), order))
    if candidates:
        candidates.sort(key=lambda item: item[0])
        return candidates[0][1], sep
    return "DMY", sep


def format_date_for_input(dt: datetime, prefill_value: str, reference_now: datetime | None = None) -> str:
    """Format a localized datetime to match Meta Business Suite's prefilled date input."""
    order, sep = infer_date_format(prefill_value, reference_now=reference_now)
    m = re.match(r"^(\d{1,4})[/-](\d{1,2})[/-](\d{1,4})$", (prefill_value or "").strip())
    zero_pad = False
    if m:
        first, second = m.group(1), m.group(2)
        if order != "YMD" and (len(first) == 2 or len(second) == 2):
            zero_pad = True
        elif order == "YMD":
            zero_pad = True

    d_str = f"{dt.day:02d}" if zero_pad else str(dt.day)
    m_str = f"{dt.month:02d}" if zero_pad else str(dt.month)
    if order == "YMD":
        return f"{dt.year}{sep}{m_str}{sep}{d_str}"
    if order == "MDY":
        return f"{m_str}{sep}{d_str}{sep}{dt.year}"
    return f"{d_str}{sep}{m_str}{sep}{dt.year}"


def format_time_for_input(dt: datetime, prefill_value: str) -> str:
    """Format time as 12h or 24h matching the prefilled value."""
    val = (prefill_value or "").strip()
    if re.search(r"\b(?:AM|PM)\b", val, re.IGNORECASE):
        hour12 = dt.hour % 12 or 12
        ampm = "AM" if dt.hour < 12 else "PM"
        return f"{hour12:02d}:{dt.minute:02d} {ampm}"
    return f"{dt.hour:02d}:{dt.minute:02d}"


def matches_facebook_schedule_date(value: str, dt: datetime) -> bool:
    """Verify whether a Meta date input value matches ``dt`` across EN/VI/ISO/slash formats."""
    norm = unicodedata.normalize("NFC", (value or "").strip()).lower()
    if not norm or str(dt.year) not in norm:
        return False

    vi_m = re.search(r"(\d{1,2})\s+tháng\s+(\d{1,2})", norm)
    if vi_m:
        return int(vi_m.group(1)) == dt.day and int(vi_m.group(2)) == dt.month

    month_long = _EN_MONTHS_LONG[dt.month - 1]
    month_short = _EN_MONTHS_SHORT[dt.month - 1]
    en_dm = re.search(rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:{month_long}|{month_short})\b", norm)
    if en_dm:
        return int(en_dm.group(1)) == dt.day
    en_md = re.search(rf"(?:{month_long}|{month_short})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", norm)
    if en_md:
        return int(en_md.group(1)) == dt.day

    iso_m = re.search(r"\d{4}-(\d{1,2})-(\d{1,2})", norm)
    if iso_m:
        return int(iso_m.group(1)) == dt.month and int(iso_m.group(2)) == dt.day

    slash_m = re.search(r"(\d{1,2})[/-](\d{1,2})[/-]\d{4}", norm)
    if slash_m:
        p1, p2 = int(slash_m.group(1)), int(slash_m.group(2))
        return (p1 == dt.day and p2 == dt.month) or (p1 == dt.month and p2 == dt.day)
    return False


def prepare_facebook_subtitles_copy(subtitles_path: Path, ep_id: str, work_dir: Path) -> Path:
    """Copy `<ep_id>.srt` as `<ep_id>.en_US.srt` for Facebook's locale filename convention."""
    work_dir.mkdir(parents=True, exist_ok=True)
    target = work_dir / f"{ep_id}.en_US.srt"
    shutil.copy2(subtitles_path, target)
    return target


_ASSET_ORDER: tuple[str, ...] = ("main", "short01", "short02")


def _default_facebook_schedule_skeleton() -> dict[str, Any]:
    return {
        "page": {
            "name": DEFAULT_PAGE_NAME,
            "username": DEFAULT_PAGE_USERNAME,
            "url": DEFAULT_PAGE_URL,
            "profile_id": DEFAULT_PAGE_PROFILE_ID,
            "asset_id": DEFAULT_ASSET_ID,
            "youtube_channel_id": DEFAULT_TARGET_CHANNEL_ID,
            "youtube_channel_url": DEFAULT_YOUTUBE_CHANNEL_URL,
            "business_suite_url": META_PLANNER_URL_TMPL.format(asset_id=DEFAULT_ASSET_ID),
            "timezone_ui": "Asia/Ho_Chi_Minh (+07:00)",
        },
        "excluded_episodes": sorted(FORBIDDEN_EPISODE_IDS),
        "episodes": [],
    }


def _build_pending_asset_entry(
    ep_id: str,
    asset: str,
    yt_ep: dict[str, Any],
    *,
    exports_dir: Path,
    yt_schedule_path: Path,
) -> dict[str, Any]:
    job = build_facebook_job(
        ep_id,
        asset,
        exports_dir=exports_dir,
        schedule_path=yt_schedule_path,
    )
    slot = yt_ep.get(f"publish_{asset}") or {}
    return {
        "type": job.media_kind,
        "title": job.title,
        "filename": job.video_path.name,
        "target_publish": slot,
        "status": "pending",
        "scheduled_at": None,
        "notes": None,
    }


def ensure_facebook_schedule_file(
    fb_schedule_path: Path = DEFAULT_FB_SCHEDULE_PATH,
    yt_schedule_path: Path = DEFAULT_SCHEDULE_PATH,
    exports_dir: Path = DEFAULT_EXPORTS_DIR,
) -> dict[str, Any]:
    """Load or initialize `studio/facebook_schedule.json` and incrementally sync new exports.

    Preserves `page`, `excluded_episodes`, and all existing episode/asset statuses and
    metadata without requiring deleted local media files for already-registered assets.
    Writes atomically only when creating the file or when new episodes/assets are added.
    """
    fb_path = Path(fb_schedule_path)
    yt_path = Path(yt_schedule_path)
    exp_dir = Path(exports_dir)

    existed = fb_path.is_file()
    if existed:
        data: dict[str, Any] = json.loads(fb_path.read_text(encoding="utf-8-sig"))
    else:
        data = _default_facebook_schedule_skeleton()

    if not yt_path.is_file():
        if existed:
            return data
        raise FileNotFoundError(f"YouTube schedule file not found: {yt_path}")

    yt_sched = json.loads(yt_path.read_text(encoding="utf-8-sig"))
    yt_episodes: list[dict[str, Any]] = list(yt_sched.get("episodes", []))

    excluded_ids: set[str] = set(FORBIDDEN_EPISODE_IDS) | {
        str(x).strip() for x in data.get("excluded_episodes", []) if x
    }
    episodes: list[dict[str, Any]] = list(data.get("episodes", []))
    existing_by_id: dict[str, dict[str, Any]] = {
        str(ep.get("id")): ep for ep in episodes if ep.get("id")
    }
    schedule_order: dict[str, int] = {
        str(ep.get("id")): idx for idx, ep in enumerate(yt_episodes) if ep.get("id")
    }

    changed = not existed
    for yt_ep in yt_episodes:
        ep_id = str(yt_ep.get("id") or "").strip()
        if not ep_id or ep_id in excluded_ids:
            continue

        existing_ep = existing_by_id.get(ep_id)
        if existing_ep is not None:
            existing_assets = existing_ep.get("assets")
            if not isinstance(existing_assets, dict):
                existing_assets = {}
                existing_ep["assets"] = existing_assets
            missing_assets = [
                asset for asset in _ASSET_ORDER if not existing_assets.get(asset)
            ]
            if not missing_assets:
                continue
            pkg = exp_dir / ep_id / "youtube-package.md"
            if not pkg.is_file():
                continue
            for asset in missing_assets:
                existing_assets[asset] = _build_pending_asset_entry(
                    ep_id,
                    asset,
                    yt_ep,
                    exports_dir=exp_dir,
                    yt_schedule_path=yt_path,
                )
            ordered_assets: dict[str, Any] = {
                a: existing_assets[a] for a in _ASSET_ORDER if a in existing_assets
            }
            for extra_k, extra_v in existing_assets.items():
                if extra_k not in ordered_assets:
                    ordered_assets[extra_k] = extra_v
            existing_ep["assets"] = ordered_assets
            changed = True
            continue

        pkg = exp_dir / ep_id / "youtube-package.md"
        if not pkg.is_file():
            continue
        assets_entry: dict[str, Any] = {}
        for asset in _ASSET_ORDER:
            assets_entry[asset] = _build_pending_asset_entry(
                ep_id,
                asset,
                yt_ep,
                exports_dir=exp_dir,
                yt_schedule_path=yt_path,
            )
        new_ep = {
            "id": ep_id,
            "series_id": yt_ep.get("series_id"),
            "playlist_name": yt_ep.get("playlist_name"),
            "episode_index": yt_ep.get("episode_index"),
            "assets": assets_entry,
        }
        episodes.append(new_ep)
        existing_by_id[ep_id] = new_ep
        changed = True

    if changed:
        fallback_rank = len(schedule_order)
        indexed = list(enumerate(episodes))
        indexed.sort(
            key=lambda pair: (
                schedule_order.get(str(pair[1].get("id") or ""), fallback_rank),
                pair[0],
            )
        )
        data["episodes"] = [ep for _, ep in indexed]
        atomic_write_json(fb_path, data)
    return data


def record_facebook_asset_result(
    fb_schedule_path: Path,
    episode_id: str,
    asset: str,
    patch: dict[str, Any],
    *,
    yt_schedule_path: Path | None = None,
    exports_dir: Path | None = None,
) -> None:
    """Update a single asset record inside `studio/facebook_schedule.json` atomically."""
    fb_path = Path(fb_schedule_path)
    if fb_path.is_file():
        data = json.loads(fb_path.read_text(encoding="utf-8-sig"))
    else:
        data = ensure_facebook_schedule_file(
            fb_path,
            yt_schedule_path or DEFAULT_SCHEDULE_PATH,
            exports_dir or DEFAULT_EXPORTS_DIR,
        )
    ep = next((e for e in data.get("episodes", []) if e.get("id") == episode_id), None)
    if ep is None or asset not in ep.get("assets", {}):
        should_sync = (
            yt_schedule_path is not None
            or exports_dir is not None
            or fb_path.expanduser().resolve() == DEFAULT_FB_SCHEDULE_PATH.resolve()
        )
        if should_sync:
            data = ensure_facebook_schedule_file(
                fb_path,
                yt_schedule_path or DEFAULT_SCHEDULE_PATH,
                exports_dir or DEFAULT_EXPORTS_DIR,
            )
            ep = next((e for e in data.get("episodes", []) if e.get("id") == episode_id), None)
    if ep is None:
        raise KeyError(f"Episode {episode_id!r} not found in {fb_schedule_path}")
    if asset not in ep.get("assets", {}):
        raise KeyError(f"Asset {asset!r} not found for episode {episode_id!r}")
    ep["assets"][asset].update(patch)
    atomic_write_json(fb_path, data)


# ---------------------------------------------------------------------------
# Async Playwright + CDP Helpers (No 50 MiB Limit)
# ---------------------------------------------------------------------------

async def _safe_url(page: Any) -> str:
    try:
        return str(page.url or "")
    except Exception:
        return ""


async def _safe_body_text(page: Any) -> str:
    try:
        raw = await page.evaluate("() => document.body ? (document.body.innerText || '') : ''")
        if isinstance(raw, str):
            return _norm_text(raw)
    except Exception:
        pass
    try:
        raw = await page.locator("body").inner_text(timeout=5_000)
        return _norm_text(raw)
    except Exception:
        return ""


async def _save_debug_shot(page: Any, label: str, debug_dir: Path = DEBUG_DIR) -> str | None:
    try:
        debug_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", label).strip("_") or "shot"
        out = (debug_dir / f"{stamp}-{safe}.png").resolve()
        await page.screenshot(path=str(out), full_page=False)
        return str(out)
    except Exception:
        return None


async def _detect_facebook_blocker(page: Any) -> tuple[str | None, str]:
    url = await _safe_url(page)
    body = await _safe_body_text(page)
    if _FB_CHALLENGE_URL_RE.search(url) or _FB_CHALLENGE_TEXT_RE.search(body):
        return "challenge", f"Facebook security check / 2FA challenge detected at {url}."
    if _FB_LOGIN_URL_RE.search(url):
        return "needs_login", f"Redirected to Facebook login page ({url})."
    if _FB_LOGIN_TEXT_RE.search(body) and "Folded Systems" not in body:
        return "needs_login", f"Facebook login prompt detected at {url}."
    return None, ""


async def _assert_no_blocker(page: Any, *, debug_dir: Path = DEBUG_DIR) -> None:
    kind, detail = await _detect_facebook_blocker(page)
    if kind == "challenge":
        shot = await _save_debug_shot(page, "challenge", debug_dir)
        raise ChallengeBlockedError(f"{detail}{f' (screenshot={shot})' if shot else ''}")
    if kind == "needs_login":
        shot = await _save_debug_shot(page, "needs-login", debug_dir)
        raise LoginRequiredError(
            f"{detail} Run `python tools/upload_facebook.py login` first.{f' (screenshot={shot})' if shot else ''}"
        )


async def _verify_active_page_guard(
    page: Any,
    *,
    target_page_name: str = DEFAULT_PAGE_NAME,
    target_asset_id: str = DEFAULT_ASSET_ID,
    forbidden_page_names: Sequence[str] = DEFAULT_FORBIDDEN_PAGES,
    debug_dir: Path = DEBUG_DIR,
    timeout_s: float = 15.0,
) -> dict[str, Any]:
    """Verify Meta Business Suite is active on the expected asset_id and Page name."""
    await _assert_no_blocker(page, debug_dir=debug_dir)
    url = await _safe_url(page)
    if target_asset_id and target_asset_id not in url:
        asset_deadline = time.monotonic() + 3.0
        while time.monotonic() < asset_deadline:
            await page.wait_for_timeout(500)
            await _assert_no_blocker(page, debug_dir=debug_dir)
            url = await _safe_url(page)
            if target_asset_id in url:
                break
    if target_asset_id and target_asset_id not in url:
        shot = await _save_debug_shot(page, "page-guard-asset-mismatch", debug_dir)
        raise PageGuardError(
            f"Page Guard BLOCKED: URL {url!r} does not contain expected asset_id={target_asset_id!r}."
            f"{f' (screenshot={shot})' if shot else ''}"
        )

    body = ""
    combined = ""
    found_page_name = False
    deadline = time.monotonic() + timeout_s
    while True:
        await _assert_no_blocker(page, debug_dir=debug_dir)
        url = await _safe_url(page)
        body = await _safe_body_text(page)
        try:
            selector_text = await page.evaluate(
                """() => {
                    const nodes = Array.from(document.querySelectorAll(
                        "[aria-label*='Folded' i], [role='combobox'], [role='banner'], [role='button'], button, [aria-haspopup], header, nav, [data-testid*='asset']"
                    ));
                    return nodes.map(n => (n.innerText || n.textContent || n.getAttribute('aria-label') || '').trim()).filter(Boolean).join(' | ');
                }"""
            )
        except Exception:
            selector_text = ""
        combined = f"{selector_text} | {body}"
        if target_page_name.casefold() in combined.casefold():
            found_page_name = True
            break
        if time.monotonic() >= deadline:
            break
        await page.wait_for_timeout(750)

    if not found_page_name:
        shot = await _save_debug_shot(page, "page-guard-name-missing", debug_dir)
        raise PageGuardError(
            f"Page Guard BLOCKED: active Meta Business Suite view does not confirm {target_page_name!r} "
            f"(url={url}, body_len={len(body)})."
            f"{f' (screenshot={shot})' if shot else ''}"
        )

    post_to_match = re.search(r"Post to\s+([^\n]{1,60})", body, re.IGNORECASE)
    if post_to_match:
        post_to_val = post_to_match.group(1).strip()
        for bad in forbidden_page_names:
            if bad.casefold() in post_to_val.casefold():
                shot = await _save_debug_shot(page, "page-guard-forbidden-post-to", debug_dir)
                raise PageGuardError(
                    f"Page Guard BLOCKED: 'Post to' shows forbidden page {bad!r} ({post_to_val!r})."
                    f"{f' (screenshot={shot})' if shot else ''}"
                )

    return {"asset_id": target_asset_id, "page_name": target_page_name, "url": url}


async def _set_input_files_cdp_async(
    page: Any,
    selectors: Sequence[str],
    file_path: Path,
) -> bool:
    """Attach a local file directly via CDP ``DOM.setFileInputFiles`` (bypasses 50 MiB cap)."""
    ctx = getattr(page, "context", None)
    if ctx is None or not hasattr(ctx, "new_cdp_session"):
        return False

    resolved = str(file_path.expanduser().resolve())
    js_expr = f"""(() => {{
        const selectors = {json.dumps(list(selectors))};
        const deepFind = (root, pred) => {{
            if (!root) return null;
            if (root.nodeType === 1 && pred(root)) return root;
            if (root.shadowRoot) {{
                const hit = deepFind(root.shadowRoot, pred);
                if (hit) return hit;
            }}
            for (const child of Array.from(root.children || [])) {{
                const hit = deepFind(child, pred);
                if (hit) return hit;
            }}
            return null;
        }};
        for (const sel of selectors) {{
            try {{
                const els = Array.from(document.querySelectorAll(sel));
                if (els.length) return els[els.length - 1];
            }} catch (_) {{}}
        }}
        return deepFind(document.body, (el) => el.tagName === "INPUT" && (el.type || "").toLowerCase() === "file");
    }})()"""

    cdp = await ctx.new_cdp_session(page)
    try:
        await cdp.send("DOM.enable")
        eval_res = await cdp.send("Runtime.evaluate", {"expression": js_expr, "returnByValue": False})
        obj_id = ((eval_res or {}).get("result") or {}).get("objectId")
        if not obj_id:
            return False
        desc = await cdp.send("DOM.describeNode", {"objectId": obj_id})
        bnid = ((desc or {}).get("node") or {}).get("backendNodeId")
        if not bnid:
            return False
        await cdp.send("DOM.setFileInputFiles", {"files": [resolved], "backendNodeId": bnid})
        return True
    finally:
        try:
            await cdp.detach()
        except Exception:
            pass


async def _trigger_file_chooser_cdp_async(
    page: Any,
    click_action: Callable[[], Awaitable[None]],
    file_path: Path,
    *,
    timeout_s: float = 10.0,
) -> bool:
    """Intercept ``Page.fileChooserOpened`` via CDP and attach ``file_path`` via ``DOM.setFileInputFiles``."""
    ctx = getattr(page, "context", None)
    if ctx is None or not hasattr(ctx, "new_cdp_session"):
        return False

    resolved = str(file_path.expanduser().resolve())
    cdp = await ctx.new_cdp_session(page)
    event_q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1)

    def _on_chooser(params: dict[str, Any]) -> None:
        if not event_q.full():
            event_q.put_nowait(params)

    try:
        await cdp.send("DOM.enable")
        await cdp.send("Page.enable")
        await cdp.send("Page.setInterceptFileChooserDialog", {"enabled": True})
        cdp.on("Page.fileChooserOpened", _on_chooser)

        await click_action()
        try:
            params = await asyncio.wait_for(event_q.get(), timeout=timeout_s)
        except asyncio.TimeoutError:
            return False

        bnid = params.get("backendNodeId")
        if not bnid:
            return False
        await cdp.send("DOM.setFileInputFiles", {"files": [resolved], "backendNodeId": bnid})
        return True
    finally:
        try:
            await cdp.send("Page.setInterceptFileChooserDialog", {"enabled": False})
        except Exception:
            pass
        try:
            await cdp.detach()
        except Exception:
            pass


async def _is_visible(loc: Any, *, timeout_ms: int = 1_500) -> bool:
    try:
        return bool(await loc.is_visible(timeout=timeout_ms))
    except Exception:
        return False


async def _click_first_visible(locators: Sequence[Any], *, timeout_ms: int = 5_000) -> bool:
    for loc in locators:
        try:
            if await loc.count() > 0 and await loc.first.is_visible(timeout=timeout_ms):
                await loc.first.click(timeout=timeout_ms)
                return True
        except Exception:
            continue
    return False


async def _retry_ui_step(
    page: Any,
    name: str,
    coro_fn: Callable[[], Awaitable[T]],
    *,
    attempts: int = 3,
    delay_s: float = 1.5,
    debug_dir: Path = DEBUG_DIR,
) -> T:
    last_exc: Exception | None = None
    for idx in range(1, attempts + 1):
        try:
            return await coro_fn()
        except NonRetryableFacebookError:
            raise
        except Exception as exc:
            last_exc = exc
            await _save_debug_shot(page, f"retry-{name}-a{idx}", debug_dir)
            if idx < attempts:
                _log(f"Step {name!r} attempt {idx}/{attempts} failed: {exc}; retrying...")
                await page.wait_for_timeout(int(delay_s * 1000))
    raise RuntimeError(f"Step {name!r} failed after {attempts} attempts: {last_exc}") from last_exc


async def _try_attach_video_once(
    page: Any,
    video_path: Path,
    *,
    is_reel: bool,
) -> bool:
    selectors = (
        "input[type='file'][accept*='video']",
        "input[type='file'][accept*='.mp4']",
        "input[type='file']",
    )
    if await _set_input_files_cdp_async(page, selectors, video_path):
        return True

    if is_reel:
        add_btn_candidates = [
            page.get_by_role("button", name=re.compile(r"add video|upload video|select video|choose video|thêm video|tải video|chọn video", re.IGNORECASE)).first,
            page.locator("button, [role='button']").filter(
                has_text=re.compile(r"^\s*(add video|thêm video)\s*$", re.IGNORECASE)
            ).first,
        ]

        async def _click_reel_add() -> None:
            if not await _click_first_visible(add_btn_candidates, timeout_ms=8_000):
                raise RuntimeError("Could not find 'Add video' button in Reels composer.")

        try:
            if await _trigger_file_chooser_cdp_async(page, _click_reel_add, video_path, timeout_s=8.0):
                return True
        except Exception:
            pass
        return await _set_input_files_cdp_async(page, selectors, video_path)

    # Feed Post composer: clicking 'Add photo/video' may open a file chooser directly
    # or open a submenu ('Upload from computer/desktop').
    add_video_candidates = [
        page.get_by_role("button", name=re.compile(r"add video|add photo/video|thêm video|thêm ảnh/video", re.IGNORECASE)).first,
        page.locator("[role='button'], button").filter(
            has_text=re.compile(r"add video|add photo/video|thêm video|thêm ảnh/video", re.IGNORECASE)
        ).first,
    ]
    add_btn_clicked = False

    async def _click_add_photo_video() -> None:
        nonlocal add_btn_clicked
        if not await _click_first_visible(add_video_candidates, timeout_ms=8_000):
            raise RuntimeError("Could not find 'Add photo/video' or 'Add video' button.")
        add_btn_clicked = True

    try:
        if await _trigger_file_chooser_cdp_async(page, _click_add_photo_video, video_path, timeout_s=4.0):
            return True
    except Exception:
        if not add_btn_clicked:
            return False

    if not add_btn_clicked:
        return False

    await page.wait_for_timeout(700)
    upload_desktop_candidates = [
        page.get_by_role("menuitem", name=re.compile(r"upload from (?:computer|desktop)|tải lên từ máy tính|tải lên từ thiết bị", re.IGNORECASE)).first,
        page.get_by_text(re.compile(r"upload from (?:computer|desktop)|tải lên từ máy tính|tải lên từ thiết bị", re.IGNORECASE)).first,
    ]

    async def _click_upload_desktop() -> None:
        if not await _click_first_visible(upload_desktop_candidates, timeout_ms=6_000):
            raise RuntimeError("Could not find 'Upload from desktop/computer' menu item.")

    try:
        if await _trigger_file_chooser_cdp_async(page, _click_upload_desktop, video_path, timeout_s=8.0):
            return True
    except Exception:
        pass
    return await _set_input_files_cdp_async(page, selectors, video_path)


async def _attach_video_via_composer(
    page: Any,
    video_path: Path,
    *,
    is_reel: bool,
    debug_dir: Path = DEBUG_DIR,
) -> None:
    """Attach a video of any size following FacebookFormFields hydrate + reload fallback."""
    if await _try_attach_video_once(page, video_path, is_reel=is_reel):
        return

    await _assert_no_blocker(page, debug_dir=debug_dir)
    # Wait briefly for Meta Business Suite composer JS handlers to hydrate, then retry once.
    await page.wait_for_timeout(2_000)
    if await _try_attach_video_once(page, video_path, is_reel=is_reel):
        return

    # Reload once if composer rendered unhydrated controls.
    cur_url = await _safe_url(page)
    if re.search(r"business\.facebook\.com/latest/(?:reels_composer|composer)", cur_url, re.IGNORECASE):
        await page.reload(wait_until="domcontentloaded", timeout=30_000)
        await page.wait_for_timeout(3_000)
        await _assert_no_blocker(page, debug_dir=debug_dir)
        if await _try_attach_video_once(page, video_path, is_reel=is_reel):
            return

    shot = await _save_debug_shot(page, "attach-video-failed", debug_dir)
    raise RuntimeError(
        f"Could not attach video file {video_path.name} ({video_path.stat().st_size} bytes) via CDP."
        f"{f' (screenshot={shot})' if shot else ''}"
    )


async def _fill_text_field(locator: Any, value: str) -> bool:
    try:
        if await locator.count() == 0 or not await locator.first.is_visible(timeout=2_500):
            return False
        target = locator.first
        await target.click(timeout=4_000)
        await target.press("Control+a")
        await target.press("Backspace")
        await target.fill(value)
        return True
    except Exception:
        try:
            target = locator.first
            await target.click(timeout=4_000)
            await target.press("Control+a")
            await target.press("Backspace")
            await target.type(value, delay=2)
            return True
        except Exception:
            return False


async def _fill_and_verify_description(page: Any, value: str) -> bool:
    """Fill Meta description textbox, blur to commit React state, and verify retained text."""
    body_label_re = re.compile(
        r"description|describe|caption|mô tả|chú thích|văn bản|text|cho người xem biết",
        re.IGNORECASE,
    )
    candidates = [
        page.get_by_role("textbox", name=body_label_re).first,
        page.get_by_label(body_label_re).first,
        page.locator("[contenteditable='true'][role='textbox']").first,
        page.locator("textarea").first,
        page.locator("[contenteditable='true']").first,
    ]
    expected_prefix = _normalize_editable_text(value)[:30]
    for loc in candidates:
        try:
            if await loc.count() == 0 or not await loc.is_visible(timeout=2_500):
                continue
            await loc.click(timeout=4_000)
            await page.keyboard.press("Control+a")
            await page.keyboard.press("Backspace")
            await page.keyboard.insert_text(value)
            await page.wait_for_timeout(300)
            await loc.evaluate("el => el.blur && el.blur()")
            await page.wait_for_timeout(300)
            actual = await loc.evaluate(
                "el => (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) ? (el.value || '') : (el.innerText || el.textContent || '')"
            )
            if expected_prefix and expected_prefix in _normalize_editable_text(str(actual)):
                return True
        except Exception:
            continue
    return False


async def _open_schedule_panel_async(page: Any, *, is_reel: bool) -> None:
    """Open Scheduling controls without touching Boost/Customize toggles."""
    # Blur active editor so React state commits cleanly.
    await page.evaluate(
        """() => {
            const active = document.activeElement;
            if (active && (active.tagName === 'TEXTAREA' || active.tagName === 'INPUT' || active.isContentEditable)) {
                active.blur();
            }
        }"""
    )
    await page.wait_for_timeout(300)

    if is_reel:
        # Scored selection for Reel Share 'Schedule' / 'Lên lịch' radio/pill inside Scheduling options
        # (explicitly excluding sidebar nav & sticky bottom footer button).
        clicked_choice = await page.evaluate(
            """() => {
                const pattern = /^(lên lịch|schedule)$/i;
                const sectionPattern = /lựa chọn lịch đăng|scheduling options|schedule options|lên lịch đăng/i;
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
                };
                const disabled = (el) => el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true' || Boolean(el.closest("[disabled], [aria-disabled='true']"));
                const isSidebar = (el) => {
                    const r = el.getBoundingClientRect();
                    return (r.right <= 80 && r.width < 100) || Boolean(el.closest("nav, aside, [role='navigation']"));
                };
                const isFooter = (el) => {
                    const r = el.getBoundingClientRect();
                    return r.bottom >= window.innerHeight - 120 && r.left >= window.innerWidth * 0.5;
                };
                const scored = Array.from(document.querySelectorAll("[role='radio'], [role='button'], [role='tab'], button, div, span, label"))
                    .filter(visible)
                    .filter(el => !disabled(el) && !isSidebar(el) && !isFooter(el))
                    .filter(el => {
                        const txt = (el.textContent || '').trim();
                        const aria = (el.getAttribute('aria-label') || '').trim();
                        return pattern.test(txt) || pattern.test(aria);
                    })
                    .map(el => {
                        const parentText = el.closest("div, section, fieldset")?.textContent || '';
                        const inSched = sectionPattern.test(parentText);
                        const hasSiblings = /chia sẻ ngay|share now/i.test(parentText) || /lưu làm bản nháp|save as draft/i.test(parentText);
                        const role = el.getAttribute('role') || '';
                        const score = (inSched ? 1000 : 0) + (hasSiblings ? 2000 : 0) + (role === 'radio' ? 800 : 0);
                        return { el, score };
                    })
                    .sort((a, b) => b.score - a.score);
                if (scored.length) {
                    scored[0].el.scrollIntoView({ block: 'center', inline: 'center' });
                    scored[0].el.click();
                    return true;
                }
                return false;
            }"""
        )
        if not clicked_choice:
            sched_radio = page.get_by_role("radio", name=re.compile(r"schedule|lên lịch", re.IGNORECASE)).first
            if await _is_visible(sched_radio, timeout_ms=3_000):
                await sched_radio.click(timeout=4_000)
            else:
                raise RuntimeError("Could not locate 'Schedule' choice pill in Reel Share step.")
        await page.wait_for_timeout(700)
        return

    # Feed Post composer: ensure any accidental Boost Post switch is OFF and toggle 'Set date and time'.
    toggled = await page.evaluate(
        """() => {
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
            };
            const textOf = (el) => (el.innerText || el.textContent || el.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim();
            // Turn off accidental boost switch if active
            for (const sw of Array.from(document.querySelectorAll("[role='switch'], [role='checkbox'], input[type='checkbox']"))) {
                const parentTxt = textOf(sw.closest("label, div, section") || sw).toLowerCase();
                if (/tùy chỉnh|customize/i.test(parentTxt)) continue;
                if (/quảng bá|boost post|create ad post|tạo bài viết quảng cáo/i.test(parentTxt)) {
                    const checked = sw.getAttribute('aria-checked') === 'true' || sw.checked === true;
                    if (checked && typeof sw.click === 'function') sw.click();
                }
            }
            const targetPattern = /đặt ngày và giờ|set date and time/i;
            const labels = Array.from(document.querySelectorAll("div, span, label, strong"))
                .filter(visible)
                .filter(el => targetPattern.test(textOf(el)) && !/quảng cáo|ad post/i.test(textOf(el)))
                .sort((a, b) => textOf(a).length - textOf(b).length);
            for (const lbl of labels) {
                const row = lbl.closest("div, label, section");
                const sw = row?.querySelector("[role='switch'], [role='checkbox'], input[type='checkbox']");
                if (sw && visible(sw)) {
                    sw.scrollIntoView({ block: 'center', inline: 'center' });
                    const rect = sw.getBoundingClientRect();
                    if (rect.bottom >= window.innerHeight - 100) window.scrollBy(0, 180);
                    const checked = sw.getAttribute('aria-checked') === 'true' || sw.checked === true;
                    if (!checked) sw.click();
                    return true;
                }
            }
            return false;
        }"""
    )
    if not toggled:
        sw = page.get_by_role("switch", name=re.compile(r"set date and time|đặt ngày và giờ", re.IGNORECASE)).first
        if await _is_visible(sw, timeout_ms=3_000):
            await sw.scroll_into_view_if_needed(timeout=3_000)
            aria_checked = (await sw.get_attribute("aria-checked") or "").lower() == "true"
            try:
                input_checked = bool(await sw.is_checked())
            except Exception:
                input_checked = False
            if not (aria_checked or input_checked):
                await sw.click(timeout=4_000)
    await page.wait_for_timeout(700)


def _non_choice_input_selector(*parts: str) -> str:
    """Exclude checkbox, radio, and switch inputs from text date/time CSS selectors."""
    suffix = ":not([type='checkbox']):not([type='radio']):not([role='switch'])"
    return ", ".join(f"{part.strip()}{suffix}" for part in parts)


async def _find_first_visible_locator(candidates: Sequence[Any]) -> Any | None:
    for candidate in candidates:
        try:
            cnt = await candidate.count()
            for i in range(cnt):
                el = candidate.nth(i)
                if await el.is_visible(timeout=1_000):
                    return el
        except Exception:
            continue
    return None


async def _enter_date_value(page: Any, date_input: Any, formatted_date: str) -> None:
    await date_input.scroll_into_view_if_needed(timeout=3_000)
    await date_input.click(force=True, timeout=4_000)
    await page.wait_for_timeout(200)
    await date_input.evaluate(
        """(el, val) => {
            const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
            desc?.set?.call(el, val);
            if (el.value !== val) el.value = val;
            el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: val }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        formatted_date,
    )
    await page.keyboard.press("Control+a")
    await page.keyboard.press("Backspace")
    await page.keyboard.type(formatted_date, delay=30)
    await page.wait_for_timeout(200)
    await page.keyboard.press("Tab")
    await page.wait_for_timeout(500)


async def _pick_date_from_calendar_popup(
    page: Any,
    date_input: Any,
    local_dt: datetime,
) -> bool:
    """Open Meta's calendar popup and click the target day button (handling Next month)."""
    await date_input.scroll_into_view_if_needed(timeout=3_000)
    await date_input.click(force=True, timeout=4_000)
    await page.wait_for_timeout(400)

    month_long = _EN_MONTHS_LONG[local_dt.month - 1]
    day_pat = re.compile(
        rf"(?:\b{local_dt.day}\s+{month_long}\s+{local_dt.year}\b"
        rf"|\b{month_long}\s+{local_dt.day},\s*{local_dt.year}\b"
        rf"|\b{local_dt.day}\s+tháng\s+{local_dt.month}\b.*\b{local_dt.year}\b)",
        re.IGNORECASE,
    )
    next_month_loc = page.locator(
        "[role='button'][aria-label*='Next month' i], button[aria-label*='Next month' i], "
        "[role='button'][aria-label*='Tháng sau' i], button[aria-label*='Tháng sau' i], "
        "[role='button'][aria-label*='Tháng tiếp' i], button[aria-label*='Tháng tiếp' i]"
    )

    for _attempt in range(3):
        day_candidates = page.locator("[role='button'][aria-label], button[aria-label]")
        cnt = await day_candidates.count()
        for idx in range(cnt):
            btn = day_candidates.nth(idx)
            try:
                aria = (await btn.get_attribute("aria-label") or "").strip()
                if not aria or not day_pat.search(aria):
                    continue
                if not await btn.is_visible(timeout=500):
                    continue
                aria_disabled = (await btn.get_attribute("aria-disabled") or "").lower() == "true"
                has_disabled = (await btn.get_attribute("disabled")) is not None
                if aria_disabled or has_disabled:
                    raise ScheduleHorizonExceededError(
                        f"Calendar date {local_dt.date().isoformat()} is disabled in Meta Business Suite.",
                        earliest_schedulable_on=compute_earliest_schedulable_on(local_dt),
                    )
                await btn.click(timeout=3_000)
                await page.wait_for_timeout(500)
                return True
            except ScheduleHorizonExceededError:
                raise
            except Exception:
                continue

        next_btn = await _find_first_visible_locator((next_month_loc,))
        if next_btn is not None:
            try:
                await next_btn.click(timeout=2_500)
                await page.wait_for_timeout(400)
                continue
            except Exception:
                break

        clicked_fallback = False
        try:
            clicked_fallback = bool(
                await page.evaluate(
                    """() => {
                        const vis = (el) => {
                            const r = el.getBoundingClientRect();
                            const s = getComputedStyle(el);
                            return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
                        };
                        const monthPat = /^(?:January|February|March|April|May|June|July|August|September|October|November|December|Tháng\\s+\\d+)\\s+202\\d$/i;
                        const headings = Array.from(document.querySelectorAll("h1, h2, h3, div, span"))
                            .filter(vis)
                            .filter(el => monthPat.test((el.innerText || '').replace(/\\s+/g, ' ').trim()))
                            .sort((a, b) => a.getBoundingClientRect().width - b.getBoundingClientRect().width);
                        if (!headings.length) return false;
                        const h = headings[0];
                        const hr = h.getBoundingClientRect();
                        const hCx = hr.left + hr.width / 2;
                        const hCy = hr.top + hr.height / 2;
                        let box = h.parentElement;
                        for (let depth = 0; depth < 4 && box; depth++, box = box.parentElement) {
                            const btns = Array.from(box.querySelectorAll("button, [role='button'], [tabindex='0']"))
                                .filter(vis)
                                .filter(el => !el.closest("[role='grid']"))
                                .filter(el => el.getAttribute('aria-disabled') !== 'true' && !el.hasAttribute('disabled'))
                                .map(el => {
                                    const r = el.getBoundingClientRect();
                                    const cx = r.left + r.width / 2;
                                    const cy = r.top + r.height / 2;
                                    const prio = el.matches("button, [role='button']") ? 1 : 0;
                                    return { el, r, cx, cy, prio };
                                })
                                .filter(x => x.r.width <= 60 && x.r.height <= 60 && Math.abs(x.cy - hCy) <= 24 && x.cx > hCx)
                                .sort((a, b) => (b.prio - a.prio) || (b.cx - a.cx));
                            if (btns.length) {
                                btns[0].el.click();
                                return true;
                            }
                        }
                        return false;
                    }"""
                )
            )
        except Exception:
            clicked_fallback = False

        if not clicked_fallback:
            break
        await page.wait_for_timeout(400)

    return False


async def _set_date_and_time_inputs(
    page: Any,
    target_dt: datetime,
    *,
    scope: Any | None = None,
) -> dict[str, str]:
    """Locate visible Date and Time inputs in Meta scheduling panel and set target_dt."""
    root = scope or page
    local_dt = target_dt.astimezone(TZ_VN)

    date_input = await _find_first_visible_locator(
        (
            root.locator(_non_choice_input_selector("input[placeholder*='dd/']", "input[placeholder*='mm/']", "input[placeholder*='yyyy' i]")),
            root.locator(_non_choice_input_selector("input[aria-label*='Date' i]", "input[aria-label*='Ngày' i]")),
            root.locator(_non_choice_input_selector("input[value*='/202']", "input[value*='202']", "input[value*='tháng' i]")),
        )
    )
    if date_input is None:
        raise RuntimeError("Could not locate visible Schedule Date input.")

    prefill_date = (await date_input.input_value(timeout=2_000)).strip()
    formatted_date = format_date_for_input(local_dt, prefill_date)
    await _enter_date_value(page, date_input, formatted_date)

    body_after_date = await _safe_body_text(page)
    if _HORIZON_ERROR_RE.search(body_after_date):
        raise ScheduleHorizonExceededError(
            f"Target date {formatted_date} ({local_dt.isoformat()}) exceeds Meta scheduling window.",
            earliest_schedulable_on=compute_earliest_schedulable_on(local_dt),
        )

    final_date = (await date_input.input_value(timeout=2_000)).strip()
    if not matches_facebook_schedule_date(final_date, local_dt):
        await _pick_date_from_calendar_popup(page, date_input, local_dt)
        body_after_date = await _safe_body_text(page)
        if _HORIZON_ERROR_RE.search(body_after_date):
            raise ScheduleHorizonExceededError(
                f"Target date {formatted_date} ({local_dt.isoformat()}) exceeds Meta scheduling window.",
                earliest_schedulable_on=compute_earliest_schedulable_on(local_dt),
            )
        final_date = (await date_input.input_value(timeout=2_000)).strip()
        if not matches_facebook_schedule_date(final_date, local_dt):
            raise RuntimeError(
                f"Schedule date input did not update to {local_dt.strftime('%d/%m/%Y')} (got {final_date!r})"
            )

    applied_time = ""
    hours_spin = root.locator(
        "[role='spinbutton'][aria-label*='Hour' i], input[aria-label*='Hour' i]:not([type='checkbox']), "
        "[role='spinbutton'][aria-label*='Giờ' i], input[aria-label*='Giờ' i]:not([type='checkbox'])"
    ).first
    mins_spin = root.locator(
        "[role='spinbutton'][aria-label*='Minute' i], input[aria-label*='Minute' i]:not([type='checkbox']), "
        "[role='spinbutton'][aria-label*='Phút' i], input[aria-label*='Phút' i]:not([type='checkbox'])"
    ).first
    if await _is_visible(hours_spin, timeout_ms=1_200) and await _is_visible(mins_spin, timeout_ms=1_200):
        meridiem_el = root.locator(
            "[role='spinbutton'][aria-label*='Meridiem' i], input[aria-label*='Meridiem' i], [aria-label*='AM/PM' i]"
        ).first
        has_meridiem = await _is_visible(meridiem_el, timeout_ms=800)
        hr_val = f"{(local_dt.hour % 12 or 12):02d}" if has_meridiem else f"{local_dt.hour:02d}"
        min_val = f"{local_dt.minute:02d}"

        await hours_spin.click(timeout=3_000)
        await page.keyboard.press("Control+a")
        await page.keyboard.type(hr_val, delay=40)
        await mins_spin.click(timeout=3_000)
        await page.keyboard.press("Control+a")
        await page.keyboard.type(min_val, delay=40)
        if has_meridiem:
            await meridiem_el.click(timeout=3_000)
            await page.keyboard.type("PM" if local_dt.hour >= 12 else "AM", delay=40)
        await page.keyboard.press("Enter")
        await page.keyboard.press("Escape")
        applied_time = f"{hr_val}:{min_val}" + (f" {'PM' if local_dt.hour >= 12 else 'AM'}" if has_meridiem else "")
    else:
        time_input = await _find_first_visible_locator(
            (
                root.locator(_non_choice_input_selector("input[aria-label*='Time' i]", "input[aria-label*='Thời gian' i]", "input[aria-label*='Giờ' i]", "input[placeholder*=':']")),
                root.locator(_non_choice_input_selector("input[value*=':']")),
            )
        )
        if time_input is None:
            raise RuntimeError("Could not locate visible Schedule Time input.")

        prefill_time = (await time_input.input_value(timeout=2_000)).strip()
        formatted_time = format_time_for_input(local_dt, prefill_time)
        await time_input.scroll_into_view_if_needed(timeout=3_000)
        await time_input.click(force=True, timeout=4_000)
        await page.wait_for_timeout(150)
        await time_input.evaluate(
            """(el, val) => {
                const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
                desc?.set?.call(el, val);
                if (el.value !== val) el.value = val;
                el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: val }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
            }""",
            formatted_time,
        )
        await page.keyboard.press("Control+a")
        await page.keyboard.type(formatted_time, delay=30)
        await page.keyboard.press("Tab")
        applied_time = formatted_time

    await page.wait_for_timeout(400)
    final_date = (await date_input.input_value(timeout=2_000)).strip()
    if not matches_facebook_schedule_date(final_date, local_dt):
        raise RuntimeError(
            f"Schedule date input changed unexpectedly to {final_date!r} (expected {local_dt.strftime('%d/%m/%Y')})"
        )
    return {
        "prefill_date": prefill_date,
        "applied_date": final_date or formatted_date,
        "applied_time": applied_time,
    }


async def _find_sticky_footer_action_button(page: Any, pattern_js: str) -> dict[str, Any]:
    """Score and locate the primary sticky-footer button (Next or Schedule), excluding radios/switches."""
    return await page.evaluate(
        f"""() => {{
            const clean = (s) => (s || '').replace(/[\\u200B-\\u200D\\uFEFF\\u200E\\u200F]/g, '').replace(/\\s+/g, ' ').trim();
            const pat = new RegExp({json.dumps(pattern_js)}, 'i');
            const vis = (el) => {{
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
            }};
            const dis = (el) => Boolean(el.closest("[disabled], [aria-disabled='true']")) || el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true';
            const isChoice = (el) => {{
                const role = (el.getAttribute('role') || '').toLowerCase();
                const typ = (el.getAttribute('type') || '').toLowerCase();
                return role === 'radio' || role === 'switch' || typ === 'radio' || typ === 'checkbox'
                    || Boolean(el.closest("[role='radio'], [role='switch'], input[type='radio'], input[type='checkbox']"));
            }};
            const hasSticky = (el) => {{
                let c = el;
                while (c && c !== document.body) {{
                    const s = getComputedStyle(c);
                    const r = c.getBoundingClientRect();
                    if ((s.position === 'fixed' || s.position === 'sticky') && r.bottom >= window.innerHeight - 180) return true;
                    c = c.parentElement;
                }}
                return false;
            }};
            const candidates = Array.from(document.querySelectorAll("button, [role='button']"))
                .filter(vis)
                .filter(el => !isChoice(el))
                .filter(el => {{
                    const t = clean(el.textContent);
                    const a = clean(el.getAttribute('aria-label'));
                    const ti = clean(el.getAttribute('title'));
                    return pat.test(t) || pat.test(a) || pat.test(ti);
                }})
                .map(el => {{
                    const r = el.getBoundingClientRect();
                    const tag = el.tagName.toLowerCase();
                    const t = clean(el.textContent) || clean(el.getAttribute('aria-label'));
                    const score = (tag === 'button' ? 6000 : 3000)
                        + (pat.test(t) && t.length <= 20 ? 4000 : 0)
                        + (r.bottom >= window.innerHeight - 160 ? 8000 : 0)
                        + (r.left >= window.innerWidth * 0.5 ? 2500 : 0)
                        + (hasSticky(el) ? 5000 : 0)
                        + Math.max(0, r.top) + r.left * 0.1;
                    return {{ el, score, disabled: dis(el), text: t }};
                }})
                .sort((a, b) => b.score - a.score);
            if (!candidates.length) return {{ found: false, disabled: true, text: '' }};
            const top = candidates[0];
            top.el.scrollIntoView({{ block: 'center', inline: 'center' }});
            const r = top.el.getBoundingClientRect();
            return {{ found: true, disabled: top.disabled, text: top.text, x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) }};
        }}"""
    )


async def _click_scored_footer_button(page: Any, pattern_js: str) -> str:
    res = await page.evaluate(
        f"""() => {{
            const clean = (s) => (s || '').replace(/[\\u200B-\\u200D\\uFEFF\\u200E\\u200F]/g, '').replace(/\\s+/g, ' ').trim();
            const pat = new RegExp({json.dumps(pattern_js)}, 'i');
            const vis = (el) => {{
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
            }};
            const dis = (el) => Boolean(el.closest("[disabled], [aria-disabled='true']")) || el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true';
            const isChoice = (el) => {{
                const role = (el.getAttribute('role') || '').toLowerCase();
                const typ = (el.getAttribute('type') || '').toLowerCase();
                return role === 'radio' || role === 'switch' || typ === 'radio' || typ === 'checkbox'
                    || Boolean(el.closest("[role='radio'], [role='switch'], input[type='radio'], input[type='checkbox']"));
            }};
            const candidates = Array.from(document.querySelectorAll("button, [role='button']"))
                .filter(vis)
                .filter(el => !dis(el) && !isChoice(el))
                .filter(el => {{
                    const t = clean(el.textContent);
                    const a = clean(el.getAttribute('aria-label'));
                    return pat.test(t) || pat.test(a);
                }})
                .map(el => {{
                    const r = el.getBoundingClientRect();
                    const tag = el.tagName.toLowerCase();
                    const t = clean(el.textContent) || clean(el.getAttribute('aria-label'));
                    const score = (tag === 'button' ? 6000 : 3000)
                        + (pat.test(t) && t.length <= 20 ? 4000 : 0)
                        + (r.bottom >= window.innerHeight - 160 ? 8000 : 0)
                        + (r.left >= window.innerWidth * 0.5 ? 2500 : 0)
                        + Math.max(0, r.top) + r.left * 0.1;
                    return {{ el, score, text: t }};
                }})
                .sort((a, b) => b.score - a.score);
            if (!candidates.length) return '';
            const top = candidates[0];
            top.el.scrollIntoView({{ block: 'center', inline: 'center' }});
            top.el.click();
            return top.text;
        }}"""
    )
    if not res:
        raise RuntimeError(f"Could not click scored footer button matching /{pattern_js}/.")
    return str(res)


async def _wait_for_upload_ready(
    page: Any,
    button_pattern_js: str,
    *,
    timeout_s: float = DEFAULT_UPLOAD_TIMEOUT_S,
    stall_timeout_s: float = DEFAULT_STALL_TIMEOUT_S,
    label: str = "upload",
) -> None:
    """Wait until video upload reaches 100% and scored footer action button is enabled."""
    deadline = time.monotonic() + timeout_s
    last_progress_signature = ""
    last_progress_at = time.monotonic()
    last_logged_phase = ""
    last_log_at = 0.0

    while time.monotonic() < deadline:
        await _assert_no_blocker(page)
        body = await _safe_body_text(page)
        if _HORIZON_ERROR_RE.search(body):
            raise ScheduleHorizonExceededError("Meta Business Suite rejected the selected schedule date.")

        pcts = re.findall(r"\b\d{1,3}%\b", body)
        try:
            raw_bars = await page.evaluate(
                """() => Array.from(document.querySelectorAll("[role='progressbar'], progress"))
                    .map(el => {
                        const raw = el.getAttribute('aria-valuenow') ?? el.value;
                        if (raw === null || raw === undefined || String(raw).trim() === '') return null;
                        const val = Number(raw);
                        if (!Number.isFinite(val)) return null;
                        const maxRaw = el.getAttribute('aria-valuemax') ?? el.max ?? 100;
                        const maxVal = Number(maxRaw);
                        return (Number.isFinite(maxVal) && maxVal > 0 && maxVal !== 100)
                            ? (val / maxVal) * 100
                            : val;
                    })
                    .filter(v => v !== null)"""
            )
        except Exception:
            raw_bars = []
        bar_nums = [float(v) for v in raw_bars if isinstance(v, (int, float))]
        bar_vals = [f"{v:.1f}" for v in bar_nums]

        if re.search(r"uploading media|đang tải phương tiện", body, re.IGNORECASE):
            media_phase = "uploading_media"
        elif re.search(r"processing media|đang xử lý", body, re.IGNORECASE):
            media_phase = "processing_media"
        else:
            media_phase = "idle"

        sig = f"{','.join(pcts[:4])}|{','.join(bar_vals[:4])}|{media_phase}|{await _safe_url(page)}"
        if sig != last_progress_signature:
            last_progress_signature = sig
            last_progress_at = time.monotonic()

        btn_state = await _find_sticky_footer_action_button(page, button_pattern_js)
        uploading_active = bool(
            media_phase in ("uploading_media", "processing_media")
            or (_UPLOAD_ACTIVITY_TEXT_RE.search(body) and "100%" not in body)
            or any(v < 100.0 for v in bar_nums)
        )

        now_mono = time.monotonic()
        if media_phase != last_logged_phase or (now_mono - last_log_at) >= 30.0:
            last_logged_phase = media_phase
            last_log_at = now_mono
            _log(
                f"Waiting {label}: pcts={pcts[:2]} bars={bar_vals[:2]} "
                f"phase={media_phase} btn={btn_state.get('text')!r} disabled={btn_state.get('disabled')}"
            )

        if btn_state.get("found") and not btn_state.get("disabled") and not uploading_active:
            return

        effective_stall_s = max(stall_timeout_s, 900.0) if media_phase == "processing_media" else stall_timeout_s
        if time.monotonic() - last_progress_at > effective_stall_s:
            raise TimeoutError(
                f"Upload stalled for >{effective_stall_s:.0f}s while waiting for {label} (last={last_progress_signature!r})."
            )
        await page.wait_for_timeout(2_500)

    raise TimeoutError(f"Timed out after {timeout_s:.0f}s waiting for {label} upload completion.")


async def _upload_main_thumbnail(page: Any, thumbnail_path: Path) -> bool:
    """Upload 16:9 thumbnail image and confirm dialog if Meta opens one."""
    thumb_btn = page.locator("button, [role='button'], label, a").filter(
        has_text=re.compile(r"upload image|upload photo|tải hình ảnh lên|tải ảnh lên|hình thu nhỏ|thumbnail", re.IGNORECASE)
    ).last
    uploaded = False
    if await _is_visible(thumb_btn, timeout_ms=4_000):
        uploaded = await _trigger_file_chooser_cdp_async(
            page,
            lambda: thumb_btn.click(timeout=4_000),
            thumbnail_path,
            timeout_s=6.0,
        )
    if not uploaded:
        uploaded = await _set_input_files_cdp_async(
            page,
            ("input[type='file'][accept*='image']", "input[type='file'][accept*='.jpg']"),
            thumbnail_path,
        )
    if uploaded:
        await page.wait_for_timeout(1_000)
        confirm_btn = page.get_by_role(
            "button",
            name=re.compile(r"^(confirm|xác nhận|save|done|apply|lưu|xong|áp dụng)$", re.IGNORECASE),
        ).last
        if await _is_visible(confirm_btn, timeout_ms=2_500):
            try:
                await confirm_btn.click(timeout=4_000)
            except Exception:
                pass
    return uploaded


async def _wait_for_schedule_confirm_async(
    page: Any,
    *,
    composer_segment: str,
    label: str,
    target_dt: datetime,
    applied_date: str,
    timeout_s: float = 60.0,
) -> None:
    """Wait until Meta confirms scheduling or leaves the composer URL."""
    await page.wait_for_timeout(3_000)
    confirm_deadline = time.monotonic() + timeout_s
    while time.monotonic() < confirm_deadline:
        cur_url = await _safe_url(page)
        body = await _safe_body_text(page)
        if _HORIZON_ERROR_RE.search(body):
            raise ScheduleHorizonExceededError(
                f"Meta rejected schedule date for {label}: {applied_date}",
                earliest_schedulable_on=compute_earliest_schedulable_on(target_dt),
            )
        if composer_segment not in cur_url or _SCHEDULED_CONFIRM_TEXT_RE.search(body):
            await page.wait_for_timeout(2_000)
            break
        await page.wait_for_timeout(1_500)


async def _upload_main_video_async(
    context: Any,
    job: FacebookUploadJob,
    *,
    debug_dir: Path = DEBUG_DIR,
    upload_timeout_s: float = DEFAULT_UPLOAD_TIMEOUT_S,
) -> dict[str, Any]:
    page = await context.new_page()
    try:
        url = META_POST_COMPOSER_URL_TMPL.format(asset_id=job.target_asset_id)
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await page.wait_for_timeout(2_500)
        await _verify_active_page_guard(
            page,
            target_page_name=job.target_page_name,
            target_asset_id=job.target_asset_id,
            forbidden_page_names=job.forbidden_page_names,
            debug_dir=debug_dir,
        )

        # 1. Attach 16:9 1080p master via CDP without 50 MiB limit.
        await _retry_ui_step(
            page,
            f"{job.episode_id}-attach-main-video",
            lambda: _attach_video_via_composer(page, job.video_path, is_reel=False, debug_dir=debug_dir),
            attempts=2,
            debug_dir=debug_dir,
        )
        await page.wait_for_timeout(2_000)

        # 2. Fill & verify Post description + Video title while upload streams.
        if not await _fill_and_verify_description(page, job.description):
            raise RuntimeError("Could not fill and verify Post description textbox.")

        title_loc = page.locator(
            "input[placeholder*='title' i], input[placeholder*='tiêu đề' i], "
            "input[aria-label*='Video title' i], input[aria-label*='Tiêu đề' i]"
        ).first
        title_filled = await _fill_text_field(title_loc, job.title)

        thumb_uploaded = False
        if job.thumbnail_path and job.thumbnail_path.is_file():
            thumb_uploaded = await _upload_main_thumbnail(page, job.thumbnail_path)

        subtitles_uploaded = False
        if job.subtitles_path and job.subtitles_path.is_file():
            srt_copy = prepare_facebook_subtitles_copy(
                job.subtitles_path, job.episode_id, DEBUG_DIR / "srt-tmp"
            )
            captions_toggle = page.locator("button, [role='button'], [role='tab']").filter(
                has_text=re.compile(r"captions|subtitles|phụ đề", re.IGNORECASE)
            ).first
            if await _is_visible(captions_toggle, timeout_ms=2_500):
                try:
                    await captions_toggle.click(timeout=3_000)
                    await page.wait_for_timeout(500)
                except Exception:
                    pass
            upload_srt_btn = page.locator("button, [role='button']").filter(
                has_text=re.compile(r"upload.*\.srt|upload captions|tải lên.*\.srt", re.IGNORECASE)
            ).first
            if await _is_visible(upload_srt_btn, timeout_ms=2_000):
                subtitles_uploaded = await _trigger_file_chooser_cdp_async(
                    page,
                    lambda: upload_srt_btn.click(timeout=3_000),
                    srt_copy,
                    timeout_s=5.0,
                )
            if not subtitles_uploaded:
                subtitles_uploaded = await _set_input_files_cdp_async(
                    page,
                    ("input[type='file'][accept*='.srt']", "input[type='file'][accept*='subrip']"),
                    srt_copy,
                )

        # 3. Enable Schedule toggle (NEVER Publish now!).
        if not job.schedule_at:
            raise ValueError("schedule_at is required for scheduled upload.")
        target_dt = parse_aware_iso(job.schedule_at)
        await _open_schedule_panel_async(page, is_reel=False)
        dt_info = await _set_date_and_time_inputs(page, target_dt)

        # 4. Wait for 100% upload + enabled Schedule footer button, safety-check text, then click.
        sched_pattern = r"^(schedule|lên lịch|đặt lịch)$"
        await _wait_for_upload_ready(
            page,
            sched_pattern,
            timeout_s=upload_timeout_s,
            label=f"{job.episode_id}/main",
        )
        if not title_filled:
            title_filled = await _fill_text_field(title_loc, job.title)
        if not thumb_uploaded and job.thumbnail_path and job.thumbnail_path.is_file():
            thumb_uploaded = await _upload_main_thumbnail(page, job.thumbnail_path)
            if thumb_uploaded:
                await _wait_for_upload_ready(
                    page,
                    sched_pattern,
                    timeout_s=120.0,
                    label=f"{job.episode_id}/main-post-thumb",
                )
        btn_ready = await _find_sticky_footer_action_button(page, sched_pattern)
        if not btn_ready.get("found") or btn_ready.get("disabled"):
            raise RuntimeError(
                f"Schedule button not ready before submit for {job.episode_id}/main: {btn_ready}"
            )
        clicked_label = await _click_scored_footer_button(page, sched_pattern)
        if not re.search(r"schedule|lên lịch|đặt lịch", clicked_label, re.IGNORECASE):
            raise NonRetryableFacebookError(
                f"Safety abort: expected Schedule button, got {clicked_label!r}."
            )

        await _wait_for_schedule_confirm_async(
            page,
            composer_segment="composer",
            label=f"{job.episode_id}/main",
            target_dt=target_dt,
            applied_date=dt_info["applied_date"],
        )

        shot = await _save_debug_shot(page, f"{job.episode_id}-main-scheduled", debug_dir)
        return {
            "status": "scheduled",
            "scheduled_at": target_dt.astimezone(TZ_VN).isoformat(),
            "notes": None,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "video_size_bytes": job.video_path.stat().st_size,
            "thumbnail_uploaded": thumb_uploaded,
            "subtitles_uploaded": subtitles_uploaded,
            "date_time_applied": dt_info,
            "screenshot": shot,
        }
    finally:
        try:
            await page.close()
        except Exception:
            pass


async def _upload_reel_async(
    context: Any,
    job: FacebookUploadJob,
    *,
    debug_dir: Path = DEBUG_DIR,
    upload_timeout_s: float = DEFAULT_UPLOAD_TIMEOUT_S,
) -> dict[str, Any]:
    page = await context.new_page()
    try:
        url = META_REEL_COMPOSER_URL_TMPL.format(asset_id=job.target_asset_id)
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await page.wait_for_timeout(2_500)
        await _verify_active_page_guard(
            page,
            target_page_name=job.target_page_name,
            target_asset_id=job.target_asset_id,
            forbidden_page_names=job.forbidden_page_names,
            debug_dir=debug_dir,
        )

        # 1. Attach 9:16 1080p Reel via CDP without 50 MiB limit.
        await _retry_ui_step(
            page,
            f"{job.episode_id}-attach-{job.asset}",
            lambda: _attach_video_via_composer(page, job.video_path, is_reel=True, debug_dir=debug_dir),
            attempts=2,
            debug_dir=debug_dir,
        )
        await page.wait_for_timeout(1_500)

        # 2. Fill & verify Reel Description + Tags.
        if not await _fill_and_verify_description(page, job.description):
            raise RuntimeError(f"Could not fill and verify Reel description ({job.episode_id}/{job.asset}).")

        if job.tags:
            tags_input = page.locator(
                "input[placeholder*='keywords' i], input[placeholder*='từ khóa' i], "
                "input[role='combobox'][type='text']"
            ).first
            if await _is_visible(tags_input, timeout_ms=2_000):
                for tag in job.tags[:5]:
                    try:
                        if not await _is_visible(tags_input, timeout_ms=1_500):
                            break
                        await tags_input.click(timeout=2_500)
                        await tags_input.fill(tag)
                        await tags_input.press("Enter")
                        await page.wait_for_timeout(200)
                    except Exception:
                        break

        # 3. Advance Create -> Edit -> Share via scored footer Next button.
        next_pattern = r"^(next|tiếp|tiếp theo|tiếp tục|kế tiếp|continue)$"
        for step_idx in range(3):
            next_state = await _find_sticky_footer_action_button(page, next_pattern)
            if not next_state.get("found"):
                break
            await _wait_for_upload_ready(
                page,
                next_pattern,
                timeout_s=upload_timeout_s,
                label=f"{job.episode_id}/{job.asset}-next-{step_idx + 1}",
            )
            await _click_scored_footer_button(page, next_pattern)
            await page.wait_for_timeout(1_500)

        # 4. Step Share -> select Schedule pill/radio & set date/time (NEVER Share now!).
        if not job.schedule_at:
            raise ValueError("schedule_at is required for scheduled Reel upload.")
        target_dt = parse_aware_iso(job.schedule_at)
        await _open_schedule_panel_async(page, is_reel=True)
        dt_info = await _set_date_and_time_inputs(page, target_dt)

        sched_pattern = r"^(schedule|lên lịch|đặt lịch)$"
        await _wait_for_upload_ready(
            page,
            sched_pattern,
            timeout_s=upload_timeout_s,
            label=f"{job.episode_id}/{job.asset}-schedule",
        )
        clicked_label = await _click_scored_footer_button(page, sched_pattern)
        if not re.search(r"schedule|lên lịch|đặt lịch", clicked_label, re.IGNORECASE):
            raise NonRetryableFacebookError(
                f"Safety abort on Reel {job.episode_id}/{job.asset}: expected Schedule button, got {clicked_label!r}."
            )

        await _wait_for_schedule_confirm_async(
            page,
            composer_segment="reels_composer",
            label=f"{job.episode_id}/{job.asset}",
            target_dt=target_dt,
            applied_date=dt_info["applied_date"],
        )

        shot = await _save_debug_shot(page, f"{job.episode_id}-{job.asset}-scheduled", debug_dir)
        return {
            "status": "scheduled",
            "scheduled_at": target_dt.astimezone(TZ_VN).isoformat(),
            "notes": None,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "video_size_bytes": job.video_path.stat().st_size,
            "date_time_applied": dt_info,
            "screenshot": shot,
        }
    finally:
        try:
            await page.close()
        except Exception:
            pass


async def _detect_login_challenge_kind(page: Any) -> tuple[str, str, str]:
    """Classify post-submit login challenge as 'captcha', 'verification', or 'error'."""
    url = await _safe_url(page)
    body = await _safe_body_text(page)
    has_otp_input = False
    try:
        otp_loc = page.locator(
            "input[name='approvals_code'], input[autocomplete='one-time-code'], "
            "input[inputmode='numeric'], input[type='tel']"
        ).first
        has_otp_input = await _is_visible(otp_loc, timeout_ms=500)
    except Exception:
        pass
    has_iframe_redacted = False
    try:
        has_iframe_redacted = bool(
            await page.evaluate(
                "() => Array.from(document.querySelectorAll('iframe')).some(f => /captcha|arkose|recaptcha|turnstile|two_step/i.test(f.src || ''))"
            )
        )
    except Exception:
        pass

    captcha_re = re.compile(
        r"verify you are human|enter the characters|type the characters|select all images|arkoselabs|recaptcha|security check.*captcha",
        re.IGNORECASE,
    )
    if (
        captcha_re.search(body)
        or (
            "two_step_verification/authentication" in url
            and "flow=pre_authentication" in url
            and not has_otp_input
        )
        or (has_iframe_redacted and not has_otp_input)
    ):
        return "captcha", url, body[:300]

    verify_re = re.compile(
        r"two-factor|2fa|authentication code|6-digit|8-digit|check your notifications|"
        r"approve.*login|confirmation code|enter code|sent a code|"
        r"xác thực hai yếu tố|mã xác nhận|nhập mã|kiểm tra thông báo|phê duyệt",
        re.IGNORECASE,
    )
    if (
        has_otp_input
        or verify_re.search(body)
        or any(tok in url for tok in ("two_step_verification", "checkpoint", "approvals"))
    ):
        return "verification", url, body[:300]

    if re.search(r"incorrect|wrong password|email.*isn't connected|sai mật khẩu|mật khẩu.*không đúng", body, re.IGNORECASE):
        return "error", url, body[:300]
    return "unknown", url, body[:300]


async def _first_visible_in_locator(loc: Any) -> Any | None:
    try:
        cnt = await loc.count()
        for idx in range(cnt):
            cand = loc.nth(idx)
            if await cand.is_visible(timeout=400):
                return cand
    except Exception:
        pass
    return None


async def _run_login_flow(
    *,
    profile_dir: Path,
    port: int,
    asset_id: str,
    timeout_s: float,
    email: str | None = None,
    password: str | None = None,
    code_file: Path | None = None,
) -> dict[str, Any]:
    from playwright.async_api import async_playwright

    has_creds = bool(email and password)
    chrome = launch_managed_chrome(profile_dir, preferred_port=port, visible=not has_creds)
    planner_url = META_PLANNER_URL_TMPL.format(asset_id=asset_id)
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(chrome.cdp_url, timeout=30_000, is_local=True)
            try:
                context = browser.contexts[0]
                page = context.pages[0] if context.pages else await context.new_page()
                start_url = "https://www.facebook.com/login/" if has_creds else FACEBOOK_HOME_URL
                await page.goto(start_url, wait_until="domcontentloaded", timeout=45_000)
                await page.wait_for_timeout(2_000)

                if has_creds:
                    # Handle Facebook quick-login saved profile screen ("Use another profile").
                    use_other_clicked = await page.evaluate(
                        """() => {
                            const pat = /^(use another profile|dùng trang cá nhân khác|log into another account|đăng nhập bằng tài khoản khác)$/i;
                            const vis = (el) => {
                                const r = el.getBoundingClientRect();
                                const s = getComputedStyle(el);
                                return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
                            };
                            const hits = Array.from(document.querySelectorAll("button, a, [role='button'], div, span"))
                                .filter(vis)
                                .filter(el => pat.test((el.innerText || el.textContent || el.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim()))
                                .sort((a, b) => {
                                    const ca = a.matches("a, button, [role='button']") ? 0 : 1;
                                    const cb = b.matches("a, button, [role='button']") ? 0 : 1;
                                    if (ca !== cb) return ca - cb;
                                    return (a.innerText || '').length - (b.innerText || '').length;
                                });
                            if (!hits.length) return null;
                            const el = hits.find(e => e.matches("a, button, [role='button']")) || hits[0].closest("a, button, [role='button']") || hits[0];
                            el.scrollIntoView({ block: 'center', inline: 'center' });
                            el.click();
                            const r = el.getBoundingClientRect();
                            return { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) };
                        }"""
                    )
                    if use_other_clicked:
                        await page.wait_for_timeout(1_500)
                        has_inputs_now = await _first_visible_in_locator(
                            page.locator("input[name='email'], input[type='email'], input[name='pass'], input[type='password']")
                        )
                        if has_inputs_now is None:
                            await page.mouse.click(use_other_clicked["x"], use_other_clicked["y"])
                            await page.wait_for_timeout(1_500)

                    # Find the first actually visible email and password inputs (skip hidden inputs).
                    email_input = None
                    pass_input = None
                    form_deadline = time.monotonic() + 8.0
                    while time.monotonic() < form_deadline:
                        email_input = await _first_visible_in_locator(
                            page.locator(
                                "input[name='email'], input[autocomplete='username'], input[type='email'], "
                                "input[aria-label*='Email' i], input[aria-label*='Mobile' i], "
                                "input[placeholder*='Email' i], input[type='text']"
                            )
                        )
                        pass_input = await _first_visible_in_locator(
                            page.locator(
                                "input[name='pass'], input[autocomplete='current-password'], "
                                "input[type='password'], input[aria-label*='Password' i], input[placeholder*='Password' i]"
                            )
                        )
                        if email_input is not None and pass_input is not None:
                            break
                        await page.wait_for_timeout(400)

                    if email_input is None or pass_input is None:
                        shot = await _save_debug_shot(page, "login-form-missing", DEBUG_DIR)
                        body_snip = (await _safe_body_text(page))[:300]
                        raise RuntimeError(
                            f"Could not locate visible Facebook email/password inputs at {await _safe_url(page)} "
                            f"(screenshot={shot}): {body_snip}"
                        )

                    await email_input.fill(str(email))
                    await pass_input.fill(str(password))
                    login_btn = await _first_visible_in_locator(
                        page.locator(
                            "button[name='login'], [data-testid='royal_login_button'], "
                            "button[type='submit'], [role='button'][aria-label='Log in'], "
                            "[role='button'][aria-label='Đăng nhập']"
                        )
                    )
                    if login_btn is not None:
                        await login_btn.evaluate("el => el.click()")
                    else:
                        await pass_input.press("Enter")
                    await page.wait_for_timeout(5_000)
                    await _save_debug_shot(page, "login-after-submit", DEBUG_DIR)
                else:
                    await _show_playwright_window_async(page, profile_dir)
                    _log(
                        f"Visible Playwright Chrome opened & focused at {FACEBOOK_HOME_URL} "
                        f"(PID={chrome.pid}, port={chrome.port})"
                    )

                waiting_notified = False
                deadline = time.monotonic() + timeout_s
                while time.monotonic() < deadline:
                    url = await _safe_url(page)
                    kind, _ = await _detect_facebook_blocker(page)
                    has_nav = False
                    try:
                        has_nav = bool(
                            await page.evaluate(
                                "() => Boolean(document.querySelector('[role=\"navigation\"], [aria-label=\"Facebook\"]'))"
                            )
                        )
                    except Exception:
                        pass

                    if kind is None and "facebook.com" in url and has_nav:
                        await page.goto(planner_url, wait_until="domcontentloaded", timeout=45_000)
                        await page.wait_for_timeout(2_500)
                        bkind, _ = await _detect_facebook_blocker(page)
                        if bkind is None and asset_id in await _safe_url(page):
                            await page.wait_for_timeout(1_500)
                            return {
                                "status": "ready",
                                "profile_dir": str(profile_dir),
                                "asset_id": asset_id,
                                "verified_url": planner_url,
                                "pid": chrome.pid,
                                "port": chrome.port,
                            }

                    if has_creds and not has_nav:
                        chal_kind, chal_url, chal_excerpt = await _detect_login_challenge_kind(page)
                        if chal_kind == "captcha":
                            shot = await _save_debug_shot(page, "login-challenge", DEBUG_DIR)
                            raise ChallengeBlockedError(
                                f"CAPTCHA/anti-bot gate at {chal_url} (screenshot={shot}): {chal_excerpt}"
                            )
                        if chal_kind == "error":
                            shot = await _save_debug_shot(page, "login-challenge", DEBUG_DIR)
                            raise LoginRequiredError(
                                f"Facebook rejected credentials at {chal_url} (screenshot={shot}): {chal_excerpt}"
                            )
                        if chal_kind == "verification" and not waiting_notified:
                            shot = str((DEBUG_DIR / "login-challenge.png").resolve())
                            DEBUG_DIR.mkdir(parents=True, exist_ok=True)
                            await page.screenshot(path=shot, full_page=False)
                            _log(
                                f"WAITING_VERIFICATION url={chal_url} screenshot={shot} "
                                f"excerpt={chal_excerpt!r}"
                            )
                            waiting_notified = True

                        if code_file and code_file.is_file():
                            otp_code = code_file.read_text(encoding="utf-8").strip()
                            if otp_code:
                                try:
                                    code_file.unlink()
                                except OSError:
                                    pass
                                otp_input = page.locator(
                                    "input[name='approvals_code'], input[autocomplete='one-time-code'], "
                                    "input[inputmode='numeric'], input[type='tel'], input[type='text']"
                                ).first
                                if await _is_visible(otp_input, timeout_ms=3_000):
                                    await otp_input.fill(otp_code)
                                    await _click_first_visible(
                                        [
                                            page.get_by_role("button", name=re.compile(r"continue|submit|tiếp tục|gửi", re.IGNORECASE)).first,
                                            page.locator("button[type='submit']").first,
                                        ],
                                        timeout_ms=4_000,
                                    )
                                    await page.wait_for_timeout(4_000)
                                    await _click_first_visible(
                                        [
                                            page.get_by_role("button", name=re.compile(r"trust this device|save browser|always confirm|tin cậy|lưu trình duyệt", re.IGNORECASE)).first,
                                        ],
                                        timeout_ms=3_000,
                                    )
                                    await page.wait_for_timeout(3_000)
                                    continue

                    await asyncio.sleep(2.0 if has_creds else 3.0)
                raise TimeoutError(
                    f"Timed out after {timeout_s:.0f}s waiting for Facebook login in {profile_dir}."
                )
            finally:
                try:
                    await browser.close()
                except Exception:
                    pass
    finally:
        chrome.stop()


async def _inspect_ui_async(
    *,
    profile_dir: Path,
    port: int,
    asset_id: str,
    screenshot_dir: Path,
) -> dict[str, Any]:
    from playwright.async_api import async_playwright

    chrome = launch_managed_chrome(profile_dir, preferred_port=port, visible=False)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"asset_id": asset_id, "surfaces": {}}
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(chrome.cdp_url, timeout=30_000, is_local=True)
            try:
                context = browser.contexts[0]
                for name, url in (
                    ("post_composer", META_POST_COMPOSER_URL_TMPL.format(asset_id=asset_id)),
                    ("reel_composer", META_REEL_COMPOSER_URL_TMPL.format(asset_id=asset_id)),
                    ("scheduled_posts", META_SCHEDULED_URL_TMPL.format(asset_id=asset_id)),
                ):
                    page = await context.new_page()
                    try:
                        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                        await page.wait_for_timeout(3_000)
                        await _assert_no_blocker(page, debug_dir=screenshot_dir)
                        shot_path = str((screenshot_dir / f"{name}.png").resolve())
                        await page.screenshot(path=shot_path, full_page=False)
                        snapshot = await page.evaluate(
                            """() => {
                                const vis = (el) => {
                                    const r = el.getBoundingClientRect();
                                    const s = getComputedStyle(el);
                                    return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden';
                                };
                                const btns = Array.from(document.querySelectorAll("button, [role='button']"))
                                    .filter(vis)
                                    .map(b => (b.innerText || b.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim())
                                    .filter(Boolean)
                                    .slice(0, 60);
                                const inputs = Array.from(document.querySelectorAll("input, textarea, [role='textbox'], [role='spinbutton'], [role='switch'], [role='radio']"))
                                    .map(i => ({
                                        tag: i.tagName,
                                        type: i.type || null,
                                        role: i.getAttribute('role'),
                                        aria: i.getAttribute('aria-label'),
                                        placeholder: i.getAttribute('placeholder'),
                                        value: i.value !== undefined ? i.value : null,
                                        visible: vis(i),
                                    }));
                                return { url: location.href, title: document.title, buttons: btns, inputs };
                            }"""
                        )
                        snapshot["screenshot"] = shot_path
                        report["surfaces"][name] = snapshot
                    finally:
                        try:
                            await page.close()
                        except Exception:
                            pass
                return report
            finally:
                try:
                    await browser.close()
                except Exception:
                    pass
    finally:
        chrome.stop()


async def _verify_scheduled_async(
    *,
    profile_dir: Path,
    port: int,
    asset_id: str,
    screenshot_dir: Path,
    fb_schedule_path: Path,
) -> dict[str, Any]:
    from playwright.async_api import async_playwright

    chrome = launch_managed_chrome(profile_dir, preferred_port=port, visible=False)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    sched_data = ensure_facebook_schedule_file(fb_schedule_path)
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(chrome.cdp_url, timeout=30_000, is_local=True)
            try:
                context = browser.contexts[0]
                page = await context.new_page()
                try:
                    url = META_SCHEDULED_URL_TMPL.format(asset_id=asset_id)
                    await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                    await page.wait_for_timeout(3_500)
                    await _verify_active_page_guard(page, target_asset_id=asset_id, debug_dir=screenshot_dir)
                    shot = str((screenshot_dir / "scheduled-posts.png").resolve())
                    await page.screenshot(path=shot, full_page=True)
                    body = await _safe_body_text(page)
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
            finally:
                try:
                    await browser.close()
                except Exception:
                    pass
    finally:
        chrome.stop()

    counts = {"scheduled": 0, "deferred_horizon": 0, "pending": 0, "failed": 0}
    matched_titles: list[str] = []
    body_folded = body.casefold()
    for ep in sched_data.get("episodes", []):
        for key in ("main", "short01", "short02"):
            item = ep["assets"][key]
            st = item.get("status", "pending")
            counts[st] = counts.get(st, 0) + 1
            if st == "scheduled":
                matched = item["title"][:28].casefold() in body_folded
                if not matched:
                    try:
                        desc_first = build_facebook_job(ep["id"], key).description.splitlines()[0].strip()
                        if desc_first and desc_first[:28].casefold() in body_folded:
                            matched = True
                    except Exception:
                        pass
                if matched:
                    matched_titles.append(f"{ep['id']}/{key}")

    return {
        "asset_id": asset_id,
        "screenshot": shot,
        "counts": counts,
        "visible_in_scheduled_list": matched_titles,
    }


async def run_jobs_concurrent_async(
    jobs: Sequence[FacebookUploadJob],
    *,
    profile_dir: Path,
    port: int,
    fb_schedule_path: Path,
    concurrency: int = 3,
    max_main_concurrent: int = 1,
    dry_run: bool = False,
    upload_timeout_s: float = DEFAULT_UPLOAD_TIMEOUT_S,
    yt_schedule_path: Path | None = None,
    exports_dir: Path | None = None,
    reference_now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Execute Facebook uploads concurrently across multiple tabs in one hidden Chrome session."""
    if dry_run:
        return [
            {
                "episode_id": job.episode_id,
                "asset": job.asset,
                "status": "dry_run_ok",
                "job": job.to_summary(),
            }
            for job in jobs
        ]

    if not jobs:
        return []

    fb_path = Path(fb_schedule_path)
    if yt_schedule_path is not None or exports_dir is not None or not fb_path.is_file():
        ensure_facebook_schedule_file(
            fb_path,
            yt_schedule_path or DEFAULT_SCHEDULE_PATH,
            exports_dir or DEFAULT_EXPORTS_DIR,
        )
    elif fb_path.expanduser().resolve() == DEFAULT_FB_SCHEDULE_PATH.resolve():
        ensure_facebook_schedule_file(fb_path, DEFAULT_SCHEDULE_PATH, DEFAULT_EXPORTS_DIR)

    # Pre-check Meta scheduling horizon before launching Chrome so batches where all jobs
    # exceed the forward window record `deferred_horizon` cleanly without browser startup.
    pre_results: dict[int, dict[str, Any]] = {}
    eligible_indexed: list[tuple[int, FacebookUploadJob]] = []
    if reference_now is None:
        ref_now = datetime.now(TZ_VN)
    elif reference_now.tzinfo is None:
        ref_now = reference_now.replace(tzinfo=TZ_VN)
    else:
        ref_now = reference_now.astimezone(TZ_VN)

    for idx, job in enumerate(jobs):
        horizon_patch = evaluate_schedule_horizon(job.schedule_at, now_vn=ref_now)
        if horizon_patch is not None:
            record_facebook_asset_result(
                fb_path,
                job.episode_id,
                job.asset,
                horizon_patch,
                yt_schedule_path=yt_schedule_path,
                exports_dir=exports_dir,
            )
            pre_results[idx] = {"episode_id": job.episode_id, "asset": job.asset, **horizon_patch}
        else:
            eligible_indexed.append((idx, job))

    if not eligible_indexed:
        _log(
            f"All {len(jobs)} job(s) exceed Meta {META_MAX_SCHEDULE_DAYS}-day schedule horizon "
            f"(as of {ref_now.date().isoformat()}); recorded deferred_horizon without launching Chrome."
        )
        return [pre_results[i] for i in range(len(jobs))]

    from playwright.async_api import async_playwright

    chrome = launch_managed_chrome(profile_dir, preferred_port=port, visible=False)
    tab_sem = asyncio.Semaphore(max(1, concurrency))
    main_sem = asyncio.Semaphore(max(1, max_main_concurrent))
    state_lock = asyncio.Lock()

    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(chrome.cdp_url, timeout=30_000, is_local=True)
            try:
                context = browser.contexts[0]

                async def _run_one(job: FacebookUploadJob) -> dict[str, Any]:
                    async def _execute_job() -> dict[str, Any]:
                        try:
                            if job.media_kind == "video_16x9":
                                res = await _upload_main_video_async(
                                    context, job, upload_timeout_s=upload_timeout_s
                                )
                            else:
                                res = await _upload_reel_async(
                                    context, job, upload_timeout_s=upload_timeout_s
                                )
                        except ScheduleHorizonExceededError as exc:
                            patch = {
                                "status": "deferred_horizon",
                                "scheduled_at": None,
                                "earliest_schedulable_on": exc.earliest_schedulable_on,
                                "notes": str(exc),
                            }
                            async with state_lock:
                                record_facebook_asset_result(
                                    fb_path,
                                    job.episode_id,
                                    job.asset,
                                    patch,
                                    yt_schedule_path=yt_schedule_path,
                                    exports_dir=exports_dir,
                                )
                            return {"episode_id": job.episode_id, "asset": job.asset, **patch}
                        except Exception as exc:
                            patch = {
                                "status": "failed",
                                "notes": f"{type(exc).__name__}: {exc}",
                            }
                            async with state_lock:
                                record_facebook_asset_result(
                                    fb_path,
                                    job.episode_id,
                                    job.asset,
                                    patch,
                                    yt_schedule_path=yt_schedule_path,
                                    exports_dir=exports_dir,
                                )
                            raise

                        async with state_lock:
                            record_facebook_asset_result(
                                fb_path,
                                job.episode_id,
                                job.asset,
                                res,
                                yt_schedule_path=yt_schedule_path,
                                exports_dir=exports_dir,
                            )
                        return {"episode_id": job.episode_id, "asset": job.asset, **res}

                    if job.media_kind == "video_16x9":
                        async with main_sem:
                            async with tab_sem:
                                return await _execute_job()
                    async with tab_sem:
                        return await _execute_job()

                raw_results = await asyncio.gather(
                    *(_run_one(j) for _, j in eligible_indexed),
                    return_exceptions=True,
                )
                merged: dict[int, dict[str, Any]] = dict(pre_results)
                failures: list[tuple[FacebookUploadJob, BaseException]] = []
                for (idx, job), item in zip(eligible_indexed, raw_results):
                    if isinstance(item, BaseException):
                        failures.append((job, item))
                    else:
                        merged[idx] = item

                if failures:
                    for _, exc in failures:
                        if isinstance(exc, (LoginRequiredError, ChallengeBlockedError)):
                            raise exc
                    summary = "; ".join(
                        f"{job.episode_id}/{job.asset}: {type(exc).__name__}: {exc}"
                        for job, exc in failures
                    )
                    raise RuntimeError(
                        f"{len(failures)} Facebook upload job(s) failed: {summary}"
                    ) from failures[0][1]
                return [merged[i] for i in range(len(jobs))]
            finally:
                try:
                    await browser.close()
                except Exception:
                    pass
    finally:
        chrome.stop()


def collect_pending_jobs(
    *,
    episode_ids: Sequence[str] | None = None,
    assets: Sequence[str] = ("main", "short01", "short02"),
    exports_dir: Path = DEFAULT_EXPORTS_DIR,
    yt_schedule_path: Path = DEFAULT_SCHEDULE_PATH,
    fb_schedule_path: Path = DEFAULT_FB_SCHEDULE_PATH,
    force: bool = False,
) -> list[FacebookUploadJob]:
    """Collect FacebookUploadJobs across episodes, skipping already scheduled assets unless force=True."""
    selected_eps = set(episode_ids) if episode_ids else None
    if selected_eps:
        forbidden_hit = sorted(selected_eps & FORBIDDEN_EPISODE_IDS)
        if forbidden_hit:
            raise ForbiddenEpisodeError(
                f"Forbidden local-only episode(s) cannot be scheduled: {', '.join(forbidden_hit)}"
            )
    fb_sched = ensure_facebook_schedule_file(fb_schedule_path, yt_schedule_path, exports_dir)
    jobs: list[FacebookUploadJob] = []
    for ep in fb_sched.get("episodes", []):
        ep_id = ep["id"]
        if selected_eps is not None and ep_id not in selected_eps:
            continue
        for asset in assets:
            entry = ep["assets"].get(asset)
            if not entry:
                continue
            if not force and entry.get("status") == "scheduled":
                continue
            jobs.append(
                build_facebook_job(
                    ep_id,
                    asset,
                    exports_dir=exports_dir,
                    schedule_path=yt_schedule_path,
                )
            )
    return jobs


def build_arg_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--profile", default=DEFAULT_PROFILE, help="Chrome profile name or path (default: life).")
    common.add_argument("--port", type=int, default=DEFAULT_CDP_PORT, help=f"CDP port (default: {DEFAULT_CDP_PORT}).")
    common.add_argument("--asset-id", default=DEFAULT_ASSET_ID, help=f"Meta Business asset_id (default: {DEFAULT_ASSET_ID}).")
    common.add_argument("--fb-schedule", type=Path, default=DEFAULT_FB_SCHEDULE_PATH, help="Path to studio/facebook_schedule.json.")

    parser = argparse.ArgumentParser(
        prog="upload_facebook",
        description="Upload and schedule Folded Systems videos/Reels to Meta Business Suite via Chrome CDP.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_login = sub.add_parser("login", parents=[common], help="Open Chrome .profiles/life for Facebook login.")
    p_login.add_argument("--timeout", type=float, default=600.0, help="Seconds to wait for login completion.")
    p_login.add_argument("--email", default=None, help="Optional Facebook email for form entry.")
    p_login.add_argument("--password", default=None, help="Optional Facebook password for form entry.")
    p_login.add_argument("--code-file", type=Path, default=None, help="Optional file path to read a 2FA/OTP code from.")

    p_insp = sub.add_parser("inspect-ui", parents=[common], help="Capture live Meta Business Suite DOM & screenshots.")
    p_insp.add_argument("--screenshot-dir", type=Path, default=DEBUG_DIR / "inspect")

    p_up = sub.add_parser("upload", parents=[common], help="Upload/schedule a single episode asset.")
    p_up.add_argument("--ep", required=True, help="Episode ID (e.g. s1e01-roman-aqueduct).")
    p_up.add_argument("--asset", choices=("main", "short01", "short02"), required=True)
    p_up.add_argument("--schedule-at", default=None, help="Override ISO-8601 timestamp.")
    p_up.add_argument("--dry-run", action="store_true")

    p_ep = sub.add_parser("schedule-episode", parents=[common], help="Schedule all 3 assets for one episode concurrently.")
    p_ep.add_argument("--ep", required=True, help="Episode ID.")
    p_ep.add_argument("--concurrency", type=int, default=3)
    p_ep.add_argument("--max-main-concurrent", type=int, default=1)
    p_ep.add_argument("--force", action="store_true")
    p_ep.add_argument("--dry-run", action="store_true")

    p_q = sub.add_parser("schedule-queue", parents=[common], help="Schedule all eligible episodes in schedule.json.")
    p_q.add_argument("--episodes", nargs="*", default=None, help="Optional subset of episode IDs.")
    p_q.add_argument("--concurrency", type=int, default=3)
    p_q.add_argument("--max-main-concurrent", type=int, default=1)
    p_q.add_argument("--force", action="store_true")
    p_q.add_argument("--dry-run", action="store_true")

    p_ver = sub.add_parser("verify-scheduled", parents=[common], help="Verify scheduled posts list in Meta Business Suite.")
    p_ver.add_argument("--screenshot-dir", type=Path, default=DEBUG_DIR / "verify")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    profile_dir = resolve_profile_dir(args.profile)

    if args.command == "login":
        res = asyncio.run(
            _run_login_flow(
                profile_dir=profile_dir,
                port=args.port,
                asset_id=args.asset_id,
                timeout_s=args.timeout,
                email=args.email,
                password=args.password,
                code_file=args.code_file,
            )
        )
    elif args.command == "inspect-ui":
        res = asyncio.run(
            _inspect_ui_async(
                profile_dir=profile_dir,
                port=args.port,
                asset_id=args.asset_id,
                screenshot_dir=args.screenshot_dir,
            )
        )
    elif args.command == "upload":
        job = build_facebook_job(args.ep, args.asset, schedule_at=args.schedule_at)
        res = asyncio.run(
            run_jobs_concurrent_async(
                [job],
                profile_dir=profile_dir,
                port=args.port,
                fb_schedule_path=args.fb_schedule,
                concurrency=1,
                dry_run=args.dry_run,
                yt_schedule_path=DEFAULT_SCHEDULE_PATH,
                exports_dir=DEFAULT_EXPORTS_DIR,
            )
        )
    elif args.command == "schedule-episode":
        jobs = collect_pending_jobs(
            episode_ids=[args.ep],
            fb_schedule_path=args.fb_schedule,
            force=args.force,
        )
        res = asyncio.run(
            run_jobs_concurrent_async(
                jobs,
                profile_dir=profile_dir,
                port=args.port,
                fb_schedule_path=args.fb_schedule,
                concurrency=args.concurrency,
                max_main_concurrent=args.max_main_concurrent,
                dry_run=args.dry_run,
                yt_schedule_path=DEFAULT_SCHEDULE_PATH,
                exports_dir=DEFAULT_EXPORTS_DIR,
            )
        )
    elif args.command == "schedule-queue":
        jobs = collect_pending_jobs(
            episode_ids=args.episodes,
            fb_schedule_path=args.fb_schedule,
            force=args.force,
        )
        res = asyncio.run(
            run_jobs_concurrent_async(
                jobs,
                profile_dir=profile_dir,
                port=args.port,
                fb_schedule_path=args.fb_schedule,
                concurrency=args.concurrency,
                max_main_concurrent=args.max_main_concurrent,
                dry_run=args.dry_run,
                yt_schedule_path=DEFAULT_SCHEDULE_PATH,
                exports_dir=DEFAULT_EXPORTS_DIR,
            )
        )
    elif args.command == "verify-scheduled":
        res = asyncio.run(
            _verify_scheduled_async(
                profile_dir=profile_dir,
                port=args.port,
                asset_id=args.asset_id,
                screenshot_dir=args.screenshot_dir,
                fb_schedule_path=args.fb_schedule,
            )
        )
    else:
        parser.error(f"Unknown command: {args.command}")
        return 2

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
