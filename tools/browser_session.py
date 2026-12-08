"""Attached Chrome CDP lifecycle and parallel auth checks for Papercraft.

Manages a persistent system Google Chrome instance bound to the local ``life``
profile (which uses Windows App-Bound Encryption tied to ``chrome.exe``) over
the Chrome DevTools Protocol (CDP), without falling back to Playwright's
bundled Chromium.
"""

from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
from datetime import datetime, timezone
import json
import os
import re
import socket
import subprocess
import sys
import time
from typing import Any, Mapping, Sequence
import urllib.error
import urllib.request


def _parse_port(raw_value: str, default: int) -> int:
    if not raw_value:
        return default
    port = int(raw_value)
    if not (1 <= port <= 65535):
        raise ValueError(f"CDP port must be between 1 and 65535, got {port}.")
    return port


REPO_ROOT: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CDP_HOST: str = "127.0.0.1"
DEFAULT_PROFILE_DIR: str = os.path.abspath(
    os.environ.get("PAPERCRAFT_BROWSER_PROFILE_DIR", "").strip()
    or os.path.join(REPO_ROOT, ".profiles", "life")
)
DEFAULT_CDP_PORT: int = _parse_port(
    os.environ.get("PAPERCRAFT_CDP_PORT", "").strip(),
    9225,
)

DEFAULT_AUTH_TARGETS: dict[str, str] = {
    "youtube": "https://studio.youtube.com",
    "google": "https://myaccount.google.com",
    "chatgpt": "https://chatgpt.com",
    "facebook": "https://www.facebook.com",
    "gemini": "https://gemini.google.com/app",
}

_CHROME_LAUNCH_FLAGS: tuple[str, ...] = (
    "--disable-blink-features=AutomationControlled",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-session-crashed-bubble",
    "--hide-crash-restore-bubble",
    "--disable-infobars",
    "--disable-save-password-bubble",
    "--window-size=1440,900",
    "--mute-audio",
)

_LOCK_ARTIFACT_NAMES: tuple[str, ...] = (
    "SingletonLock",
    "SingletonCookie",
    "SingletonSocket",
)

_CHALLENGE_URL_RE = re.compile(
    r"captcha|checkpoint|cdn-cgi/challenge|arkoselabs|two_step_verification|interstitial",
    re.IGNORECASE,
)
_GOOGLE_LOGIN_URL_RE = re.compile(
    r"accounts\.google\.com|ServiceLogin|InteractiveLogin",
    re.IGNORECASE,
)
_GOOGLE_2FA_CHALLENGE_RE = re.compile(
    r"accounts\.google\.com/(?:v3/signin|signin/v2)/challenge/(?!pwd\b)",
    re.IGNORECASE,
)
_FACEBOOK_LOGIN_URL_RE = re.compile(
    r"facebook\.com/(?:login(?:\.php)?|login_with_facebook)|business\.facebook\.com/business/loginpage",
    re.IGNORECASE,
)
_OPENAI_LOGIN_URL_RE = re.compile(
    r"auth(?:0)?\.openai\.com|chatgpt\.com/auth/login",
    re.IGNORECASE,
)
_CHALLENGE_TEXT_RE = re.compile(
    r"verify you are human|just a moment|checking your browser|security check|"
    r"confirm (?:your identity|it['’]s really you)|"
    r"verify (?:you|your account|your identity|it['’]s you)|"
    r"extra (?:layer of security|security step)|"
    r"xác minh (?:bạn|tài khoản|danh tính)|xác thực danh tính|"
    r"xác nhận đúng là bạn|lớp bảo mật bổ sung|kiểm tra bảo mật",
    re.IGNORECASE,
)
_META_LOGIN_TEXT_RE = re.compile(
    r"get started with business tools|log in to (?:meta )?business (?:suite|tools)|"
    r"you are not logged in|please log in to continue|your session has expired|"
    r"log into facebook|create new account|đăng nhập facebook|tạo tài khoản mới|"
    r"bạn chưa đăng nhập|vui lòng đăng nhập để tiếp tục|phiên đăng nhập(?: của bạn)? đã hết hạn",
    re.IGNORECASE,
)
_GOOGLE_INTRO_TEXT_RE = re.compile(
    r"create an account|go to google account|sign in to manage your google account|"
    r"tạo tài khoản|truy cập tài khoản google",
    re.IGNORECASE,
)

_USER_DATA_DIR_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r'(?:^|\s)"--user-data-dir=([^"]+)"(?=\s|$)', re.IGNORECASE),
    re.compile(r'(?:^|\s)--user-data-dir="([^"]+)"(?=\s|$)', re.IGNORECASE),
    re.compile(r'(?:^|\s)--user-data-dir=([^\s"]+)(?=\s|$)', re.IGNORECASE),
)
_CDP_PORT_RE = re.compile(
    r'(?:^|\s)"?--remote-debugging-port=(\d+)"?(?=\s|$)',
    re.IGNORECASE,
)
_CHILD_TYPE_RE = re.compile(r'(?:^|\s)"?--type=([^\s"]+)', re.IGNORECASE)


def _normalize_dir(path_like: str | os.PathLike[str]) -> str:
    return os.path.abspath(os.fspath(path_like))


def _norm_compare_path(path_like: str | os.PathLike[str]) -> str:
    cleaned = os.fspath(path_like).strip().rstrip("\\/")
    return os.path.normcase(os.path.abspath(cleaned))


def cdp_state_path(profile_dir: str | os.PathLike[str] = DEFAULT_PROFILE_DIR) -> str:
    """Return the runtime ``<profile_dir>.cdp.json`` path for a browser profile."""
    return f"{_normalize_dir(profile_dir)}.cdp.json"


