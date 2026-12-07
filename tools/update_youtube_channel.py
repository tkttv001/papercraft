"""YouTube Studio channel rebranding & settings updater over attached Chrome CDP.

Supports both direct execution (``python tools/update_youtube_channel.py``) and
module execution (``python -m tools.update_youtube_channel``), attaching via
``tools.browser_session.ensure_attached_cdp``.

Enforces a hard channel guard so the primary personal channel
(``UCwkuMguQsV0_FhpDhSBhiIw``) can never be mutated.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable, Sequence, TypeVar

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import browser_session  # noqa: E402
from tools.browser_session import DEFAULT_CDP_PORT  # noqa: E402

DEFAULT_PROFILE = "life"
DEFAULT_FORBIDDEN_CHANNEL_IDS: tuple[str, ...] = ("UCwkuMguQsV0_FhpDhSBhiIw",)
DEBUG_DIR = REPO_ROOT / ".upload-debug" / "channel-rebrand"

CHANNEL_SWITCHER_URL = "https://www.youtube.com/channel_switcher"
YOUTUBE_STUDIO_HOME_URL = "https://studio.youtube.com/"

T = TypeVar("T")


class NonRetryableChannelError(RuntimeError):
    """Error that should fail fast without retrying UI actions."""


class LoginRequiredError(NonRetryableChannelError):
    """Raised when the Chrome profile requires login or password re-entry."""


class ChallengeBlockedError(NonRetryableChannelError):
    """Raised when Google/YouTube presents a 2FA, identity, or CAPTCHA challenge."""


class ChannelGuardError(NonRetryableChannelError):
    """Raised when the active YouTube channel fails safety verification."""


@dataclass
class ChannelProfile:
    """Validated channel rebrand configuration loaded from JSON."""

    config_path: Path
    target_channel_name: str
    target_handle_hint: str
    forbidden_channel_ids: list[str]
    new_name: str
    handle_candidates: list[str]
    description: str
    country: str
    country_vi: str
    keywords: str
    video_language: str
    video_language_vi: str
    title_language: str
    title_language_vi: str
    category: str
    category_vi: str
    not_for_kids: bool
    avatar_path: Path | None
    banner_path: Path | None


def _log(msg: str) -> None:
    print(f"[update_youtube_channel] {msg}", file=sys.stderr, flush=True)


def normalize_handle(raw_handle: str) -> str:
    """Normalize a YouTube handle so it starts with a single ``@``."""
    cleaned = str(raw_handle or "").strip().lstrip("@").strip()
    if not cleaned:
        raise ValueError(f"YouTube handle cannot be empty: {raw_handle!r}")
    if any(ch.isspace() for ch in cleaned):
        raise ValueError(f"YouTube handle cannot contain whitespace: {raw_handle!r}")
    return f"@{cleaned}"


def normalize_handle_candidates(raw_candidates: Sequence[str]) -> list[str]:
    """Normalize and deduplicate handle candidates while preserving order."""
    seen: set[str] = set()
    normalized: list[str] = []
    for item in raw_candidates:
        text = str(item or "").strip()
        if not text:
            continue
        handle = normalize_handle(text)
        key = handle.casefold()
        if key not in seen:
            seen.add(key)
            normalized.append(handle)
    return normalized


def parse_keywords_list(raw_keywords: str) -> list[str]:
    """Split comma-separated keywords into deduplicated chip items preserving order."""
    seen: set[str] = set()
    items: list[str] = []
    for part in str(raw_keywords or "").split(","):
        cleaned = re.sub(r"\s+", " ", part.strip())
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key not in seen:
            seen.add(key)
            items.append(cleaned)
    return items


def match_option_label(available_labels: Sequence[str], targets: Sequence[str]) -> str | None:
    """Find best matching dropdown item among bilingual target labels."""
    clean_targets = [re.sub(r"\s+", " ", t.strip()) for t in targets if t and t.strip()]
    if not clean_targets:
        return None
    norm_available = [(lbl, re.sub(r"\s+", " ", lbl.strip())) for lbl in available_labels if lbl and lbl.strip()]

    # Exact case-insensitive match first
    for tgt in clean_targets:
        tgt_cf = tgt.casefold()
        for raw, norm in norm_available:
            if norm.casefold() == tgt_cf:
                return raw

    return None


def _require_non_empty_str(data: dict[str, Any], key: str, config_path: Path) -> str:
    val = data.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"Missing or empty required string field '{key}' in {config_path}")
    return val.strip()


def _resolve_asset_path(
    base_dir: Path,
    raw_path: Any,
    label: str,
    *,
    require_exists: bool,
) -> Path | None:
    if raw_path is None or (isinstance(raw_path, str) and not raw_path.strip()):
        if require_exists:
            raise ValueError(f"Missing required asset path '{label}' in channel profile.")
        return None
    candidate = Path(str(raw_path).strip()).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (base_dir / candidate).resolve()
    if require_exists:
        if not resolved.is_file():
            raise FileNotFoundError(f"Channel {label} file not found: {resolved}")
        if resolved.stat().st_size <= 0:
            raise ValueError(f"Channel {label} file is empty (0 bytes): {resolved}")
    return resolved


def load_channel_profile(
    config_path: str | Path,
    *,
    require_assets: bool = True,
) -> ChannelProfile:
    """Load and validate ``channel-profile.json``."""
    cfg = Path(config_path).expanduser().resolve()
    if not cfg.is_file():
        raise FileNotFoundError(f"Channel profile config not found: {cfg}")
    raw = json.loads(cfg.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError(f"Channel profile JSON must be an object: {cfg}")

    target_channel_name = _require_non_empty_str(raw, "target_channel_name", cfg)
    new_name = _require_non_empty_str(raw, "new_name", cfg)
    target_handle_hint_raw = str(raw.get("target_handle_hint") or "").strip()
    target_handle_hint = normalize_handle(target_handle_hint_raw) if target_handle_hint_raw else ""

    forbidden_raw = raw.get("forbidden_channel_ids")
    if forbidden_raw is None:
        forbidden_ids = list(DEFAULT_FORBIDDEN_CHANNEL_IDS)
    elif isinstance(forbidden_raw, list):
        forbidden_ids = [str(x).strip() for x in forbidden_raw if str(x).strip()]
    else:
        raise ValueError(f"'forbidden_channel_ids' must be a list in {cfg}")

    raw_candidates = raw.get("handle_candidates")
    if not isinstance(raw_candidates, list) or not raw_candidates:
        raise ValueError(f"'handle_candidates' must be a non-empty list in {cfg}")
    handle_candidates = normalize_handle_candidates([str(x) for x in raw_candidates])
    if not handle_candidates:
        raise ValueError(f"'handle_candidates' produced no valid handles in {cfg}")

    description = str(raw.get("description") or "").strip()
    country = str(raw.get("country") or "United States").strip()
    country_vi = str(raw.get("country_vi") or "Hoa Kỳ").strip()
    keywords = str(raw.get("keywords") or "").strip()
    video_language = str(raw.get("video_language") or "English (United States)").strip()
    video_language_vi = str(raw.get("video_language_vi") or "Tiếng Anh (Hoa Kỳ)").strip()
    title_language = str(raw.get("title_language") or video_language).strip()
    title_language_vi = str(raw.get("title_language_vi") or video_language_vi).strip()
    category = str(raw.get("category") or "Education").strip()
    category_vi = str(raw.get("category_vi") or "Giáo dục").strip()
    not_for_kids = bool(raw.get("not_for_kids", True))

    avatar_path = _resolve_asset_path(
        cfg.parent,
        raw.get("avatar_path"),
        "avatar_path",
        require_exists=require_assets,
    )
    banner_path = _resolve_asset_path(
        cfg.parent,
        raw.get("banner_path"),
        "banner_path",
        require_exists=require_assets,
    )

    return ChannelProfile(
        config_path=cfg,
        target_channel_name=target_channel_name,
        target_handle_hint=target_handle_hint,
        forbidden_channel_ids=forbidden_ids,
        new_name=new_name,
        handle_candidates=handle_candidates,
        description=description,
        country=country,
        country_vi=country_vi,
        keywords=keywords,
        video_language=video_language,
        video_language_vi=video_language_vi,
        title_language=title_language,
        title_language_vi=title_language_vi,
        category=category,
        category_vi=category_vi,
        not_for_kids=not_for_kids,
        avatar_path=avatar_path,
        banner_path=banner_path,
    )


def verify_channel_guard(
    *,
    active_channel_id: str | None,
    active_channel_name: str | None,
    profile: ChannelProfile,
) -> None:
    """Hard safety guard refusing any mutation on forbidden or unexpected channels."""
    cid = (active_channel_id or "").strip()
    if not cid:
        raise ChannelGuardError(
            "Channel Guard BLOCKED: active YouTube Studio channel_id could not be determined."
        )

    forbidden = {x.strip() for x in profile.forbidden_channel_ids if x.strip()}
    forbidden.update(DEFAULT_FORBIDDEN_CHANNEL_IDS)
    if cid in forbidden:
        raise ChannelGuardError(
            f"Channel Guard BLOCKED: active channel_id {cid!r} is in forbidden_channel_ids "
            f"{sorted(forbidden)!r}. Refusing to modify personal channel!"
        )

    norm_name = re.sub(r"\s+", " ", (active_channel_name or "").strip()).casefold()
    allowed_names = {
        re.sub(r"\s+", " ", candidate.strip()).casefold()
        for candidate in (profile.target_channel_name, profile.new_name)
        if candidate and candidate.strip()
    }
    if not norm_name or norm_name not in allowed_names:
        raise ChannelGuardError(
            f"Channel Guard BLOCKED: active channel name {active_channel_name!r} "
            f"(channel_id={cid!r}) does not match target_channel_name={profile.target_channel_name!r} "
            f"or new_name={profile.new_name!r}."
        )


def _safe_page_url(page: Any) -> str:
    try:
        return str(page.url or "")
    except Exception:
        return ""


def save_debug_screenshot(
    page: Any,
    step_name: str,
    debug_dir: Path = DEBUG_DIR,
    *,
    exact_name: bool = False,
) -> Path | None:
    """Capture a diagnostic PNG inside ``.upload-debug/channel-rebrand``."""
    try:
        resolved = debug_dir.resolve()
        if ".profiles" in resolved.parts:
            resolved = DEBUG_DIR.resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"[^a-zA-Z0-9._-]+", "-", step_name).strip("-") or "error"
        if exact_name:
            filename = stem if stem.endswith(".png") else f"{stem}.png"
        else:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            filename = f"{stamp}-{stem}.png"
        path = resolved / filename
        page.screenshot(path=str(path), timeout=5_000)
        return path
    except Exception:
        return None


def retry_ui_step(
    page: Any,
    step_name: str,
    action: Callable[[], T],
    attempts: int = 3,
    delay_s: float = 1.5,
    debug_dir: Path = DEBUG_DIR,
) -> T:
    """Retry a Studio UI step, failing fast on non-retryable guards/challenges."""
    last_error: Exception | None = None
    for attempt in range(1, max(1, attempts) + 1):
        try:
            return action()
        except (NonRetryableChannelError, ValueError, FileNotFoundError):
            save_debug_screenshot(page, f"{step_name}-fatal", debug_dir)
            raise
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            _log(f"step '{step_name}' attempt {attempt}/{attempts} failed: {exc}")
            if attempt < attempts:
                time.sleep(delay_s)

    shot = save_debug_screenshot(page, step_name, debug_dir)
    shot_note = f" (screenshot: {shot})" if shot else ""
    url = _safe_page_url(page)
    raise RuntimeError(
        f"YouTube channel step '{step_name}' failed after {attempts} attempts at {url}{shot_note}: {last_error}"
    ) from last_error


def _is_visible_locator(locator: Any, timeout_ms: int = 400) -> bool:
    try:
        return bool(locator.is_visible(timeout=timeout_ms))
    except Exception:
        return False


def _click_first_visible(locators: list[Any], timeout_ms: int = 3_000) -> bool:
    for loc in locators:
        if not _is_visible_locator(loc, timeout_ms=400):
            continue
        try:
            loc.scroll_into_view_if_needed(timeout=1_500)
        except Exception:
            pass
        try:
            loc.click(timeout=timeout_ms)
            return True
        except Exception:
            try:
                loc.click(timeout=timeout_ms, force=True)
                return True
            except Exception:
                continue
    return False


def _detect_profile_blocker(page: Any) -> tuple[str, str]:
    """Return ``("needs_login" | "challenge" | "error" | "ok", detail)``."""
    url = _safe_page_url(page)
    if url.startswith(("chrome-error://", "about:neterror")) or "chromewebdata" in url.lower():
        return ("error", f"Browser failed to load page: {url}")

    if re.search(
        r"captcha|challenge|checkpoint|arkoselabs|two_step_verification|"
        r"accounts\.google\.com/(?:v3/signin|signin/v2)/challenge/(?!pwd\b)",
        url,
        flags=re.IGNORECASE,
    ):
        return ("challenge", f"Security / 2FA challenge URL detected: {url}")

    if re.search(r"accounts\.google\.com|ServiceLogin|InteractiveLogin", url, flags=re.IGNORECASE):
        return ("needs_login", f"Redirected to Google login: {url}")

    if _is_visible_locator(page.locator("input[type='password']").first, timeout_ms=300):
        return ("needs_login", f"Password field visible at {url}")

    for widget_sel in (
        "iframe[src*='recaptcha']",
        "iframe[src*='hcaptcha']",
        "iframe[src*='turnstile']",
        "iframe[src*='arkose']",
        "#cf-challenge-running",
        ".cf-turnstile",
    ):
        if _is_visible_locator(page.locator(widget_sel).first, timeout_ms=200):
            return ("challenge", f"Captcha or challenge widget visible at {url}")

    return ("ok", "")


def _assert_no_blocker(page: Any, debug_dir: Path) -> None:
    kind, detail = _detect_profile_blocker(page)
    if kind == "needs_login":
        save_debug_screenshot(page, "needs-login", debug_dir)
        raise LoginRequiredError(detail)
    if kind == "challenge":
        save_debug_screenshot(page, "challenge", debug_dir)
        raise ChallengeBlockedError(detail)
    if kind == "error":
        raise RuntimeError(detail)


def _navigate_url(page: Any, url: str) -> None:
    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            return
        except Exception as exc:  # noqa: BLE001
            if "ERR_ABORTED" in str(exc):
                return
            last_err = exc
            if attempt < 3:
                time.sleep(1.5)
    raise RuntimeError(f"Failed navigating to {url}: {last_err}") from last_err


def _dismiss_unsupported_browser_banner(page: Any) -> bool:
    skip_re = re.compile(
        r"skip to youtube studio|continue to youtube studio|bỏ qua.*youtube studio|tiếp tục.*youtube studio",
        flags=re.IGNORECASE,
    )
    if _click_first_visible(
        [
            page.get_by_role("link", name=skip_re).first,
            page.get_by_role("button", name=skip_re).first,
            page.get_by_text(skip_re).first,
        ],
        timeout_ms=1_500,
    ):
        page.wait_for_timeout(800)
        return True
    return False


def _read_active_studio_identity(
    page: Any,
    timeout_s: float = 25.0,
    debug_dir: Path = DEBUG_DIR,
) -> tuple[str | None, str | None]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        _dismiss_unsupported_browser_banner(page)
        _assert_no_blocker(page, debug_dir)
        url = _safe_page_url(page)
        if "studio.youtube.com/channel/" in url:
            ident = page.evaluate(
                """() => {
                    const el = document.querySelector("#entity-name");
                    const name = el ? (el.innerText || "").replace(/\\s+/g, " ").trim() : "";
                    const ytcfgId = window.ytcfg && window.ytcfg.get ? window.ytcfg.get("CHANNEL_ID") : null;
                    return { name: name || null, ytcfgId: ytcfgId || null };
                }"""
            )
            m = re.search(r"/channel/([^/?#]+)", url)
            cid = (m.group(1) if m else None) or ident.get("ytcfgId")
            cname = ident.get("name")
            if cid and cname:
                return cid, cname
        page.wait_for_timeout(500)
    return None, None


def ensure_target_channel_active(
    page: Any,
    profile: ChannelProfile,
    *,
    debug_dir: Path = DEBUG_DIR,
) -> tuple[str, str]:
    """Open Studio, switch via ``channel_switcher`` if needed, and enforce channel guard."""
    _navigate_url(page, YOUTUBE_STUDIO_HOME_URL)
    cid, cname = _read_active_studio_identity(page, timeout_s=20.0, debug_dir=debug_dir)

    allowed = {
        re.sub(r"\s+", " ", n.strip()).casefold()
        for n in (profile.target_channel_name, profile.new_name)
        if n.strip()
    }
    norm_cname = re.sub(r"\s+", " ", (cname or "").strip()).casefold()
    forbidden = {x.strip() for x in profile.forbidden_channel_ids if x.strip()} | set(
        DEFAULT_FORBIDDEN_CHANNEL_IDS
    )

    if not cid or cid in forbidden or norm_cname not in allowed:
        _log(
            f"Active Studio channel is {cname!r} ({cid!r}); switching via {CHANNEL_SWITCHER_URL} ..."
        )
        _navigate_url(page, CHANNEL_SWITCHER_URL)
        try:
            page.wait_for_load_state("networkidle", timeout=8_000)
        except Exception:
            pass
        page.wait_for_timeout(1_200)
        _assert_no_blocker(page, debug_dir)

        target_pat = re.compile(
            "|".join(
                re.escape(x)
                for x in (
                    profile.target_channel_name,
                    profile.new_name,
                    profile.target_handle_hint,
                )
                if x
            ),
            flags=re.IGNORECASE,
        )
        clicked = _click_first_visible(
            [
                page.locator("ytd-account-item-renderer").filter(has_text=target_pat).first,
                page.locator("tp-yt-paper-item, a").filter(has_text=target_pat).first,
                page.get_by_text(target_pat).first,
            ],
            timeout_ms=8_000,
        )
        if not clicked:
            save_debug_screenshot(page, "channel-switcher-not-found", debug_dir)
            raise ChannelGuardError(
                f"Could not find target channel {profile.target_channel_name!r} "
                f"({profile.target_handle_hint}) on {CHANNEL_SWITCHER_URL}."
            )

        page.wait_for_timeout(2_500)
        try:
            page.wait_for_load_state("networkidle", timeout=8_000)
        except Exception:
            pass
        _assert_no_blocker(page, debug_dir)

        _navigate_url(page, YOUTUBE_STUDIO_HOME_URL)
        cid, cname = _read_active_studio_identity(page, timeout_s=25.0, debug_dir=debug_dir)

    verify_channel_guard(
        active_channel_id=cid,
        active_channel_name=cname,
        profile=profile,
    )
    assert cid is not None and cname is not None
    return cid, cname


def _assert_active_channel_still_safe(page: Any, profile: ChannelProfile) -> None:
    """Re-verify Studio URL/channel header before mutating UI controls."""
    url = _safe_page_url(page)
    m = re.search(r"/channel/([^/?#]+)", url)
    cid = m.group(1) if m else None
    cname = None
    try:
        cname = page.evaluate(
            """() => {
                const el = document.querySelector("#entity-name");
                return el ? (el.innerText || "").replace(/\\s+/g, " ").trim() : null;
            }"""
        )
    except Exception:
        pass
    verify_channel_guard(
        active_channel_id=cid,
        active_channel_name=cname,
        profile=profile,
    )


def _open_customization_profile_tab(page: Any, channel_id: str, debug_dir: Path) -> None:
    if "/editing/profile" not in _safe_page_url(page):
        clicked = _click_first_visible(
            [
                page.locator("#menu-item-7").first,
                page.locator("#menu-paper-icon-item-7").first,
                page.get_by_role(
                    "link", name=re.compile(r"^(customization|tuỳ chỉnh|tùy chỉnh)$", re.IGNORECASE)
                ).first,
            ],
            timeout_ms=6_000,
        )
        if not clicked:
            _navigate_url(page, f"https://studio.youtube.com/channel/{channel_id}/editing/profile")

    deadline = time.monotonic() + 25.0
    while time.monotonic() < deadline:
        _assert_no_blocker(page, debug_dir)
        if (
            page.locator("ytcp-channel-editing-channel-handle").count() > 0
            and page.locator("ytcp-button#publish-button").count() > 0
        ):
            # Ensure Hồ sơ / Profile tab is selected
            profile_tab = page.locator("tp-yt-paper-tab, [role='tab']").filter(
                has_text=re.compile(r"^(profile|hồ sơ)$", re.IGNORECASE)
            ).first
            if _is_visible_locator(profile_tab, timeout_ms=300):
                if profile_tab.get_attribute("aria-selected") != "true":
                    profile_tab.click(timeout=3_000)
                    page.wait_for_timeout(600)
            return
        page.wait_for_timeout(400)
    raise RuntimeError(f"Timed out waiting for Customization -> Profile tab at {_safe_page_url(page)}")


def _upload_profile_image_and_confirm_crop(
    page: Any,
    container_selector: str,
    image_path: Path,
    label: str,
    debug_dir: Path,
) -> None:
    """Attach banner or avatar file via its container input and confirm crop modal."""
    container = page.locator(container_selector).first
    if not _is_visible_locator(container, timeout_ms=4_000):
        raise RuntimeError(f"Profile image section '{container_selector}' not visible.")
    container.scroll_into_view_if_needed(timeout=2_000)

    file_input = container.locator("input#file-selector[type='file'], input[type='file']").first
    if file_input.count() > 0:
        file_input.set_input_files(str(image_path), timeout=15_000)
    else:
        btn = container.locator("#replace-button, #upload-button").first
        with page.expect_file_chooser(timeout=8_000) as fc_info:
            btn.click(timeout=5_000)
        fc_info.value.set_files(str(image_path))

    crop_dlg_selector = "tp-yt-paper-dialog:visible, ytcp-dialog:visible"
    done_re = re.compile(r"^(done|xong|save|lưu)$", re.IGNORECASE)

    # Wait for crop modal (or immediate error toast/dialog)
    deadline = time.monotonic() + 18.0
    crop_dlg = None
    while time.monotonic() < deadline:
        _assert_no_blocker(page, debug_dir)
        # Check error dialog/toast from bad dimensions or >6MB
        err_text = page.evaluate(
            """() => {
                const toast = document.querySelector("tp-yt-paper-toast[aria-hidden='false'], tp-yt-paper-toast.toast-open");
                if (toast && /lỗi|error|không thể|cannot|larger|nhỏ hơn|quá lớn|invalid/i.test(toast.innerText || "")) {
                    return toast.innerText.trim();
                }
                return null;
            }"""
        )
        if err_text:
            raise NonRetryableChannelError(f"YouTube rejected {label} image ({image_path.name}): {err_text}")

        dialogs = page.locator(crop_dlg_selector)
        for idx in range(dialogs.count()):
            dlg = dialogs.nth(idx)
            if dlg.get_attribute("id") == "settings-dialog":
                continue
            done_btn = dlg.locator(
                "ytcp-button#done-button, button#done-button, ytcp-button#save-button, ytcp-button, button"
            ).filter(has_text=done_re).first
            if _is_visible_locator(done_btn, timeout_ms=250):
                crop_dlg = dlg
                break
        if crop_dlg is not None:
            break
        page.wait_for_timeout(300)

    if crop_dlg is None:
        save_debug_screenshot(page, f"{label}-crop-dialog-missing", debug_dir)
        raise RuntimeError(f"Crop confirmation modal did not appear after uploading {label}: {image_path}")

    page.wait_for_timeout(600)
    done_btn = crop_dlg.locator(
        "ytcp-button#done-button, button#done-button, ytcp-button#save-button, ytcp-button, button"
    ).filter(has_text=done_re).last
    done_btn.click(timeout=10_000)

    # Wait for crop modal to close
    close_deadline = time.monotonic() + 15.0
    while time.monotonic() < close_deadline:
        if not _is_visible_locator(done_btn, timeout_ms=250):
            page.wait_for_timeout(600)
            return
        page.wait_for_timeout(300)

    raise RuntimeError(f"Crop confirmation modal for {label} did not close after clicking Done/Xong.")


def _clear_and_fill_input(page: Any, loc: Any, value: str) -> None:
    select_all = "Meta+A" if sys.platform == "darwin" else "Control+A"
    loc.scroll_into_view_if_needed(timeout=2_000)
    loc.click(timeout=5_000)
    loc.press(select_all, timeout=2_000)
    loc.press("Backspace", timeout=2_000)
    loc.fill(value, timeout=8_000)
    page.wait_for_timeout(200)


def _read_handle_validation_state(page: Any) -> dict[str, Any]:
    return page.evaluate(
        """() => {
            const root = document.querySelector("ytcp-channel-editing-channel-handle");
            if (!root) return { present: false };
            const input = root.querySelector("input");
            const container = root.querySelector("ytcp-form-input-container");
            const tip = root.querySelector("ytcp-form-error-tip");
            const tipMsg = tip ? (tip.innerText || "").replace(/\\s+/g, " ").trim() : "";
            const tipVisible = Boolean(
                tip && !tip.hasAttribute("hidden") && tipMsg.length > 0
            );
            const validity = root.querySelector(".YtcpChannelEditingChannelHandleValidityIndicatorContainer");
            const validityHTML = validity ? validity.innerHTML : "";
            const hasSpinner = Boolean(
                validity && validity.querySelector("tp-yt-paper-spinner, tp-yt-paper-spinner-lite, [role='progressbar']")
            );
            const hasIcon = Boolean(
                validity && validity.querySelector("yt-icon, svg, path")
            );
            const supp = root.querySelector(".YtcpChannelEditingChannelHandleSupplementaryInfo");
            const suppText = supp ? (supp.innerText || "").replace(/\\s+/g, " ").trim() : "";
            const invalid = Boolean(container && container.hasAttribute("invalid"));
            const pub = document.querySelector("#publish-button");
            const pubDisabled = Boolean(
                pub && (pub.hasAttribute("disabled") || pub.getAttribute("aria-disabled") === "true")
            );
            return {
                present: true,
                inputValue: input ? input.value : "",
                invalid,
                tipVisible,
                tipMsg,
                hasSpinner,
                hasIcon,
                validityHTML: validityHTML.slice(0, 300),
                suppText,
                pubDisabled,
            };
        }"""
    )


def _select_available_handle(
    page: Any,
    candidates: Sequence[str],
    debug_dir: Path,
) -> str:
    handle_input = page.locator("ytcp-channel-editing-channel-handle input").first
    if not _is_visible_locator(handle_input, timeout_ms=4_000):
        raise RuntimeError("Handle input inside ytcp-channel-editing-channel-handle is not visible.")

    reject_reasons: list[str] = []
    limit_re = re.compile(
        r"14\s*(?:days|ngày)|two\s*times|hai\s*lần|changed too recently",
        flags=re.IGNORECASE,
    )

    initial_raw_handle = (handle_input.input_value(timeout=3_000) or "").strip().lstrip("@")

    for candidate in candidates:
        raw_handle = normalize_handle(candidate).lstrip("@")
        if initial_raw_handle and raw_handle.casefold() == initial_raw_handle.casefold():
            state = _read_handle_validation_state(page)
            if not state.get("tipVisible") and not state.get("invalid"):
                _log(f"Handle @{raw_handle} is already set on channel.")
                return f"@{initial_raw_handle}"
        _log(f"Testing handle candidate @{raw_handle} ...")
        _clear_and_fill_input(page, handle_input, raw_handle)
        # Allow async availability check to kick off before reading DOM
        page.wait_for_timeout(900)

        # Wait for YouTube's async handle availability check to settle
        deadline = time.monotonic() + 9.0
        settled = False
        accepted = False
        last_state: dict[str, Any] = {}
        while time.monotonic() < deadline:
            state = _read_handle_validation_state(page)
            last_state = state
            if state.get("tipVisible"):
                msg = state.get("tipMsg", "")
                if limit_re.search(msg):
                    save_debug_screenshot(page, "handle-rate-limited", debug_dir)
                    raise NonRetryableChannelError(
                        f"YouTube blocked handle change due to cooldown/limit: {msg}"
                    )
                reject_reasons.append(f"@{raw_handle}: {msg}")
                settled = True
                break

            if state.get("invalid"):
                if time.monotonic() + 1.5 > deadline:
                    reject_reasons.append(f"@{raw_handle}: marked invalid")
                    settled = True
                    break
            elif (
                not state.get("hasSpinner")
                and state.get("hasIcon")
                and not state.get("pubDisabled")
                and raw_handle.casefold() in state.get("suppText", "").casefold()
            ):
                # Stability check to ensure async error does not arrive later
                page.wait_for_timeout(800)
                confirm = _read_handle_validation_state(page)
                last_state = confirm
                if confirm.get("tipVisible") or confirm.get("invalid"):
                    msg = confirm.get("tipMsg") or "marked invalid"
                    if limit_re.search(msg):
                        save_debug_screenshot(page, "handle-rate-limited", debug_dir)
                        raise NonRetryableChannelError(
                            f"YouTube blocked handle change due to cooldown/limit: {msg}"
                        )
                    reject_reasons.append(f"@{raw_handle}: {msg}")
                    settled = True
                    break
                if not confirm.get("pubDisabled") and confirm.get("hasIcon"):
                    accepted = True
                    settled = True
                    break

            page.wait_for_timeout(350)

        if accepted:
            supp = str(last_state.get("suppText") or "")
            m = re.search(r"@([A-Za-z0-9_.-]+)", supp)
            chosen = f"@{m.group(1)}" if m else f"@{raw_handle}"
            _log(f"Handle candidate accepted: {chosen}")
            return chosen

        if not settled:
            reject_reasons.append(
                f"@{raw_handle}: validation timed out (last_state={last_state})"
            )

    save_debug_screenshot(page, "handle-all-rejected", debug_dir)
    raise NonRetryableChannelError(
        "No handle candidate in handle_candidates passed YouTube validation: "
        + "; ".join(reject_reasons)
    )


def update_customization_profile(
    page: Any,
    channel_id: str,
    profile: ChannelProfile,
    *,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Update Profile tab (banner, avatar, name, handle, description) and Publish."""
    _assert_active_channel_still_safe(page, profile)
    retry_ui_step(
        page,
        "open_customization_profile",
        lambda: _open_customization_profile_tab(page, channel_id, debug_dir),
        attempts=3,
        debug_dir=debug_dir,
    )

    banner_uploaded = False
    if profile.banner_path is not None:
        retry_ui_step(
            page,
            "upload_banner",
            lambda: _upload_profile_image_and_confirm_crop(
                page, "ytcp-banner-upload", profile.banner_path, "banner", debug_dir  # type: ignore[arg-type]
            ),
            attempts=2,
            debug_dir=debug_dir,
        )
        banner_uploaded = True

    avatar_uploaded = False
    if profile.avatar_path is not None:
        retry_ui_step(
            page,
            "upload_avatar",
            lambda: _upload_profile_image_and_confirm_crop(
                page, "ytcp-profile-image-upload", profile.avatar_path, "avatar", debug_dir  # type: ignore[arg-type]
            ),
            attempts=2,
            debug_dir=debug_dir,
        )
        avatar_uploaded = True

    def _fill_name() -> None:
        _assert_active_channel_still_safe(page, profile)
        name_input = page.locator("ytcp-channel-editing-channel-name input").first
        if not _is_visible_locator(name_input, timeout_ms=4_000):
            raise RuntimeError("Channel name input not visible.")
        _clear_and_fill_input(page, name_input, profile.new_name)
        name_input.press("Tab")
        page.wait_for_timeout(500)
        err = page.evaluate(
            """() => {
                const root = document.querySelector("ytcp-channel-editing-channel-name");
                if (!root) return null;
                const tip = root.querySelector("ytcp-form-error-tip");
                if (tip && !tip.hasAttribute("hidden") && (tip.innerText || "").trim()) {
                    return tip.innerText.trim();
                }
                return null;
            }"""
        )
        if err:
            raise NonRetryableChannelError(f"YouTube rejected channel name {profile.new_name!r}: {err}")

    retry_ui_step(page, "fill_channel_name", _fill_name, attempts=3, debug_dir=debug_dir)

    chosen_handle = retry_ui_step(
        page,
        "select_handle",
        lambda: _select_available_handle(page, profile.handle_candidates, debug_dir),
        attempts=2,
        debug_dir=debug_dir,
    )

    def _fill_description() -> None:
        desc_box = page.locator(
            "#description-textbox #textbox, #description-textbox [contenteditable='true']"
        ).first
        if not _is_visible_locator(desc_box, timeout_ms=4_000):
            raise RuntimeError("Channel description textbox not visible.")
        select_all = "Meta+A" if sys.platform == "darwin" else "Control+A"
        desc_box.scroll_into_view_if_needed(timeout=2_000)
        desc_box.click(timeout=5_000)
        desc_box.press(select_all, timeout=2_000)
        desc_box.press("Backspace", timeout=2_000)
        if profile.description:
            try:
                desc_box.fill(profile.description, timeout=8_000)
            except Exception:
                page.keyboard.insert_text(profile.description)
        desc_box.press("Tab")
        page.wait_for_timeout(400)

    if profile.description:
        retry_ui_step(
            page,
            "fill_description",
            _fill_description,
            attempts=3,
            debug_dir=debug_dir,
        )

    def _publish_profile() -> None:
        _assert_active_channel_still_safe(page, profile)
        pub_btn = page.locator("ytcp-button#publish-button").first
        if not _is_visible_locator(pub_btn, timeout_ms=4_000):
            raise RuntimeError("Publish button (#publish-button) not visible.")

        # Wait up to 8s for Publish button to become enabled
        en_deadline = time.monotonic() + 8.0
        is_disabled = True
        while time.monotonic() < en_deadline:
            is_disabled = bool(
                page.evaluate(
                    """() => {
                        const b = document.querySelector("#publish-button");
                        return !b || b.hasAttribute("disabled") || b.getAttribute("aria-disabled") === "true";
                    }"""
                )
            )
            if not is_disabled:
                break
            page.wait_for_timeout(300)

        if is_disabled:
            errors = page.evaluate(
                """() => Array.from(document.querySelectorAll("ytcp-form-error-tip"))
                    .filter(el => !el.hasAttribute("hidden") && (el.innerText || "").trim())
                    .map(el => el.innerText.trim())"""
            )
            if errors:
                raise NonRetryableChannelError(
                    f"Publish button disabled with form errors: {errors}"
                )
            raise RuntimeError("Publish button (#publish-button) remained disabled after profile edits.")

        pub_btn.click(timeout=10_000)

        # Wait for publish persistence: button resets to disabled OR published toast appears
        pub_deadline = time.monotonic() + 25.0
        published_re = re.compile(
            r"changes published|published|đã xuất bản",
            flags=re.IGNORECASE,
        )
        while time.monotonic() < pub_deadline:
            state = page.evaluate(
                """() => {
                    const b = document.querySelector("#publish-button");
                    const disabled = Boolean(b && (b.hasAttribute("disabled") || b.getAttribute("aria-disabled") === "true"));
                    const toasts = Array.from(document.querySelectorAll("tp-yt-paper-toast"))
                        .map(t => (t.innerText || "").trim())
                        .filter(Boolean);
                    const errors = Array.from(document.querySelectorAll("ytcp-form-error-tip"))
                        .filter(el => !el.hasAttribute("hidden") && (el.innerText || "").trim())
                        .map(el => el.innerText.trim());
                    return { disabled, toasts, errors };
                }"""
            )
            if state["errors"]:
                raise NonRetryableChannelError(
                    f"Validation errors after clicking Publish: {state['errors']}"
                )
            if state["disabled"] or any(published_re.search(t) for t in state["toasts"]):
                page.wait_for_timeout(800)
                return
            page.wait_for_timeout(400)

        raise RuntimeError("Timed out waiting for Customization -> Profile changes to publish.")

    retry_ui_step(page, "publish_profile", _publish_profile, attempts=2, debug_dir=debug_dir)
    save_debug_screenshot(page, "after-profile-publish", debug_dir, exact_name=True)

    return {
        "chosen_handle": chosen_handle,
        "channel_url": f"https://www.youtube.com/{chosen_handle}",
        "avatar_uploaded": avatar_uploaded,
        "banner_uploaded": banner_uploaded,
        "published": True,
    }