def resolve_chrome_executable() -> str:
    """Resolve the system Google Chrome executable path without Chromium fallback.

    Checks ``PAPERCRAFT_CHROME_EXE`` first (failing fast if set to a missing file),
    then standard installation directories. Never falls back to Playwright's
    bundled Chromium because the ``life`` profile uses App-Bound Encryption.
    """
    override = os.environ.get("PAPERCRAFT_CHROME_EXE", "").strip()
    if override:
        if os.path.isfile(override):
            return os.path.abspath(override)
        raise RuntimeError(
            "PAPERCRAFT_CHROME_EXE is set but does not point to an existing Chrome "
            f"executable: {override}"
        )

    candidates: list[str] = []
    if sys.platform == "win32":
        for env_key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env_key, "").strip()
            if base:
                candidates.append(
                    os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
                )
    elif sys.platform == "darwin":
        candidates.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    else:
        candidates.extend(
            [
                "/usr/bin/google-chrome-stable",
                "/usr/bin/google-chrome",
                "/opt/google/chrome/chrome",
            ]
        )

    deduped: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = os.path.normcase(candidate)
        if key not in seen:
            seen.add(key)
            deduped.append(candidate)

    for candidate in deduped:
        if os.path.isfile(candidate):
            return os.path.abspath(candidate)

    raise RuntimeError(
        "System Google Chrome executable was not found (Playwright bundled Chromium "
        "fallback is disabled because the profile uses Windows App-Bound Encryption). "
        f"Checked: {', '.join(deduped) if deduped else '(no candidate paths)'}"
    )


def _read_json_dict(file_path: str) -> dict[str, Any] | None:
    if not os.path.isfile(file_path):
        return None
    try:
        with open(file_path, "r", encoding="utf-8-sig") as handle:
            parsed = json.load(handle)
        return parsed if isinstance(parsed, dict) else None
    except (OSError, json.JSONDecodeError, ValueError):
        return None


def _write_json_file(file_path: str, payload: dict[str, Any], *, compact: bool = False) -> None:
    kwargs: dict[str, Any] = {"ensure_ascii": False}
    if not compact:
        kwargs["indent"] = 2
    else:
        kwargs["separators"] = (",", ":")
    with open(file_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, **kwargs)


def _clear_stale_locks(profile_dir: str) -> bool:
    """Remove unlocked stale lock files; return False if profile is actively locked."""
    lockfile_path = os.path.join(profile_dir, "lockfile")
    if os.path.lexists(lockfile_path):
        try:
            with open(lockfile_path, "r+b"):
                pass
            os.unlink(lockfile_path)
        except OSError:
            return False

    for name in _LOCK_ARTIFACT_NAMES:
        artifact = os.path.join(profile_dir, name)
        if os.path.lexists(artifact):
            try:
                os.unlink(artifact)
            except OSError:
                return False
    return True


def _sanitize_local_state(profile_dir: str) -> None:
    local_state_path = os.path.join(profile_dir, "Local State")
    data = _read_json_dict(local_state_path)
    if data is None:
        return

    modified = False
    metrics = data.get("user_experience_metrics")
    if not isinstance(metrics, dict):
        metrics = {}
        data["user_experience_metrics"] = metrics
        modified = True

    stability = metrics.get("stability")
    if not isinstance(stability, dict):
        stability = {}
        metrics["stability"] = stability
        modified = True

    if stability.get("exited_cleanly") is not True:
        stability["exited_cleanly"] = True
        modified = True
    if stability.get("crash_count", 0) != 0:
        stability["crash_count"] = 0
        modified = True

    if modified:
        try:
            _write_json_file(local_state_path, data, compact=True)
        except OSError:
            pass


def _sanitize_preferences_file(pref_path: str) -> None:
    data = _read_json_dict(pref_path)
    if data is None:
        return

    modified = False
    profile_obj = data.get("profile")
    if not isinstance(profile_obj, dict):
        profile_obj = {}
        data["profile"] = profile_obj
        modified = True

    if profile_obj.get("exit_type") != "Normal":
        profile_obj["exit_type"] = "Normal"
        modified = True
    if profile_obj.get("exited_cleanly") is not True:
        profile_obj["exited_cleanly"] = True
        modified = True
    if profile_obj.get("exit_status") != "Normal":
        profile_obj["exit_status"] = "Normal"
        modified = True

    if modified:
        try:
            _write_json_file(pref_path, data, compact=True)
        except OSError:
            pass


def sanitize_chrome_exit_state(profile_dir: str | os.PathLike[str]) -> None:
    """Mark a Chrome profile's exit state clean and remove unlocked stale lock files.

    Updates ``Default/Preferences`` (and any ``Profile <N>/Preferences``) so
    ``profile.exit_type = "Normal"`` and ``profile.exited_cleanly = True``, updates
    ``Local State`` stability flags, and unlinks unlocked ``lockfile`` /
    ``SingletonLock`` artifacts. Does nothing if the profile is actively locked.
    """
    if not profile_dir:
        return
    abs_dir = _normalize_dir(profile_dir)
    if not os.path.isdir(abs_dir):
        return

    if not _clear_stale_locks(abs_dir):
        return

    _sanitize_local_state(abs_dir)

    profile_subdirs = ["Default"]
    try:
        for entry in os.scandir(abs_dir):
            if entry.is_dir() and (
                entry.name == "Default" or re.fullmatch(r"Profile \d+", entry.name, re.IGNORECASE)
            ):
                if entry.name not in profile_subdirs:
                    profile_subdirs.append(entry.name)
    except OSError:
        pass

    for subdir in profile_subdirs:
        _sanitize_preferences_file(os.path.join(abs_dir, subdir, "Preferences"))


def _cdp_http_json(host: str, port: int, path: str, timeout_s: float) -> Any:
    url = f"http://{host}:{port}{path}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with opener.open(request, timeout=timeout_s) as response:
            if response.status != 200:
                return None
            raw = response.read().decode("utf-8", errors="replace")
        return json.loads(raw)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None


def query_cdp_version(
    host: str = DEFAULT_CDP_HOST,
    port: int = DEFAULT_CDP_PORT,
    timeout_s: float = 2.0,
) -> dict[str, Any] | None:
    """Fetch ``/json/version`` from a running CDP endpoint, or return ``None``."""
    data = _cdp_http_json(host, port, "/json/version", timeout_s)
    return data if isinstance(data, dict) else None


def query_cdp_targets(
    host: str = DEFAULT_CDP_HOST,
    port: int = DEFAULT_CDP_PORT,
    timeout_s: float = 2.0,
) -> list[dict[str, Any]]:
    """Fetch ``/json/list`` targets from a running CDP endpoint."""
    data = _cdp_http_json(host, port, "/json/list", timeout_s)
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict)]


def _is_tcp_port_open(host: str, port: int, timeout_s: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def _extract_user_data_dir(cmdline: str) -> str | None:
    for pattern in _USER_DATA_DIR_PATTERNS:
        match = pattern.search(cmdline)
        if match:
            return match.group(1)
    return None


def _extract_cdp_port(cmdline: str) -> int | None:
    match = _CDP_PORT_RE.search(cmdline)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _is_child_chrome_process(cmdline: str) -> bool:
    return bool(_CHILD_TYPE_RE.search(cmdline))


def _list_chrome_processes() -> list[dict[str, Any]]:
    if sys.platform == "win32":
        ps_cmd = (
            '@(Get-CimInstance Win32_Process -Filter "name=\'chrome.exe\'" '
            "| Select-Object ProcessId,ParentProcessId,CommandLine) "
            "| ConvertTo-Json -Compress"
        )
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                creationflags=creationflags,
            )
        except (OSError, subprocess.SubprocessError):
            return []
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        try:
            parsed = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return []
        items = [parsed] if isinstance(parsed, dict) else parsed
        if not isinstance(items, list):
            return []
        results: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            pid = item.get("ProcessId")
            cmdline = item.get("CommandLine") or ""
            if isinstance(pid, int) and isinstance(cmdline, str):
                results.append(
                    {
                        "pid": pid,
                        "parent_pid": item.get("ParentProcessId"),
                        "cmdline": cmdline,
                    }
                )
        return results

    results = []
    try:
        for entry in os.scandir("/proc"):
            if not entry.is_dir() or not entry.name.isdigit():
                continue
            pid = int(entry.name)
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as handle:
                    cmdline = handle.read().replace(b"\x00", b" ").decode("utf-8", errors="replace")
            except OSError:
                continue
            if re.search(r"\b(chrome|chromium)\b", cmdline, re.IGNORECASE):
                results.append({"pid": pid, "parent_pid": None, "cmdline": cmdline})
    except OSError:
        pass
    return results


def _find_chrome_processes_for_profile(
    profile_dir: str | os.PathLike[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    target_norm = _norm_compare_path(profile_dir)
    main_procs: list[dict[str, Any]] = []
    all_procs: list[dict[str, Any]] = []

    for proc in _list_chrome_processes():
        cmdline = proc["cmdline"]
        raw_dir = _extract_user_data_dir(cmdline)
        if not raw_dir or _norm_compare_path(raw_dir) != target_norm:
            continue
        enriched = {
            **proc,
            "cdp_port": _extract_cdp_port(cmdline),
            "is_child": _is_child_chrome_process(cmdline),
        }
        all_procs.append(enriched)
        if not enriched["is_child"]:
            main_procs.append(enriched)

    return main_procs, all_procs


def _select_primary_pid(
    main_procs: Sequence[dict[str, Any]],
    all_procs: Sequence[dict[str, Any]],
    state: Mapping[str, Any] | None = None,
) -> int | None:
    if main_procs:
        return int(main_procs[0]["pid"])
    if state and isinstance(state.get("pid"), int):
        recorded = int(state["pid"])
        if any(int(p["pid"]) == recorded for p in all_procs):
            return recorded
    if all_procs:
        return int(all_procs[0]["pid"])
    return None


def _cdp_belongs_to_profile(
    port: int,
    main_procs: Sequence[dict[str, Any]],
    all_procs: Sequence[dict[str, Any]],
    state: Mapping[str, Any] | None,
) -> bool:
    if any(p.get("cdp_port") == port for p in main_procs):
        return True
    if any(p.get("cdp_port") == port for p in all_procs):
        return True
    if state and state.get("port") == port and isinstance(state.get("pid"), int):
        recorded_pid = int(state["pid"])
        if any(int(p["pid"]) == recorded_pid for p in all_procs):
            return True
    return False


def _kill_pid_tree(pid: int) -> None:
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T"],
            capture_output=True,
            timeout=5,
            creationflags=creationflags,
        )
        time.sleep(0.5)
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            timeout=5,
            creationflags=creationflags,
        )
        return

    import signal

    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, sig)
        except OSError:
            return
        time.sleep(0.4)