def _select_studio_dropdown(
    page: Any,
    trigger_selector: str,
    target_labels: Sequence[str],
    field_label: str,
) -> str:
    """Click a ``ytcp-select`` trigger and select matching ``tp-yt-paper-item``."""
    trigger = page.locator(trigger_selector).first
    if not _is_visible_locator(trigger, timeout_ms=4_000):
        raise RuntimeError(f"Dropdown trigger for '{field_label}' not visible ({trigger_selector}).")
    trigger.scroll_into_view_if_needed(timeout=2_000)

    # Check if already selected
    current_text = (trigger.inner_text() or "").strip()
    if any(
        re.search(rf"(?:^|\n|\s){re.escape(lbl.strip())}$", current_text, flags=re.IGNORECASE)
        for lbl in target_labels
        if lbl and lbl.strip()
    ):
        return current_text

    trigger.click(timeout=5_000)

    # Wait for popup menu dialog containing tp-yt-paper-item rows
    deadline = time.monotonic() + 8.0
    available: list[str] = []
    while time.monotonic() < deadline:
        available = page.evaluate(
            """() => {
                const menus = Array.from(document.querySelectorAll("tp-yt-paper-dialog, ytcp-text-menu"))
                    .filter(el => el.id !== "settings-dialog" && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0);
                for (const m of menus) {
                    const items = Array.from(m.querySelectorAll("tp-yt-paper-item"))
                        .map(i => (i.innerText || "").replace(/\\s+/g, " ").trim())
                        .filter(Boolean);
                    if (items.length > 0) return items;
                }
                return [];
            }"""
        )
        if available:
            break
        page.wait_for_timeout(200)

    if not available:
        page.keyboard.press("Escape")
        raise RuntimeError(f"Dropdown menu for '{field_label}' opened with zero options.")

    chosen = match_option_label(available, target_labels)
    if not chosen:
        page.keyboard.press("Escape")
        raise ValueError(
            f"Option {list(target_labels)!r} not found in '{field_label}' dropdown. "
            f"Sample options: {available[:15]!r}"
        )

    clicked = page.evaluate(
        """(targetText) => {
            const norm = (s) => (s || "").replace(/\\s+/g, " ").trim();
            const menus = Array.from(document.querySelectorAll("tp-yt-paper-dialog, ytcp-text-menu"))
                .filter(el => el.id !== "settings-dialog" && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0);
            for (const m of menus) {
                const items = Array.from(m.querySelectorAll("tp-yt-paper-item"));
                const item = items.find(i => norm(i.innerText) === norm(targetText));
                if (item) {
                    item.scrollIntoView({ block: "center", inline: "center" });
                    item.click();
                    return true;
                }
            }
            return false;
        }""",
        chosen,
    )
    if not clicked:
        page.keyboard.press("Escape")
        raise RuntimeError(f"Failed clicking option {chosen!r} in '{field_label}' dropdown.")

    page.wait_for_timeout(450)
    updated_text = (trigger.inner_text() or "").strip()
    if chosen.casefold() not in updated_text.casefold():
        raise RuntimeError(
            f"Dropdown '{field_label}' did not reflect selected option {chosen!r} (got {updated_text!r})."
        )
    return chosen