def _write_cdp_state(
    *,
    profile_dir: str,
    port: int,
    pid: int | None,
    chrome_exe: str | None,
    version: Mapping[str, Any],
    minimized: bool,
) -> str:
    state_path = cdp_state_path(profile_dir)
    payload: dict[str, Any] = {
        "profile_dir": profile_dir,
        "host": DEFAULT_CDP_HOST,
        "port": port,
        "cdp_url": f"http://{DEFAULT_CDP_HOST}:{port}",
        "pid": pid,
        "chrome_exe": chrome_exe,
        "browser": version.get("Browser"),
        "webSocketDebuggerUrl": version.get("webSocketDebuggerUrl"),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "minimized": minimized,
    }
    _write_json_file(state_path, payload, compact=False)
    return state_path


def status_attached_chrome(
    profile_dir: str | os.PathLike[str] = DEFAULT_PROFILE_DIR,
    port: int = DEFAULT_CDP_PORT,
) -> dict[str, Any]:
    """Return status, PID, browser version, target count, and paths for attached Chrome."""
    abs_profile_dir = _normalize_dir(profile_dir)
    port = int(port)
    state_path = cdp_state_path(abs_profile_dir)
    state = _read_json_dict(state_path)
    version = query_cdp_version(DEFAULT_CDP_HOST, port)
    main_procs, all_procs = _find_chrome_processes_for_profile(abs_profile_dir)
    primary_pid = _select_primary_pid(main_procs, all_procs, state)

    cdp_for_profile = bool(
        version is not None and _cdp_belongs_to_profile(port, main_procs, all_procs, state)
    )
    targets = query_cdp_targets(DEFAULT_CDP_HOST, port) if cdp_for_profile else []

    if cdp_for_profile:
        status = "running"
    elif version is not None or _is_tcp_port_open(DEFAULT_CDP_HOST, port):
        status = "port_occupied_by_other"
    elif all_procs:
        status = "running_without_cdp"
    else:
        status = "stopped"

    return {
        "status": status,
        "cdp_ready": cdp_for_profile,
        "cdp_url": f"http://{DEFAULT_CDP_HOST}:{port}" if cdp_for_profile else None,
        "host": DEFAULT_CDP_HOST,
        "port": port,
        "pid": primary_pid,
        "pids": [int(p["pid"]) for p in all_procs],
        "browser": version.get("Browser") if cdp_for_profile and version else None,
        "browser_version": version.get("Browser") if cdp_for_profile and version else None,
        "user_agent": version.get("User-Agent") if cdp_for_profile and version else None,
        "target_count": len(targets),
        "page_target_count": sum(1 for t in targets if t.get("type") == "page"),
        "profile_dir": abs_profile_dir,
        "profile_exists": os.path.isdir(abs_profile_dir),
        "state_file": state_path,
        "state_file_exists": os.path.isfile(state_path),
    }


def start_attached_chrome(
    profile_dir: str | os.PathLike[str] = DEFAULT_PROFILE_DIR,
    port: int = DEFAULT_CDP_PORT,
    minimized: bool = False,
    wait_timeout_s: float = 20.0,
) -> dict[str, Any]:
    """Start detached system Google Chrome with CDP attached to ``profile_dir``."""
    abs_profile_dir = _normalize_dir(profile_dir)
    port = _parse_port(str(port), DEFAULT_CDP_PORT)

    if not os.path.isdir(abs_profile_dir):
        raise FileNotFoundError(f"Chrome profile directory does not exist: {abs_profile_dir}")
    local_state_path = os.path.join(abs_profile_dir, "Local State")
    if not os.path.isfile(local_state_path):
        raise FileNotFoundError(
            f"Chrome profile is missing 'Local State': {local_state_path}"
        )

    chrome_exe = resolve_chrome_executable()
    state_path = cdp_state_path(abs_profile_dir)
    state = _read_json_dict(state_path)
    main_procs, all_procs = _find_chrome_processes_for_profile(abs_profile_dir)
    existing_version = query_cdp_version(DEFAULT_CDP_HOST, port)

    if existing_version is not None:
        if _cdp_belongs_to_profile(port, main_procs, all_procs, state):
            pid = _select_primary_pid(main_procs, all_procs, state)
            if not os.path.isfile(state_path):
                _write_cdp_state(
                    profile_dir=abs_profile_dir,
                    port=port,
                    pid=pid,
                    chrome_exe=chrome_exe,
                    version=existing_version,
                    minimized=minimized,
                )
            targets = query_cdp_targets(DEFAULT_CDP_HOST, port)
            return {
                "status": "already_running",
                "cdp_url": f"http://{DEFAULT_CDP_HOST}:{port}",
                "host": DEFAULT_CDP_HOST,
                "port": port,
                "pid": pid,
                "browser": existing_version.get("Browser"),
                "browser_version": existing_version.get("Browser"),
                "target_count": len(targets),
                "profile_dir": abs_profile_dir,
                "state_file": state_path,
                "chrome_exe": chrome_exe,
            }
        raise RuntimeError(
            f"CDP port {port} on {DEFAULT_CDP_HOST} is already occupied by a different "
            f"Chrome profile or application (expected profile: {abs_profile_dir})."
        )

    if _is_tcp_port_open(DEFAULT_CDP_HOST, port):
        raise RuntimeError(
            f"Port {port} on {DEFAULT_CDP_HOST} is already in use by another process."
        )

    if all_procs:
        running_pids = [int(p["pid"]) for p in all_procs]
        raise RuntimeError(
            f"Chrome is already running on profile {abs_profile_dir} without CDP on port "
            f"{port} (PIDs: {running_pids}). Stop it before starting attached CDP."
        )

    sanitize_chrome_exit_state(abs_profile_dir)

    args = [
        chrome_exe,
        f"--user-data-dir={abs_profile_dir}",
        f"--remote-debugging-address={DEFAULT_CDP_HOST}",
        f"--remote-debugging-port={port}",
        *_CHROME_LAUNCH_FLAGS,
    ]
    if minimized:
        args.append("--start-minimized")
    args.append("about:blank")

    creationflags = 0
    if sys.platform == "win32":
        creationflags = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )

    proc = subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=creationflags,
    )

    deadline = time.monotonic() + float(wait_timeout_s)
    version: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        version = query_cdp_version(DEFAULT_CDP_HOST, port, timeout_s=1.0)
        if version is not None:
            break
        if proc.poll() is not None:
            _, live_after_exit = _find_chrome_processes_for_profile(abs_profile_dir)
            if not live_after_exit:
                raise RuntimeError(
                    f"Chrome exited early (code {proc.returncode}) before CDP became ready "
                    f"on {DEFAULT_CDP_HOST}:{port}."
                )
        time.sleep(0.25)

    if version is None:
        if proc.poll() is None:
            _kill_pid_tree(proc.pid)
        raise RuntimeError(
            f"Timed out waiting {wait_timeout_s:.1f}s for Chrome CDP on "
            f"{DEFAULT_CDP_HOST}:{port} (profile: {abs_profile_dir})."
        )

    main_procs, all_procs = _find_chrome_processes_for_profile(abs_profile_dir)
    pid = _select_primary_pid(main_procs, all_procs) or (proc.pid if proc.poll() is None else None)
    _write_cdp_state(
        profile_dir=abs_profile_dir,
        port=port,
        pid=pid,
        chrome_exe=chrome_exe,
        version=version,
        minimized=minimized,
    )
    targets = query_cdp_targets(DEFAULT_CDP_HOST, port)
    return {
        "status": "started",
        "cdp_url": f"http://{DEFAULT_CDP_HOST}:{port}",
        "host": DEFAULT_CDP_HOST,
        "port": port,
        "pid": pid,
        "browser": version.get("Browser"),
        "browser_version": version.get("Browser"),
        "target_count": len(targets),
        "profile_dir": abs_profile_dir,
        "state_file": state_path,
        "chrome_exe": chrome_exe,
    }


def stop_attached_chrome(
    profile_dir: str | os.PathLike[str] = DEFAULT_PROFILE_DIR,
    port: int = DEFAULT_CDP_PORT,
) -> dict[str, Any]:
    """Stop ONLY Chrome processes bound to ``profile_dir`` and remove ``.cdp.json``."""
    abs_profile_dir = _normalize_dir(profile_dir)
    port = int(port)
    state_path = cdp_state_path(abs_profile_dir)

    main_procs, all_procs = _find_chrome_processes_for_profile(abs_profile_dir)
    killed_pids: list[int] = []

    for proc in main_procs:
        pid = int(proc["pid"])
        _kill_pid_tree(pid)
        killed_pids.append(pid)

    # Clean up any leftover processes still matching this exact user-data-dir.
    _, remaining_procs = _find_chrome_processes_for_profile(abs_profile_dir)
    for proc in remaining_procs:
        pid = int(proc["pid"])
        _kill_pid_tree(pid)
        if pid not in killed_pids:
            killed_pids.append(pid)

    if killed_pids:
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            _, still_alive = _find_chrome_processes_for_profile(abs_profile_dir)
            if not still_alive:
                break
            time.sleep(0.15)

    sanitize_chrome_exit_state(abs_profile_dir)

    state_removed = False
    if os.path.isfile(state_path):
        try:
            os.unlink(state_path)
            state_removed = True
        except OSError:
            pass

    return {
        "status": "stopped" if killed_pids else "not_running",
        "profile_dir": abs_profile_dir,
        "port": port,
        "killed_pids": killed_pids,
        "cdp_state_removed": state_removed,
        "state_file": state_path,
    }


def ensure_attached_cdp(
    profile_dir: str | os.PathLike[str] = DEFAULT_PROFILE_DIR,
    port: int = DEFAULT_CDP_PORT,
    auto_start: bool = True,
    minimized: bool = True,
) -> str:
    """Return ``http://127.0.0.1:<port>`` for ``profile_dir``, auto-starting Chrome if needed."""
    abs_profile_dir = _normalize_dir(profile_dir)
    port = _parse_port(str(port), DEFAULT_CDP_PORT)
    current = status_attached_chrome(abs_profile_dir, port=port)

    if current["status"] == "running" and current["cdp_ready"]:
        return f"http://{DEFAULT_CDP_HOST}:{port}"

    if current["status"] == "port_occupied_by_other":
        raise RuntimeError(
            f"CDP port {port} on {DEFAULT_CDP_HOST} is occupied by a different Chrome "
            f"profile or application (expected profile: {abs_profile_dir})."
        )

    if current["status"] == "running_without_cdp":
        raise RuntimeError(
            f"Chrome is already running on profile {abs_profile_dir} without CDP on port "
            f"{port} (PIDs: {current['pids']}). Stop it first before attaching."
        )

    if not auto_start:
        raise RuntimeError(
            f"Attached Chrome CDP is not running for {abs_profile_dir} on "
            f"{DEFAULT_CDP_HOST}:{port} and auto_start=False."
        )

    start_attached_chrome(
        profile_dir=abs_profile_dir,
        port=port,
        minimized=minimized,
    )
    return f"http://{DEFAULT_CDP_HOST}:{port}"