def _replace_channel_keywords(page: Any, raw_keywords: str) -> int:
    keywords = parse_keywords_list(raw_keywords)
    chip_bar = page.locator("ytcp-settings-dialog ytcp-chip-bar").first
    if not _is_visible_locator(chip_bar, timeout_ms=4_000):
        raise RuntimeError("Channel keywords chip-bar not visible.")

    # Clear existing keyword chips
    clear_btn = chip_bar.locator("#clear-button").first
    if _is_visible_locator(clear_btn, timeout_ms=500):
        clear_btn.click(timeout=3_000)
        page.wait_for_timeout(400)
    else:
        for _ in range(50):
            del_btn = chip_bar.locator("ytcp-chip #delete-icon").first
            if not _is_visible_locator(del_btn, timeout_ms=200):
                break
            del_btn.click(timeout=2_000)
            page.wait_for_timeout(80)

    if not keywords:
        return 0

    kw_input = chip_bar.locator("input#text-input, input").first
    if not _is_visible_locator(kw_input, timeout_ms=3_000):
        raise RuntimeError("Channel keywords text-input not visible inside chip-bar.")

    kw_input.click(timeout=3_000)
    for kw in keywords:
        kw_input.fill(kw, timeout=3_000)
        kw_input.press("Enter", timeout=2_000)
        page.wait_for_timeout(80)

    page.wait_for_timeout(300)
    return chip_bar.locator("ytcp-chip").count()