def _resolve_auth_targets(
    targets: Sequence[str] | Mapping[str, str] | str | None,
) -> list[tuple[str, str]]:
    if targets is None:
        return list(DEFAULT_AUTH_TARGETS.items())

    if isinstance(targets, Mapping):
        resolved = [(str(k).strip(), str(v).strip()) for k, v in targets.items() if str(k).strip()]
        if not resolved:
            raise ValueError("targets mapping cannot be empty.")
        return resolved

    raw_items: list[str] = []
    items_iter = [targets] if isinstance(targets, str) else targets
    for chunk in items_iter:
        for part in str(chunk).split(","):
            cleaned = part.strip()
            if cleaned:
                raw_items.append(cleaned)
    if not raw_items:
        raise ValueError("At least one target must be specified.")

    resolved_list: list[tuple[str, str]] = []
    for item in raw_items:
        lower = item.lower()
        if lower in DEFAULT_AUTH_TARGETS:
            resolved_list.append((lower, DEFAULT_AUTH_TARGETS[lower]))
        elif lower.startswith(("http://", "https://")):
            resolved_list.append((item, item))
        else:
            known = ", ".join(DEFAULT_AUTH_TARGETS.keys())
            raise ValueError(f"Unknown auth target '{item}'. Expected one of: {known} or a URL.")
    return resolved_list


_DOM_SIGNALS_JS = """() => {
  const isVis = (el) => {
    if (!el || !el.getBoundingClientRect) return false;
    const rect = el.getBoundingClientRect();
    const style = window.getComputedStyle(el);
    return style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0'
      && (rect.width > 0 || rect.height > 0);
  };
  const anyVis = (sel) => Array.from(document.querySelectorAll(sel)).some(isVis);
  const bodyText = document.body ? (document.body.innerText || '').slice(0, 6000) : '';
  return {
    hasPasswordInput: anyVis("input[type='password']"),
    hasEmailInput: anyVis("input[type='email'], input[name='identifier']"),
    hasCaptchaWidget: anyVis("iframe[src*='recaptcha'], iframe[src*='hcaptcha'], iframe[src*='turnstile'], iframe[src*='arkose'], #cf-challenge-running, .cf-turnstile"),
    hasYoutubeSurface: anyVis("ytcp-app, ytcp-uploads-dialog, ytcp-video-upload-dialog, #create-icon, #upload-icon, ytcp-entity-page"),
    hasChatgptProfile: anyVis("[data-testid='profile-button'], [data-testid='accounts-profile-button'], nav[aria-label*='Chat history']"),
    hasChatgptLoginBtn: anyVis("[data-testid='login-button'], a[href*='/auth/login'], button[data-testid='signup-button']")
      || Array.from(document.querySelectorAll('button, a')).some((el) => isVis(el) && /^(log in|sign in|đăng nhập)$/i.test((el.textContent || '').trim())),
    hasFacebookNav: anyVis("[role='navigation'], [aria-label='Facebook']"),
    hasFacebookLoginForm: anyVis("input[name='email'], input[name='pass'], button[name='login'], [data-testid='royal_login_button']"),
    hasGoogleAccountSurface: anyVis("a[href*='personal-info'], a[href*='security'], a[aria-label*='Google Account'], a[aria-label*='Tài khoản Google']"),
    hasGoogleSignInCta: anyVis("a[href*='accounts.google.com/ServiceLogin'], a[href*='accounts.google.com/v3/signin']"),
    hasGeminiComposer: anyVis("rich-textarea .ql-editor[contenteditable='true'], div[data-test-id='prompt-input'][role='textbox'], [data-test-id='prompt-input'][contenteditable='true'], div.ql-editor[role='textbox'], div[contenteditable='true'][role='textbox'], rich-textarea div[contenteditable='true']"),
    hasGeminiAccount: anyVis("a[aria-label*='Google Account' i], button[aria-label*='Google Account' i], a[aria-label*='Tài khoản Google' i], button[aria-label*='Tài khoản Google' i], a[href*='accounts.google.com/SignOutOptions'], a[href*='accounts.google.com/ManageAccount'], [data-ogpc] button, [data-ogpc] a, header img[src*='googleusercontent.com'], img[alt*='profile picture' i], img[alt*='ảnh đại diện' i]"),
    hasGeminiLoginCta: anyVis("a[aria-label='Sign in'], button[aria-label='Sign in'], a[aria-label='Đăng nhập'], button[aria-label='Đăng nhập'], a[href*='accounts.google.com/ServiceLogin'], a[href*='accounts.google.com/InteractiveLogin'], a[href*='accounts.google.com/v3/signin'], a[href*='accounts.google.com/AccountChooser']")
      || Array.from(document.querySelectorAll('button, a')).some((el) => isVis(el) && /^(sign in|đăng nhập)$/i.test((el.textContent || '').trim())),
    hasGeminiExpiredSession: Array.from(document.querySelectorAll("[role='dialog']")).some((el) => isVis(el) && /session expired|phiên đã hết hạn/i.test((el.innerText || el.textContent || ''))),
    bodyText
  };
}"""