def update_channel_settings(
    page: Any,
    channel_id: str,
    profile: ChannelProfile,
    *,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Update Channel & Upload Defaults settings and click Save."""
    _assert_active_channel_still_safe(page, profile)

    def _open_settings_dialog() -> None:
        if _is_visible_locator(page.locator("ytcp-settings-dialog li#channel").first, timeout_ms=400):
            return
        btn = page.locator("#settings-item, tp-yt-paper-icon-item#settings-item").first
        if not _is_visible_locator(btn, timeout_ms=4_000):
            raise RuntimeError("Settings sidebar button (#settings-item) not visible.")
        btn.click(timeout=8_000)
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            if _is_visible_locator(page.locator("ytcp-settings-dialog li#channel").first, timeout_ms=300):
                page.wait_for_timeout(500)
                return
            page.wait_for_timeout(300)
        raise RuntimeError("Timed out waiting for Settings dialog to load.")

    retry_ui_step(page, "open_settings_dialog", _open_settings_dialog, attempts=3, debug_dir=debug_dir)

    dlg = page.locator("ytcp-settings-dialog").last

    # 1. Channel -> Basic info (Country & Keywords)
    def _configure_channel_basic() -> str:
        dlg.locator("li#channel").first.click(timeout=5_000)
        page.wait_for_timeout(600)
        basic_tab = dlg.locator("tp-yt-paper-tab:visible").filter(
            has_text=re.compile(r"Thông tin cơ bản|Basic info", re.IGNORECASE)
        ).first
        if _is_visible_locator(basic_tab, timeout_ms=1_500):
            basic_tab.click(timeout=3_000)
            page.wait_for_timeout(400)

        chosen_country = _select_studio_dropdown(
            page,
            "ytcp-settings-dialog #country-of-residence-select #trigger",
            [profile.country_vi, profile.country],
            "country",
        )
        if profile.keywords:
            _replace_channel_keywords(page, profile.keywords)
        return chosen_country

    chosen_country = retry_ui_step(
        page, "settings_channel_basic", _configure_channel_basic, attempts=3, debug_dir=debug_dir
    )

    # 2. Channel -> Advanced settings (Not made for kids)
    def _configure_channel_advanced() -> None:
        dlg.locator("li#channel").first.click(timeout=5_000)
        page.wait_for_timeout(400)
        adv_tab = dlg.locator("tp-yt-paper-tab:visible").filter(
            has_text=re.compile(r"Cài đặt nâng cao|Advanced settings", re.IGNORECASE)
        ).first
        adv_tab.click(timeout=5_000)
        page.wait_for_timeout(500)

        radio_name = "NOT_MADE_FOR_KIDS" if profile.not_for_kids else "MADE_FOR_KIDS"
        radio = dlg.locator(f"tp-yt-paper-radio-button[name='{radio_name}']").first
        if not _is_visible_locator(radio, timeout_ms=3_000):
            raise RuntimeError(f"Audience radio '{radio_name}' not visible.")
        radio.scroll_into_view_if_needed(timeout=2_000)
        if radio.get_attribute("aria-checked") != "true":
            radio.click(timeout=5_000)
            page.wait_for_timeout(300)

    retry_ui_step(
        page, "settings_channel_advanced", _configure_channel_advanced, attempts=3, debug_dir=debug_dir
    )

    # 3. Upload defaults -> Advanced settings (Video language, Title/desc language, Category)
    def _configure_upload_defaults_advanced() -> tuple[str, str, str]:
        dlg.locator("li#uploads").first.click(timeout=5_000)
        page.wait_for_timeout(600)
        adv_tab = dlg.locator("tp-yt-paper-tab:visible").filter(
            has_text=re.compile(r"Cài đặt nâng cao|Advanced settings", re.IGNORECASE)
        ).first
        adv_tab.click(timeout=5_000)
        page.wait_for_timeout(600)

        chosen_video_lang = _select_studio_dropdown(
            page,
            "ytcp-settings-dialog #audio-language #trigger",
            [profile.video_language_vi, profile.video_language],
            "video_language",
        )
        chosen_title_lang = _select_studio_dropdown(
            page,
            "ytcp-settings-dialog #metadata-language #trigger",
            [profile.title_language_vi, profile.title_language],
            "title_language",
        )
        chosen_category = _select_studio_dropdown(
            page,
            "ytcp-settings-dialog #category-select #trigger",
            [profile.category_vi, profile.category],
            "category",
        )
        return chosen_video_lang, chosen_title_lang, chosen_category

    chosen_video_lang, chosen_title_lang, chosen_category = retry_ui_step(
        page,
        "settings_upload_defaults_advanced",
        _configure_upload_defaults_advanced,
        attempts=3,
        debug_dir=debug_dir,
    )

    # 4. Save dialog and confirm persistence
    def _save_settings() -> None:
        submit_btn = dlg.locator("ytcp-button#submit-button").first
        if not _is_visible_locator(submit_btn, timeout_ms=3_000):
            raise RuntimeError("Settings Save button (#submit-button) not visible.")

        disabled = bool(
            page.evaluate(
                """() => {
                    const b = document.querySelector("ytcp-settings-dialog ytcp-button#submit-button");
                    return !b || b.hasAttribute("disabled") || b.getAttribute("aria-disabled") === "true";
                }"""
            )
        )
        if disabled:
            # Close gracefully only if nothing changed (e.g., idempotent re-run)
            dlg.locator("ytcp-button#cancel-button").first.click(timeout=5_000)
            page.wait_for_timeout(500)
            return

        submit_btn.click(timeout=8_000)
        deadline = time.monotonic() + 20.0
        saved_re = re.compile(r"settings saved|đã lưu phần cài đặt|đã lưu cài đặt", flags=re.IGNORECASE)
        while time.monotonic() < deadline:
            dlg_open = _is_visible_locator(dlg, timeout_ms=250)
            toast_match = bool(
                page.evaluate(
                    """(patSrc) => {
                        const re = new RegExp(patSrc, "i");
                        return Array.from(document.querySelectorAll("tp-yt-paper-toast"))
                            .some(t => re.test((t.innerText || "").trim()));
                    }""",
                    saved_re.pattern,
                )
            )
            if not dlg_open or toast_match:
                page.wait_for_timeout(600)
                return
            page.wait_for_timeout(300)
        raise RuntimeError("Timed out waiting for Settings dialog save confirmation.")

    retry_ui_step(page, "save_settings_dialog", _save_settings, attempts=2, debug_dir=debug_dir)
    save_debug_screenshot(page, "after-settings-save", debug_dir, exact_name=True)

    return {
        "country": chosen_country,
        "video_language": chosen_video_lang,
        "title_language": chosen_title_lang,
        "category": chosen_category,
        "settings_saved": True,
    }


def _resolve_profile_dir(profile: str) -> Path:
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


def _resolve_cdp_url(attached: Any, port: int) -> str:
    if isinstance(attached, str) and attached.strip():
        return attached.strip()
    if isinstance(attached, dict):
        for key in ("cdp_url", "ws_url", "browser_url", "url"):
            val = attached.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return f"http://127.0.0.1:{port}"


def run_channel_update(
    profile: ChannelProfile,
    *,
    apply_changes: bool = False,
    chrome_profile: str = DEFAULT_PROFILE,
    port: int = DEFAULT_CDP_PORT,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Attach over CDP, verify/switch target channel, and inspect or apply updates."""
    from playwright.sync_api import sync_playwright

    profile_dir = _resolve_profile_dir(chrome_profile)
    attached = browser_session.ensure_attached_cdp(
        profile_dir=str(profile_dir),
        port=port,
        auto_start=True,
        minimized=True,
    )
    cdp_url = _resolve_cdp_url(attached, port)

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url, timeout=30_000)
        if not browser.contexts:
            raise RuntimeError(f"No Chrome browser context exposed over CDP at {cdp_url}")
        ctx = browser.contexts[0]
        page = ctx.new_page()
        try:
            channel_id, active_name = retry_ui_step(
                page,
                "switch_and_guard",
                lambda: ensure_target_channel_active(page, profile, debug_dir=debug_dir),
                attempts=3,
                debug_dir=debug_dir,
            )

            channel_url = (
                f"https://www.youtube.com/{profile.target_handle_hint}"
                if profile.target_handle_hint
                else f"https://www.youtube.com/channel/{channel_id}"
            )
            result: dict[str, Any] = {
                "dry_run": not apply_changes,
                "channel_id": channel_id,
                "old_name": active_name,
                "new_name": profile.new_name,
                "chosen_handle": profile.target_handle_hint or None,
                "channel_url": channel_url,
                "country": profile.country,
                "video_language": profile.video_language,
                "title_language": profile.title_language,
                "category": profile.category,
                "avatar_uploaded": False,
                "banner_uploaded": False,
                "published": False,
                "settings_saved": False,
            }

            if not apply_changes:
                return result

            prof_res = update_customization_profile(
                page, channel_id, profile, debug_dir=debug_dir
            )
            result.update(prof_res)

            settings_res = update_channel_settings(
                page, channel_id, profile, debug_dir=debug_dir
            )
            result.update(settings_res)
            return result
        finally:
            try:
                page.close()
            except Exception:
                pass
            # NEVER call ctx.close() on shared CDP Chrome profile.
            try:
                browser.close()
            except Exception:
                pass


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="update_youtube_channel",
        description="Safely rebrand and configure a target YouTube channel over attached Chrome CDP.",
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Path to channel-profile.json",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate config, attach CDP, verify active/switched target channel guard without mutating.",
    )
    mode_group.add_argument(
        "--apply",
        action="store_true",
        help="Apply branding assets, channel name/handle/description, and Studio settings.",
    )
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE,
        help=f"Chrome profile name or path (default: {DEFAULT_PROFILE})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_CDP_PORT,
        help=f"CDP port (default: {DEFAULT_CDP_PORT})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON output",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    apply_changes = bool(args.apply)

    try:
        profile = load_channel_profile(args.config, require_assets=apply_changes)
        result = run_channel_update(
            profile,
            apply_changes=apply_changes,
            chrome_profile=args.profile,
            port=args.port,
        )
    except Exception as exc:  # noqa: BLE001
        payload = {"error": str(exc), "type": type(exc).__name__}
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