def _classify_auth_page(
    name: str,
    final_url: str,
    title: str,
    signals: Mapping[str, Any],
) -> tuple[str, str]:
    lower_url = final_url.lower()
    body_text = str(signals.get("bodyText") or "")

    if (
        lower_url.startswith(("chrome-error://", "about:neterror"))
        or "chromewebdata" in lower_url
    ):
        return "error", f"Browser failed to load page ({final_url})."

    if signals.get("hasCaptchaWidget") or _CHALLENGE_URL_RE.search(final_url):
        return "challenge", f"Challenge or captcha detected at {final_url}."

    if _GOOGLE_2FA_CHALLENGE_RE.search(final_url):
        return "challenge", f"Google 2FA or verification challenge at {final_url}."

    if _GOOGLE_LOGIN_URL_RE.search(final_url):
        return "needs_login", "Redirected to Google sign-in."

    if _OPENAI_LOGIN_URL_RE.search(final_url):
        return "needs_login", "Redirected to OpenAI login."

    if _FACEBOOK_LOGIN_URL_RE.search(final_url):
        return "needs_login", "Redirected to Facebook login."

    if signals.get("hasPasswordInput"):
        return "needs_login", "Password field is visible."

    if _CHALLENGE_TEXT_RE.search(body_text):
        return "challenge", "Verification or anti-bot challenge prompt detected."

    if name == "youtube":
        if signals.get("hasYoutubeSurface") or "studio.youtube.com/channel/" in lower_url:
            return "ready", "YouTube Studio session is authenticated."
        if "studio.youtube.com" in lower_url and not signals.get("hasGoogleSignInCta"):
            return "ready", "YouTube Studio loaded without login redirect."
        return "needs_login", f"YouTube Studio did not expose an authenticated surface ({final_url})."

    if name == "google":
        if signals.get("hasGoogleAccountSurface") and not signals.get("hasGoogleSignInCta"):
            return "ready", "Google Account session is authenticated."
        if "/intro" in lower_url or signals.get("hasGoogleSignInCta") or _GOOGLE_INTRO_TEXT_RE.search(body_text):
            return "needs_login", "Google Account landing page requires sign-in."
        if "myaccount.google.com" in lower_url:
            return "ready", "Google Account page loaded."
        return "needs_login", f"Unexpected Google Account URL ({final_url})."

    if name == "chatgpt":
        if "just a moment" in title.lower():
            return "challenge", "Cloudflare interstitial detected."
        if signals.get("hasChatgptProfile") and not signals.get("hasChatgptLoginBtn"):
            return "ready", "ChatGPT session is authenticated."
        if signals.get("hasChatgptLoginBtn"):
            return "needs_login", "ChatGPT shows Log in / Sign up CTA."
        if "chatgpt.com" in lower_url and not signals.get("hasEmailInput"):
            return "ready", "ChatGPT loaded without login gate."
        return "needs_login", f"ChatGPT requires authentication ({final_url})."

    if name == "facebook":
        if signals.get("hasFacebookLoginForm") or _META_LOGIN_TEXT_RE.search(body_text):
            return "needs_login", "Facebook shows login form or session-expired prompt."
        if signals.get("hasFacebookNav") and "facebook.com" in lower_url:
            return "ready", "Facebook session is authenticated."
        if "facebook.com" in lower_url:
            return "ready", "Facebook loaded without login gate."
        return "needs_login", f"Unexpected Facebook URL ({final_url})."

    if name == "gemini":
        lower_body = body_text.lower()
        if "myaccount.google.com/restrictions" in lower_url or (
            ("review service restriction" in lower_body and "entire service unavailable" in lower_body)
            or ("xem hạn chế về dịch vụ" in lower_body and "toàn bộ dịch vụ không hoạt động" in lower_body)
        ):
            return "challenge", "Google restricted Gemini service access on this account."
        if re.search(
            r"unusual traffic|tôi không phải là người máy|lưu lượng truy cập bất thường|recaptcha",
            body_text,
            re.IGNORECASE,
        ):
            return "challenge", "Gemini verification or anti-bot challenge detected."
        if signals.get("hasGeminiExpiredSession"):
            return "needs_login", "Gemini session has expired."
        if signals.get("hasGeminiLoginCta") and not signals.get("hasGeminiAccount"):
            return "needs_login", "Gemini shows Sign in CTA without an authenticated Google account."
        if signals.get("hasGeminiComposer") and signals.get("hasGeminiAccount"):
            return "ready", "Gemini workspace and authenticated Google account are ready."
        if signals.get("hasGeminiComposer") and not signals.get("hasGeminiLoginCta"):
            return "ready", "Gemini composer loaded without login gate."
        if signals.get("hasGeminiAccount") and "gemini.google.com" in lower_url:
            return "ready", "Gemini authenticated Google session loaded."
        if "sign in to try tools" in lower_body:
            return "needs_login", "Gemini requires sign-in ('Sign in to try tools')."
        return "needs_login", f"Gemini did not expose an authenticated workspace ({final_url})."

    return "ready", f"Loaded {final_url}."


async def _check_single_auth_target(
    context: Any,
    name: str,
    target_url: str,
    screenshot_dir: str | None,
    timeout_ms: int = 25_000,
) -> tuple[str, dict[str, Any]]:
    started = time.perf_counter()
    page = await context.new_page()
    final_url = target_url
    title = ""
    screenshot_path: str | None = None

    try:
        await page.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)
        try:
            await page.wait_for_load_state("networkidle", timeout=3_000)
        except Exception:
            pass
        await page.wait_for_timeout(800)

        final_url = page.url or target_url
        try:
            title = await page.title()
        except Exception:
            title = ""

        try:
            signals = await page.evaluate(_DOM_SIGNALS_JS)
        except Exception:
            signals = {}

        status, detail = _classify_auth_page(name, final_url, title, signals)

        if screenshot_dir:
            os.makedirs(screenshot_dir, exist_ok=True)
            safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", name)
            shot_file = os.path.join(os.path.abspath(screenshot_dir), f"{safe_name}.png")
            try:
                await page.screenshot(path=shot_file, full_page=False)
                screenshot_path = shot_file
            except Exception:
                screenshot_path = None

        entry: dict[str, Any] = {
            "status": status,
            "target_url": target_url,
            "final_url": final_url,
            "title": title,
            "detail": detail,
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
        }
        if screenshot_path:
            entry["screenshot_path"] = screenshot_path
        return name, entry
    except Exception as exc:
        try:
            final_url = page.url or final_url
        except Exception:
            pass
        return name, {
            "status": "error",
            "target_url": target_url,
            "final_url": final_url,
            "title": title,
            "detail": f"{type(exc).__name__}: {exc}",
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
        }
    finally:
        # Close ONLY the temporary tab we opened; never call context.close().
        try:
            await page.close()
        except Exception:
            pass


async def check_auth_parallel_async(
    profile_dir: str | os.PathLike[str] = DEFAULT_PROFILE_DIR,
    targets: Sequence[str] | Mapping[str, str] | str | None = None,
    port: int = DEFAULT_CDP_PORT,
    screenshot_dir: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Attach over CDP and concurrently check authentication across target platforms."""
    from playwright.async_api import async_playwright

    abs_profile_dir = _normalize_dir(profile_dir)
    port = _parse_port(str(port), DEFAULT_CDP_PORT)
    target_pairs = _resolve_auth_targets(targets)
    shot_dir = _normalize_dir(screenshot_dir) if screenshot_dir else None

    cdp_url = ensure_attached_cdp(
        profile_dir=abs_profile_dir,
        port=port,
        auto_start=True,
        minimized=True,
    )

    started = time.perf_counter()
    results: dict[str, dict[str, Any]] = {}

    async with async_playwright() as playwright:
        browser = await playwright.chromium.connect_over_cdp(
            cdp_url,
            timeout=30_000,
            is_local=True,
        )
        try:
            contexts = browser.contexts
            if not contexts:
                raise RuntimeError(
                    f"Attached Chrome at {cdp_url} exposed no default persistent context."
                )
            context = contexts[0]
            checked = await asyncio.gather(
                *(
                    _check_single_auth_target(context, name, url, shot_dir)
                    for name, url in target_pairs
                )
            )
            for name, payload in checked:
                results[name] = payload
        finally:
            try:
                await browser.close()
            except Exception:
                pass

    return {
        "profile_dir": abs_profile_dir,
        "port": port,
        "cdp_url": cdp_url,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "all_ready": bool(results) and all(item["status"] == "ready" for item in results.values()),
        "results": results,
    }


def check_auth_parallel(
    profile_dir: str | os.PathLike[str] = DEFAULT_PROFILE_DIR,
    targets: Sequence[str] | Mapping[str, str] | str | None = None,
    port: int = DEFAULT_CDP_PORT,
    screenshot_dir: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Synchronously run ``check_auth_parallel_async`` to verify platform logins concurrently."""
    coro = check_auth_parallel_async(
        profile_dir=profile_dir,
        targets=targets,
        port=port,
        screenshot_dir=screenshot_dir,
    )
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--profile",
        default=DEFAULT_PROFILE_DIR,
        help=f"Chrome user-data-dir path (default: {DEFAULT_PROFILE_DIR})",
    )
    common.add_argument(
        "--port",
        type=int,
        default=DEFAULT_CDP_PORT,
        help=f"Local CDP port on {DEFAULT_CDP_HOST} (default: {DEFAULT_CDP_PORT})",
    )

    parser = argparse.ArgumentParser(
        prog="browser_session",
        description="Manage Papercraft attached Chrome CDP session and run parallel auth checks.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    start_p = subparsers.add_parser("start", parents=[common], help="Start attached Chrome with CDP.")
    start_p.add_argument("--minimized", action="store_true", help="Launch Chrome window minimized.")
    start_p.add_argument(
        "--wait-timeout",
        type=float,
        default=20.0,
        help="Seconds to wait for /json/version readiness (default: 20.0).",
    )

    subparsers.add_parser("status", parents=[common], help="Inspect attached Chrome CDP status.")
    subparsers.add_parser("stop", parents=[common], help="Stop Chrome bound to this profile.")

    auth_p = subparsers.add_parser(
        "check-auth",
        parents=[common],
        help="Open tabs concurrently via CDP and verify login readiness.",
    )
    auth_p.add_argument(
        "--targets",
        nargs="+",
        default=None,
        help="Targets to check (youtube, google, chatgpt, facebook, gemini, or URLs). Default: all.",
    )
    auth_p.add_argument(
        "--screenshot-dir",
        default=None,
        help="Optional directory to save per-target verification screenshots.",
    )
    auth_p.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 2 if any target is not 'ready'.",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint printing JSON output for start/status/stop/check-auth."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "start":
            result = start_attached_chrome(
                profile_dir=args.profile,
                port=args.port,
                minimized=args.minimized,
                wait_timeout_s=args.wait_timeout,
            )
            exit_code = 0
        elif args.command == "status":
            result = status_attached_chrome(profile_dir=args.profile, port=args.port)
            exit_code = 0
        elif args.command == "stop":
            result = stop_attached_chrome(profile_dir=args.profile, port=args.port)
            exit_code = 0
        elif args.command == "check-auth":
            result = check_auth_parallel(
                profile_dir=args.profile,
                targets=args.targets,
                port=args.port,
                screenshot_dir=args.screenshot_dir,
            )
            exit_code = 2 if (args.strict and not result.get("all_ready")) else 0
        else:
            parser.error(f"Unsupported command: {args.command}")
            return 2
    except Exception as exc:
        error_payload = {
            "error": str(exc),
            "type": type(exc).__name__,
            "command": args.command,
        }
        print(json.dumps(error_payload, indent=2, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
