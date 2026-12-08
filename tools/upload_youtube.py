"""YouTube Studio browser uploader for Papercraft publishing packages.

Supports running both directly (`python tools/upload_youtube.py`) and as a
module (`python -m tools.upload_youtube`), attaching over CDP to an existing
Chrome profile via ``tools.browser_session.ensure_attached_cdp``.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable, Sequence, TypeVar
import unicodedata

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.browser_session import DEFAULT_CDP_PORT  # noqa: E402

DEFAULT_PROFILE = "life"
DEFAULT_TARGET_CHANNEL_ID = "UCzLFJDQ5Dj5JI7cGbm5NWwQ"
DEFAULT_TARGET_CHANNEL_NAME = "Folded Systems"
DEFAULT_SHORTS_PLAYLIST_NAME = "Folded Systems — Shorts"
DEFAULT_FORBIDDEN_CHANNEL_IDS: tuple[str, ...] = ("UCwkuMguQsV0_FhpDhSBhiIw",)
DEBUG_DIR = REPO_ROOT / ".upload-debug"
MAX_TITLE_CHARS = 100
MAX_DESCRIPTION_CHARS = 5000
MAX_TAGS_CHARS = 500
MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024
VALID_VISIBILITIES = ("private", "unlisted", "public", "scheduled")

YOUTUBE_HOME_URL = "https://studio.youtube.com/"
YOUTUBE_UPLOAD_URL = "https://studio.youtube.com/channel/UC/videos/upload?d=ud"
CHANNEL_SWITCHER_URL = "https://www.youtube.com/channel_switcher"

DEFAULT_UPLOAD_TIMEOUT_S = 45 * 60.0
DEFAULT_STALL_TIMEOUT_S = 8 * 60.0

T = TypeVar("T")


class NonRetryableUploadError(RuntimeError):
    """Error that should fail fast without retrying UI actions."""


class LoginRequiredError(NonRetryableUploadError):
    """Raised when the Chrome profile is not signed into YouTube Studio."""


class ChallengeBlockedError(NonRetryableUploadError):
    """Raised when Google/YouTube shows a CAPTCHA or identity verification challenge."""


class ChannelGuardError(NonRetryableUploadError):
    """Raised when the active YouTube channel fails safety verification."""


@dataclass
class UploadJob:
    """Normalized metadata and media paths for a single YouTube upload."""

    video_path: Path
    title: str
    description: str = ""
    tags: list[str] = field(default_factory=list)
    thumbnail_path: Path | None = None
    subtitles_path: Path | None = None
    related_video_query: str | None = None
    visibility: str = "private"
    schedule_at: str | None = None
    not_for_kids: bool = True
    is_short: bool = False
    asset: str = "main"
    package_path: Path | None = None
    target_channel_id: str | None = DEFAULT_TARGET_CHANNEL_ID
    target_channel_name: str | None = DEFAULT_TARGET_CHANNEL_NAME
    forbidden_channel_ids: tuple[str, ...] = DEFAULT_FORBIDDEN_CHANNEL_IDS
    playlist: str | None = None
    playlist_id: str | None = None
    allow_create_playlist: bool = False

    def to_summary(self) -> dict[str, Any]:
        """Return a JSON-serializable summary of this job."""
        data = asdict(self)
        for key in ("video_path", "thumbnail_path", "subtitles_path", "package_path"):
            if data[key] is not None:
                data[key] = str(data[key])
        data["forbidden_channel_ids"] = list(self.forbidden_channel_ids)
        data["video_size_bytes"] = (
            self.video_path.stat().st_size if self.video_path.is_file() else 0
        )
        data["title_chars"] = len(self.title)
        data["description_chars"] = len(self.description)
        data["tags_chars"] = len(", ".join(self.tags))
        return data


def _log(msg: str) -> None:
    print(f"[upload_youtube] {msg}", file=sys.stderr, flush=True)


def resolve_profile_dir(profile: str) -> Path:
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


# ---------------------------------------------------------------------------
# Package Markdown Parsing & Validation
# ---------------------------------------------------------------------------

def _extract_preamble(text: str) -> str:
    match = re.search(r"(?m)^##\s+", text)
    return text[: match.start()] if match else text


def _extract_section(text: str, section_number: int) -> str:
    pattern = re.compile(rf"(?m)^##\s+{section_number}\b.*$")
    match = pattern.search(text)
    if not match:
        return ""
    rest = text[match.end() :]
    next_heading = re.search(r"(?m)^##\s+\d+\b|^##\s+[^#\s]", rest)
    return rest[: next_heading.start()] if next_heading else rest


def _clean_markdown_inline(raw: str) -> str:
    s = raw.strip()
    # Strip trailing parenthetical char-count/rationale notes like *(42 chars — ...)*
    s = re.sub(r"\s*\*+\([^)]*\)\*+\s*$", "", s)
    s = re.sub(r"\s*\([^)]*\bchars?\b[^)]*\)\s*$", "", s, flags=re.IGNORECASE)
    s = s.strip()
    for wrapper in ("**", "__", "`", "*", "_"):
        if len(s) >= 2 * len(wrapper) and s.startswith(wrapper) and s.endswith(wrapper):
            s = s[len(wrapper) : -len(wrapper)].strip()
    s = re.sub(r"^\*+|\*+$", "", s).strip()
    return re.sub(r"\s+", " ", s)


def _extract_backtick_path(text: str, ext_pattern: str) -> str | None:
    match = re.search(rf"`([^`]+\.(?:{ext_pattern}))`", text, flags=re.IGNORECASE)
    return match.group(1).strip() if match else None


def _parse_main_titles(section1: str) -> list[str]:
    titles: list[str] = []
    for match in re.finditer(r"(?m)^\s*\d+\.\s+(.+)$", section1):
        cleaned = _clean_markdown_inline(match.group(1))
        if cleaned:
            titles.append(cleaned)
    return titles


def _parse_description(section2: str) -> str:
    match = re.search(r"```(?:[a-zA-Z0-9_-]*)\r?\n(.*?)\r?\n```", section2, flags=re.DOTALL)
    if match:
        return match.group(1).strip()
    lines = [
        line for line in section2.splitlines()
        if line.strip() and line.strip() != "---"
    ]
    return "\n".join(lines).strip()


def _normalize_tags(raw: str) -> list[str]:
    seen: set[str] = set()
    tags: list[str] = []
    for part in raw.split(","):
        tag = part.strip().lstrip("#").strip()
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            tags.append(tag)
    return tags


def _parse_tags(section4: str) -> list[str]:
    backticked = re.findall(r"`([^`]+)`", section4)
    raw = ",".join(backticked) if backticked else " ".join(
        line.strip() for line in section4.splitlines()
        if line.strip() and line.strip() != "---"
    )
    return _normalize_tags(raw)


def _parse_not_for_kids(text: str) -> bool:
    if re.search(r"yes,?\s*it'?s\s*made for kids", text, flags=re.IGNORECASE) and not re.search(
        r"not made for kids", text, flags=re.IGNORECASE
    ):
        return False
    return True


def _resolve_package_asset_path(base_dir: Path, rel_path: str | None) -> Path | None:
    """Resolve an asset path relative to package dir, falling back to flattened basename."""
    if not rel_path:
        return None
    primary = (base_dir / rel_path).resolve()
    if primary.is_file():
        return primary
    flattened = (base_dir / Path(rel_path).name).resolve()
    if flattened.is_file():
        return flattened
    return primary


def _parse_short_entries(
    section6: str,
    base_dir: Path,
    master_video_name: str | None,
    fallback_related_title: str | None,
) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    blocks = re.finditer(r"(?ms)^\s*(\d+)\.\s+(.+?)(?=^\s*\d+\.\s+|\Z)", section6)
    for block_match in blocks:
        list_num = int(block_match.group(1))
        block = block_match.group(2)
        header_line = block.splitlines()[0] if block.splitlines() else ""
        short_num_match = re.search(r"short\s*0*(\d+)", header_line, flags=re.IGNORECASE)
        short_num = int(short_num_match.group(1)) if short_num_match else list_num
        key = f"short{short_num:02d}"

        video_rel = _extract_backtick_path(header_line, r"mp4|mov|webm") or _extract_backtick_path(block, r"mp4|mov|webm")

        title = ""
        title_match = re.search(r"(?mi)^\s*[-*]\s*\*\*Title:\*\*\s*(.+)$", block)
        if not title_match:
            title_match = re.search(r"(?mi)^\s*[-*]\s*Title:\s*(.+)$", block)
        if title_match:
            title = _clean_markdown_inline(title_match.group(1)).strip("\"'")

        desc_match = re.search(r"(?mi)^\s*[-*]\s*\*\*Description:\*\*\s*(.+)$", block)
        description = _clean_markdown_inline(desc_match.group(1)) if desc_match else ""
        if not description:
            pinned_match = re.search(r'pinned comment:\s*`?"([^"]+)"', block, flags=re.IGNORECASE)
            if pinned_match:
                pinned = pinned_match.group(1).replace("[Related Video]", "").strip()
                pinned = re.sub(r"\s*[👉👆👇]+\s*$", "", pinned).strip()
                description = pinned

        related_query: str | None = None
        related_match = re.search(r"(?mi)^\s*[-*]\s*\*\*Related Video[^:]*:\*\*\s*(.+)$", block)
        if related_match:
            rel_line = related_match.group(1)
            rel_before_pinned = re.split(r"\+\s*pinned comment", rel_line, flags=re.IGNORECASE)[0]
            ref_file = _extract_backtick_path(rel_before_pinned, r"mp4|mov|webm")
            if ref_file and master_video_name and Path(ref_file).name == master_video_name and fallback_related_title:
                related_query = fallback_related_title
            else:
                arrow_part = rel_before_pinned.split("->", 1)[-1]
                arrow_clean = re.sub(r"\([^)]*\)", "", arrow_part)
                arrow_clean = _clean_markdown_inline(arrow_clean)
                related_query = arrow_clean or fallback_related_title

        entries[key] = {
            "video_path": _resolve_package_asset_path(base_dir, video_rel),
            "title": title,
            "description": description,
            "related_video_query": related_query,
        }
    return entries


def validate_upload_job(job: UploadJob) -> UploadJob:
    """Validate required media files and YouTube field limits fail-fast."""
    if not job.video_path.is_file():
        raise FileNotFoundError(f"Video file not found for asset '{job.asset}': {job.video_path}")
    if job.video_path.stat().st_size <= 0:
        raise ValueError(f"Video file is empty (0 bytes) for asset '{job.asset}': {job.video_path}")

    if not job.title or not job.title.strip():
        raise ValueError(f"Title cannot be empty for asset '{job.asset}'.")
    if len(job.title) > MAX_TITLE_CHARS:
        raise ValueError(
            f"Title exceeds YouTube {MAX_TITLE_CHARS}-char limit ({len(job.title)} chars): {job.title!r}"
        )
    if len(job.description) > MAX_DESCRIPTION_CHARS:
        raise ValueError(
            f"Description exceeds YouTube {MAX_DESCRIPTION_CHARS}-char limit ({len(job.description)} chars)."
        )
    tags_joined = ", ".join(job.tags)
    if len(tags_joined) > MAX_TAGS_CHARS:
        raise ValueError(
            f"Tags exceed YouTube {MAX_TAGS_CHARS}-char limit ({len(tags_joined)} chars)."
        )

    if job.thumbnail_path is not None and not job.is_short:
        if not job.thumbnail_path.is_file():
            raise FileNotFoundError(f"Thumbnail file not found: {job.thumbnail_path}")
        thumb_size = job.thumbnail_path.stat().st_size
        if thumb_size <= 0:
            raise ValueError(f"Thumbnail file is empty (0 bytes): {job.thumbnail_path}")
        if thumb_size > MAX_THUMBNAIL_BYTES:
            raise NonRetryableUploadError(
                f"Thumbnail file exceeds YouTube {MAX_THUMBNAIL_BYTES:,}-byte (2 MB) limit "
                f"({thumb_size:,} bytes): {job.thumbnail_path}"
            )

    if job.subtitles_path is not None and not job.is_short:
        if not job.subtitles_path.is_file():
            raise FileNotFoundError(f"Subtitles file not found: {job.subtitles_path}")
        if job.subtitles_path.stat().st_size <= 0:
            raise ValueError(f"Subtitles file is empty (0 bytes): {job.subtitles_path}")

    if job.visibility not in VALID_VISIBILITIES:
        raise ValueError(
            f"Invalid visibility {job.visibility!r}; expected one of {VALID_VISIBILITIES}."
        )
    if job.visibility == "scheduled":
        if not job.schedule_at or not job.schedule_at.strip():
            raise ValueError("--schedule-at is required when visibility is 'scheduled'.")
        try:
            datetime.fromisoformat(job.schedule_at.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Invalid ISO datetime for --schedule-at: {job.schedule_at!r}") from exc

    return job


def parse_youtube_package(
    package_path: str,
    asset: str = "main",
    title_index: int = 1,
    *,
    validate: bool = True,
) -> UploadJob:
    """Parse a Papercraft ``youtube-package.md`` file into a validated ``UploadJob``."""
    pkg_path = Path(package_path).expanduser().resolve()
    if not pkg_path.is_file():
        raise FileNotFoundError(f"YouTube package file not found: {pkg_path}")

    text = pkg_path.read_text(encoding="utf-8")
    base_dir = pkg_path.parent
    preamble = _extract_preamble(text)

    master_rel: str | None = None
    for line in preamble.splitlines():
        if re.search(r"master|16:9", line, flags=re.IGNORECASE):
            master_rel = _extract_backtick_path(line, r"mp4|mov|webm")
            if master_rel:
                break
    if not master_rel:
        for match in re.finditer(r"`([^`]+\.(?:mp4|mov|webm))`", preamble, flags=re.IGNORECASE):
            cand = match.group(1).strip()
            if "short" not in Path(cand).name.lower():
                master_rel = cand
                break

    thumb_rel: str | None = None
    for line in preamble.splitlines():
        if re.search(r"thumbnail", line, flags=re.IGNORECASE):
            thumb_rel = _extract_backtick_path(line, r"png|jpe?g|webp")
            if thumb_rel:
                break
    if not thumb_rel:
        sec5_header = _extract_section(text, 5).splitlines()[0] if _extract_section(text, 5) else ""
        thumb_rel = _extract_backtick_path(sec5_header, r"png|jpe?g|webp")
        if not thumb_rel:
            sec5_heading = re.search(r"(?m)^##\s+5\b.*$", text)
            if sec5_heading:
                thumb_rel = _extract_backtick_path(sec5_heading.group(0), r"png|jpe?g|webp")

    subs_rel: str | None = None
    for line in preamble.splitlines():
        if re.search(r"subtitle", line, flags=re.IGNORECASE):
            subs_rel = _extract_backtick_path(line, r"srt|vtt|sbv")
            if subs_rel:
                break
    if not subs_rel:
        sec7 = _extract_section(text, 7)
        for line in sec7.splitlines():
            if re.search(r"subtitle", line, flags=re.IGNORECASE):
                subs_rel = _extract_backtick_path(line, r"srt|vtt|sbv")
                if subs_rel:
                    break

    sec1 = _extract_section(text, 1)
    sec2 = _extract_section(text, 2)
    sec4 = _extract_section(text, 4)
    sec6 = _extract_section(text, 6)

    main_titles = _parse_main_titles(sec1)
    description = _parse_description(sec2)
    tags = _parse_tags(sec4)
    not_for_kids = _parse_not_for_kids(text)

    norm_asset = (asset or "main").strip().lower()
    if norm_asset == "main":
        if not master_rel and validate:
            raise ValueError(f"Could not find 16:9 master video path in {pkg_path}")
        if not main_titles and validate:
            raise ValueError(f"Could not find title options under '## 1.' in {pkg_path}")
        if main_titles and (title_index < 1 or title_index > len(main_titles)):
            raise ValueError(
                f"title_index={title_index} out of range (1..{len(main_titles)}) in {pkg_path}"
            )
        resolved_video = _resolve_package_asset_path(base_dir, master_rel) if master_rel else Path("")
        selected_title = main_titles[title_index - 1] if main_titles else ""
        job = UploadJob(
            video_path=resolved_video,
            title=selected_title,
            description=description,
            tags=tags,
            thumbnail_path=_resolve_package_asset_path(base_dir, thumb_rel),
            subtitles_path=_resolve_package_asset_path(base_dir, subs_rel),
            related_video_query=None,
            not_for_kids=not_for_kids,
            is_short=False,
            asset="main",
            package_path=pkg_path,
        )
        return validate_upload_job(job) if validate else job

    master_name = Path(master_rel).name if master_rel else None
    fallback_title = (
        main_titles[title_index - 1]
        if main_titles and 1 <= title_index <= len(main_titles)
        else (main_titles[0] if main_titles else None)
    )
    shorts = _parse_short_entries(sec6, base_dir, master_name, fallback_title)
    if norm_asset not in shorts:
        available = ["main", *sorted(shorts.keys())]
        raise ValueError(f"Unknown asset {asset!r} in {pkg_path}. Available assets: {available}")

    short_info = shorts[norm_asset]
    if short_info["video_path"] is None and validate:
        raise ValueError(f"Could not find video path for asset {asset!r} in {pkg_path}")

    job = UploadJob(
        video_path=short_info["video_path"] or Path(""),
        title=short_info["title"],
        description=short_info["description"],
        tags=tags,
        thumbnail_path=None,
        subtitles_path=None,
        related_video_query=short_info["related_video_query"],
        not_for_kids=not_for_kids,
        is_short=True,
        asset=norm_asset,
        package_path=pkg_path,
    )
    return validate_upload_job(job) if validate else job


# ---------------------------------------------------------------------------
# Debug Artifacts & Retry Helpers
# ---------------------------------------------------------------------------

def save_debug_screenshot(
    page: Any,
    step_name: str,
    debug_dir: Path = DEBUG_DIR,
) -> Path | None:
    """Save a failure screenshot strictly outside ``.profiles/``."""
    try:
        resolved = Path(debug_dir).expanduser().resolve()
        if ".profiles" in resolved.parts:
            resolved = DEBUG_DIR.resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        stem = re.sub(r"[^a-zA-Z0-9._-]+", "-", step_name).strip("-") or "error"
        path = resolved / f"{stamp}-{stem}.png"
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
    """Retry a UI step up to ``attempts`` times, saving a screenshot on final failure."""
    last_error: Exception | None = None
    for attempt in range(1, max(1, attempts) + 1):
        try:
            return action()
        except (NonRetryableUploadError, ValueError, FileNotFoundError):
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
        f"YouTube upload step '{step_name}' failed after {attempts} attempts at {url}{shot_note}: {last_error}"
    ) from last_error


# ---------------------------------------------------------------------------
# Playwright / YouTube Studio Automation Helpers
# ---------------------------------------------------------------------------

def _safe_page_url(page: Any) -> str:
    try:
        return str(page.url or "")
    except Exception:
        return ""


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

    if re.search(r"accounts\.google\.com|ServiceLogin|InteractiveLogin", url, flags=re.IGNORECASE):
        return ("needs_login", f"Redirected to Google login: {url}")

    if _is_visible_locator(page.locator("input[type='password']").first, timeout_ms=300):
        return ("needs_login", f"Password field visible at {url}")

    if re.search(
        r"captcha|challenge|checkpoint|arkoselabs|two_step_verification|"
        r"accounts\.google\.com/(?:v3/signin|signin/v2)/challenge/(?!pwd\b)",
        url,
        flags=re.IGNORECASE,
    ):
        return ("challenge", f"Security challenge URL detected: {url}")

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

    challenge_re = re.compile(
        r"captcha|checkpoint|security check|"
        r"verify\s+(?:your identity|it['’]s you)|"
        r"confirm\s+(?:your identity|it['’]s really you)|"
        r"extra\s+(?:security step|layer of security)|"
        r"xác minh danh tính|xác nhận đúng là bạn|lớp bảo mật bổ sung",
        flags=re.IGNORECASE,
    )
    try:
        has_challenge_text = bool(page.evaluate(
            """(patternSrc) => {
                const doc = globalThis.document;
                if (!doc || !doc.body) return false;
                const re = new RegExp(patternSrc, "i");
                const visible = (el) => {
                    if (!el || !el.getBoundingClientRect) return false;
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
                };
                const nodes = Array.from(doc.body.querySelectorAll("h1, h2, h3, [role='dialog'], [aria-modal='true'], tp-yt-paper-dialog, ytcp-dialog, p, div, span"));
                return nodes.some((el) => {
                    const tag = (el.tagName || "").toLowerCase();
                    if (tag === "ytcp-app" || tag === "ytcp-uploads-dialog") return false;
                    if (!visible(el)) return false;
                    const txt = (el.innerText || "").replace(/\\s+/g, " ").trim();
                    return txt.length > 0 && txt.length <= 600 && re.test(txt);
                });
            }""",
            challenge_re.pattern,
        ))
    except Exception:
        has_challenge_text = False

    if has_challenge_text:
        return ("challenge", f"Identity verification or captcha challenge shown at {url}")

    return ("ok", "")


def _dismiss_unsupported_browser_banner(page: Any) -> bool:
    skip_re = re.compile(
        r"skip to youtube studio|continue to youtube studio|bỏ qua.*youtube studio|tiếp tục.*youtube studio",
        flags=re.IGNORECASE,
    )
    if _click_first_visible([
        page.get_by_role("link", name=skip_re).first,
        page.get_by_role("button", name=skip_re).first,
        page.get_by_text(skip_re).first,
    ], timeout_ms=2_000):
        page.wait_for_timeout(800)
        return True
    return False


def _studio_controls_visible(page: Any) -> bool:
    create_re = re.compile(r"^(create|tạo)$", flags=re.IGNORECASE)
    candidates = [
        page.locator("ytcp-button#create-icon, #create-icon").first,
        page.locator("#upload-icon, ytcp-icon-button#upload-icon").first,
        page.get_by_role("button", name=create_re).first,
        page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").first,
    ]
    for loc in candidates:
        if _is_visible_locator(loc, timeout_ms=300):
            return True
    try:
        return bool(page.evaluate(
            """() => {
                const doc = globalThis.document;
                if (!doc) return false;
                const el = doc.querySelector("ytcp-button#create-icon, #create-icon, #upload-icon, ytcp-entity-page, ytcp-uploads-dialog");
                if (!el) return false;
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return s.display !== "none" && s.visibility !== "hidden" && (r.width > 0 || r.height > 0);
            }"""
        ))
    except Exception:
        return False


def _navigate_studio(page: Any, url: str) -> None:
    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            return
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if "ERR_ABORTED" in msg:
                return
            last_err = exc
            if attempt < 3:
                time.sleep(1.5)
    raise RuntimeError(f"Failed navigating to {url}: {last_err}") from last_err


def verify_channel_guard(
    *,
    active_channel_id: str | None,
    active_channel_name: str | None = None,
    target_channel_id: str | None = DEFAULT_TARGET_CHANNEL_ID,
    target_channel_name: str | None = DEFAULT_TARGET_CHANNEL_NAME,
    forbidden_channel_ids: Sequence[str] = DEFAULT_FORBIDDEN_CHANNEL_IDS,
) -> dict[str, Any]:
    """Hard safety guard refusing any upload on forbidden or mismatched channels."""
    cid = (active_channel_id or "").strip()
    if not cid:
        raise ChannelGuardError(
            "Channel Guard BLOCKED: active YouTube Studio channel_id could not be determined."
        )

    forbidden = {str(x).strip() for x in (forbidden_channel_ids or ()) if str(x).strip()}
    forbidden.update(DEFAULT_FORBIDDEN_CHANNEL_IDS)
    if cid in forbidden:
        raise ChannelGuardError(
            f"Channel Guard BLOCKED: active channel_id {cid!r} is in forbidden_channel_ids "
            f"{sorted(forbidden)!r}. Refusing to upload to forbidden personal channel!"
        )

    expected_id = (target_channel_id or "").strip()
    if expected_id and cid != expected_id:
        raise ChannelGuardError(
            f"Channel Guard BLOCKED: active channel_id {cid!r} does not match "
            f"target_channel_id {expected_id!r}."
        )

    expected_name = re.sub(r"\s+", " ", (target_channel_name or "").strip())
    actual_name = re.sub(r"\s+", " ", (active_channel_name or "").strip())
    if expected_name:
        if not actual_name or actual_name.casefold() != expected_name.casefold():
            raise ChannelGuardError(
                f"Channel Guard BLOCKED: active channel name {active_channel_name!r} "
                f"(channel_id={cid!r}) does not match target_channel_name={target_channel_name!r}."
            )

    return {
        "channel_id": cid,
        "channel_name": actual_name or None,
        "target_channel_id": expected_id or None,
        "target_channel_name": expected_name or None,
        "guard_verified": True,
    }


def _extract_channel_id_from_url(url: str) -> str | None:
    match = re.search(r"/channel/([^/?#]+)", url or "")
    if not match:
        return None
    cid = match.group(1).strip()
    if not cid or cid == "UC":
        return None
    return cid


def _read_studio_channel_snapshot(page: Any) -> tuple[str | None, str | None]:
    url = _safe_page_url(page)
    url_cid = _extract_channel_id_from_url(url)
    ytcfg_cid: str | None = None
    cname: str | None = None
    try:
        ident = page.evaluate(
            """() => {
                const doc = globalThis.document;
                const el = doc ? doc.querySelector("#entity-name") : null;
                const name = el ? (el.innerText || el.textContent || "").replace(/\\s+/g, " ").trim() : "";
                let ytcfgId = null;
                if (window.ytcfg) {
                    if (typeof window.ytcfg.get === "function") {
                        ytcfgId = window.ytcfg.get("CHANNEL_ID") || null;
                    }
                    if (!ytcfgId && window.ytcfg.data_ && window.ytcfg.data_.CHANNEL_ID) {
                        ytcfgId = window.ytcfg.data_.CHANNEL_ID;
                    }
                }
                return { name: name || null, ytcfgId: ytcfgId || null };
            }"""
        )
        if isinstance(ident, dict):
            raw_name = ident.get("name")
            if isinstance(raw_name, str) and raw_name.strip():
                cname = re.sub(r"\s+", " ", raw_name.strip())
            raw_ytcfg = ident.get("ytcfgId")
            if isinstance(raw_ytcfg, str) and raw_ytcfg.strip():
                ytcfg_cid = raw_ytcfg.strip()
    except Exception:
        pass
    return (url_cid or ytcfg_cid), cname


def _read_active_studio_identity(
    page: Any,
    timeout_s: float = 20.0,
    debug_dir: Path = DEBUG_DIR,
    *,
    require_name: bool = True,
) -> tuple[str | None, str | None]:
    deadline = time.monotonic() + timeout_s
    last_cid: str | None = None
    last_cname: str | None = None
    while time.monotonic() < deadline:
        _dismiss_unsupported_browser_banner(page)
        kind, detail = _detect_profile_blocker(page)
        if kind == "needs_login":
            save_debug_screenshot(page, "needs-login", debug_dir)
            raise LoginRequiredError(detail)
        if kind == "challenge":
            save_debug_screenshot(page, "challenge", debug_dir)
            raise ChallengeBlockedError(detail)

        url = _safe_page_url(page)
        if "studio.youtube.com" in url:
            cid, cname = _read_studio_channel_snapshot(page)
            if cid:
                last_cid = cid
            if cname:
                last_cname = cname
            if cid and (cname or not require_name):
                return cid, cname
        page.wait_for_timeout(400)
    return last_cid, last_cname


def ensure_target_channel_active(
    page: Any,
    *,
    target_channel_id: str | None = DEFAULT_TARGET_CHANNEL_ID,
    target_channel_name: str | None = DEFAULT_TARGET_CHANNEL_NAME,
    forbidden_channel_ids: Sequence[str] = DEFAULT_FORBIDDEN_CHANNEL_IDS,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Verify active YouTube Studio channel; switch via ``channel_switcher`` if needed, and hard-guard."""
    if "studio.youtube.com" not in _safe_page_url(page):
        _navigate_studio(page, YOUTUBE_HOME_URL)

    expect_name = bool(target_channel_name and target_channel_name.strip())
    cid, cname = _read_active_studio_identity(
        page,
        timeout_s=15.0,
        debug_dir=debug_dir,
        require_name=expect_name,
    )

    forbidden = {str(x).strip() for x in (forbidden_channel_ids or ()) if str(x).strip()}
    forbidden.update(DEFAULT_FORBIDDEN_CHANNEL_IDS)
    expected_id = (target_channel_id or "").strip()
    expected_name = re.sub(r"\s+", " ", (target_channel_name or "").strip()).casefold()
    norm_cname = re.sub(r"\s+", " ", (cname or "").strip()).casefold()

    needs_switch = (
        not cid
        or cid in forbidden
        or bool(expected_id and cid != expected_id)
        or bool(expected_name and norm_cname != expected_name)
    )

    switched = False
    if needs_switch:
        _log(
            f"Active Studio channel is {cname!r} ({cid!r}); expected {target_channel_name!r} "
            f"({expected_id!r}). Switching via {CHANNEL_SWITCHER_URL} ..."
        )
        _navigate_studio(page, CHANNEL_SWITCHER_URL)
        try:
            page.wait_for_load_state("networkidle", timeout=8_000)
        except Exception:
            pass
        page.wait_for_timeout(1_200)
        kind, detail = _detect_profile_blocker(page)
        if kind == "needs_login":
            save_debug_screenshot(page, "needs-login", debug_dir)
            raise LoginRequiredError(detail)
        if kind == "challenge":
            save_debug_screenshot(page, "challenge", debug_dir)
            raise ChallengeBlockedError(detail)

        patterns = [
            re.escape(val.strip())
            for val in (target_channel_name, expected_id)
            if val and val.strip()
        ]
        target_locators: list[Any] = []
        if expected_id:
            target_locators.append(page.locator(f"a[href*='{expected_id}']").first)
        if patterns:
            target_pat = re.compile("|".join(patterns), flags=re.IGNORECASE)
            target_locators.extend([
                page.locator("ytd-account-item-renderer").filter(has_text=target_pat).first,
                page.locator("tp-yt-paper-item, a").filter(has_text=target_pat).first,
                page.get_by_text(target_pat).first,
            ])

        clicked = _click_first_visible(target_locators, timeout_ms=8_000) if target_locators else False
        if not clicked:
            save_debug_screenshot(page, "channel-switcher-not-found", debug_dir)
            raise ChannelGuardError(
                f"Channel Guard BLOCKED: could not find target channel {target_channel_name!r} "
                f"({expected_id}) on {CHANNEL_SWITCHER_URL}."
            )

        switched = True
        page.wait_for_timeout(2_500)
        try:
            page.wait_for_load_state("networkidle", timeout=8_000)
        except Exception:
            pass
        if "studio.youtube.com" not in _safe_page_url(page):
            _navigate_studio(page, YOUTUBE_HOME_URL)
        cid, cname = _read_active_studio_identity(
            page,
            timeout_s=25.0,
            debug_dir=debug_dir,
            require_name=expect_name,
        )

    info = verify_channel_guard(
        active_channel_id=cid,
        active_channel_name=cname,
        target_channel_id=target_channel_id,
        target_channel_name=target_channel_name,
        forbidden_channel_ids=forbidden_channel_ids,
    )
    info["switched"] = switched
    return info


def _verify_active_channel_on_page(
    page: Any,
    job: UploadJob,
    *,
    stage: str,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Re-verify Studio URL and #entity-name right before mutating actions."""
    cid, cname = _read_studio_channel_snapshot(page)
    try:
        return verify_channel_guard(
            active_channel_id=cid,
            active_channel_name=cname,
            target_channel_id=job.target_channel_id,
            target_channel_name=job.target_channel_name,
            forbidden_channel_ids=job.forbidden_channel_ids,
        )
    except ChannelGuardError:
        save_debug_screenshot(page, f"channel-guard-{stage}", debug_dir)
        raise


def _verify_video_route_channel_guard(
    page: Any,
    job: UploadJob,
    *,
    stage: str,
    debug_dir: Path = DEBUG_DIR,
) -> None:
    """Enforce Channel Guard on /video/<id>/(edit|translations) routes."""
    url = _safe_page_url(page)
    forbidden = {str(x).strip() for x in (job.forbidden_channel_ids or ()) if str(x).strip()}
    forbidden.update(DEFAULT_FORBIDDEN_CHANNEL_IDS)
    for fid in forbidden:
        if fid and fid in url:
            save_debug_screenshot(page, f"channel-guard-{stage}", debug_dir)
            raise ChannelGuardError(
                f"Channel Guard BLOCKED at {stage}: forbidden channel ID {fid!r} detected in URL {url!r}."
            )

    cid, cname = _read_studio_channel_snapshot(page)
    is_video_route = "/video/" in url
    # On /video/<id>/(edit|translations), Studio's #entity-name shows the video's title
    # rather than the channel name, so guard checks on video routes rely on channel_id.
    effective_cname = None if is_video_route else cname
    effective_target_name = None if (is_video_route or not effective_cname) else job.target_channel_name
    try:
        if cid:
            verify_channel_guard(
                active_channel_id=cid,
                active_channel_name=effective_cname,
                target_channel_id=job.target_channel_id,
                target_channel_name=effective_target_name,
                forbidden_channel_ids=job.forbidden_channel_ids,
            )
        elif effective_cname and job.target_channel_name:
            expected_name = re.sub(r"\s+", " ", job.target_channel_name.strip()).casefold()
            actual_name = re.sub(r"\s+", " ", effective_cname.strip()).casefold()
            if actual_name != expected_name:
                raise ChannelGuardError(
                    f"Channel Guard BLOCKED at {stage}: active channel name {effective_cname!r} "
                    f"does not match target_channel_name={job.target_channel_name!r}."
                )
    except ChannelGuardError:
        save_debug_screenshot(page, f"channel-guard-{stage}", debug_dir)
        raise


def open_youtube_studio_and_verify(
    page: Any,
    timeout_s: float = 25.0,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Open YouTube Studio, fail-fast on login/challenge, and confirm UI readiness."""
    _navigate_studio(page, YOUTUBE_HOME_URL)

    deadline = time.monotonic() + timeout_s
    last_blocker = ("ok", "")
    while time.monotonic() < deadline:
        _dismiss_unsupported_browser_banner(page)
        kind, detail = _detect_profile_blocker(page)
        last_blocker = (kind, detail)
        if kind == "needs_login":
            save_debug_screenshot(page, "needs-login", debug_dir)
            raise LoginRequiredError(detail)
        if kind == "challenge":
            save_debug_screenshot(page, "challenge", debug_dir)
            raise ChallengeBlockedError(detail)

        url = _safe_page_url(page)
        if kind == "ok" and "studio.youtube.com" in url and _studio_controls_visible(page):
            cid, cname = _read_studio_channel_snapshot(page)
            return {
                "status": "ready",
                "url": url,
                "channel_id": cid or _extract_channel_id_from_url(url),
                "channel_name": cname,
            }

        page.wait_for_timeout(500)

    shot = save_debug_screenshot(page, "studio-not-ready", debug_dir)
    raise RuntimeError(
        f"YouTube Studio did not become ready within {timeout_s}s at {_safe_page_url(page)} "
        f"(last_state={last_blocker[0]} {last_blocker[1]}){f' screenshot={shot}' if shot else ''}."
    )


def _has_upload_surface(page: Any) -> bool:
    for loc in (
        page.locator("ytcp-uploads-dialog input[type='file'], ytcp-video-upload-dialog input[type='file']").first,
        page.locator("#select-files-button").first,
        page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").filter(
            has_text=re.compile(r"select files|drag and drop video|tải video|chọn tệp", re.IGNORECASE)
        ).first,
    ):
        if _is_visible_locator(loc, timeout_ms=300):
            return True
    try:
        return page.locator("ytcp-uploads-dialog input[type='file'], ytcp-video-upload-dialog input[type='file']").count() > 0
    except Exception:
        return False


def open_upload_dialog(
    page: Any,
    debug_dir: Path = DEBUG_DIR,
    channel_id: str | None = None,
) -> str:
    """Open YouTube Studio's upload dialog via Create -> Upload videos (preferred over ?d=ud)."""
    if _has_upload_surface(page):
        return "already_open"

    create_re = re.compile(r"^(create|tạo)$", flags=re.IGNORECASE)
    upload_re = re.compile(r"upload videos?|upload video|tải video lên|tải video", flags=re.IGNORECASE)

    for _attempt in range(3):
        # 1. Try direct quick-upload icon if visible on dashboard
        if _click_first_visible([page.locator("#upload-icon, ytcp-icon-button#upload-icon").first], timeout_ms=2_000):
            page.wait_for_timeout(600)
            if _has_upload_surface(page):
                return "upload_icon"

        # 2. Try Create -> Upload videos menu
        clicked_create = _click_first_visible([
            page.locator("ytcp-button#create-icon, #create-icon").first,
            page.get_by_role("button", name=create_re).first,
            page.locator("ytcp-button").filter(has_text=create_re).first,
        ], timeout_ms=3_000)
        if clicked_create:
            page.wait_for_timeout(400)
            _click_first_visible([
                page.locator("tp-yt-paper-item#text-item-0").filter(has_text=upload_re).first,
                page.locator("tp-yt-paper-item#text-item-0").first,
                page.get_by_role("menuitem", name=upload_re).first,
                page.locator("tp-yt-paper-item, [role='menuitem']").filter(has_text=upload_re).first,
            ], timeout_ms=3_000)

        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            kind, detail = _detect_profile_blocker(page)
            if kind == "needs_login":
                raise LoginRequiredError(detail)
            if kind == "challenge":
                raise ChallengeBlockedError(detail)
            if _has_upload_surface(page):
                return "create_menu"
            page.wait_for_timeout(300)

    # 3. Last-resort fallback to direct upload URL
    fallback_url = (
        f"https://studio.youtube.com/channel/{channel_id.strip()}/videos/upload?d=ud"
        if channel_id and channel_id.strip()
        else YOUTUBE_UPLOAD_URL
    )
    _navigate_studio(page, fallback_url)
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        kind, detail = _detect_profile_blocker(page)
        if kind == "needs_login":
            raise LoginRequiredError(detail)
        if kind == "challenge":
            raise ChallengeBlockedError(detail)
        if _has_upload_surface(page):
            return "direct_url"
        page.wait_for_timeout(300)

    shot = save_debug_screenshot(page, "open-upload-dialog", debug_dir)
    raise RuntimeError(f"Could not open YouTube upload dialog at {_safe_page_url(page)}{f' (screenshot={shot})' if shot else ''}")


CDP_FILE_TRANSFER_THRESHOLD_BYTES = 45 * 1024 * 1024


def _set_input_files_cdp(page: Any, selectors: Sequence[str], file_path: Path) -> bool:
    """Attach a local file directly via CDP ``DOM.setFileInputFiles`` (bypasses Playwright's 50 MB CDP cap)."""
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
                const el = document.querySelector(sel);
                if (el) return el;
            }} catch (_) {{}}
        }}
        const dlg = document.querySelector("ytcp-uploads-dialog, ytcp-video-upload-dialog") || document.body;
        return deepFind(dlg, (el) => el.tagName === "INPUT" && (el.type || "").toLowerCase() === "file")
            || deepFind(document.body, (el) => el.tagName === "INPUT" && (el.type || "").toLowerCase() === "file");
    }})()"""

    cdp = ctx.new_cdp_session(page)
    try:
        cdp.send("DOM.enable")
        eval_res = cdp.send("Runtime.evaluate", {"expression": js_expr, "returnByValue": False})
        obj_id = ((eval_res or {}).get("result") or {}).get("objectId")
        if not obj_id:
            return False
        desc = cdp.send("DOM.describeNode", {"objectId": obj_id})
        bnid = ((desc or {}).get("node") or {}).get("backendNodeId")
        if not bnid:
            return False
        cdp.send("DOM.setFileInputFiles", {"files": [resolved], "backendNodeId": bnid})
        return True
    finally:
        try:
            cdp.detach()
        except Exception:
            pass


def _attach_video_file(page: Any, video_path: Path) -> None:
    selectors = (
        "ytcp-uploads-dialog input[type='file'][accept*='video']",
        "ytcp-uploads-dialog input[type='file'][accept*='.mp4']",
        "ytcp-video-upload-dialog input[type='file'][accept*='video']",
        "ytcp-uploads-dialog input[type='file']",
        "input[type='file']",
    )
    file_size = video_path.stat().st_size if video_path.is_file() else 0
    if file_size >= CDP_FILE_TRANSFER_THRESHOLD_BYTES and _set_input_files_cdp(page, selectors, video_path):
        return

    saw_50mb_limit = False
    for selector in selectors:
        loc = page.locator(selector).first
        try:
            if loc.count() > 0:
                loc.set_input_files(str(video_path), timeout=15_000)
                return
        except Exception as exc:
            if "50mb" in str(exc).lower() or "co-located" in str(exc).lower():
                saw_50mb_limit = True
            continue

    if saw_50mb_limit or file_size >= CDP_FILE_TRANSFER_THRESHOLD_BYTES:
        if _set_input_files_cdp(page, selectors, video_path):
            return

    if file_size < CDP_FILE_TRANSFER_THRESHOLD_BYTES:
        select_btn = page.locator("#select-files-button").first
        if _is_visible_locator(select_btn, timeout_ms=2_000):
            with page.expect_file_chooser(timeout=8_000) as fc_info:
                select_btn.click(timeout=5_000)
            fc_info.value.set_files(str(video_path))
            return

    raise RuntimeError(f"Could not locate video file input inside upload dialog at {_safe_page_url(page)}")


def _wait_for_details_surface(page: Any, timeout_s: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        kind, detail = _detect_profile_blocker(page)
        if kind == "needs_login":
            raise LoginRequiredError(detail)
        if kind == "challenge":
            raise ChallengeBlockedError(detail)
        for loc in (
            page.locator("#title-textarea #textbox").first,
            page.locator("#title-textarea [contenteditable='true']").first,
            page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").get_by_role(
                "textbox", name=re.compile(r"title|tiêu đề", re.IGNORECASE)
            ).first,
        ):
            if _is_visible_locator(loc, timeout_ms=400):
                return
        page.wait_for_timeout(500)
    raise RuntimeError("Timed out waiting for YouTube upload details form to appear.")


def _fill_contenteditable(page: Any, locators: list[Any], value: str, field_name: str) -> None:
    if not value:
        return
    select_all = "Meta+A" if sys.platform == "darwin" else "Control+A"
    for loc in locators:
        if not _is_visible_locator(loc, timeout_ms=800):
            continue
        try:
            loc.scroll_into_view_if_needed(timeout=2_000)
        except Exception:
            pass
        try:
            loc.click(timeout=5_000)
            loc.press(select_all, timeout=2_000)
            loc.press("Backspace", timeout=2_000)
            loc.fill(value, timeout=10_000)
            return
        except Exception:
            try:
                loc.click(timeout=5_000)
                loc.press(select_all, timeout=2_000)
                loc.press("Backspace", timeout=2_000)
                page.keyboard.insert_text(value)
                return
            except Exception:
                continue
    raise RuntimeError(f"Could not fill YouTube {field_name} field.")


def _fill_title_and_description(page: Any, job: UploadJob) -> None:
    title_locators = [
        page.locator("#title-textarea #textbox").first,
        page.locator("ytcp-uploads-dialog ytcp-social-suggestions-textbox#title-textarea #textbox").first,
        page.locator("#title-textarea [contenteditable='true']").first,
        page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").get_by_role(
            "textbox", name=re.compile(r"title|tiêu đề", re.IGNORECASE)
        ).first,
    ]
    _fill_contenteditable(page, title_locators, job.title, "title")

    if job.description:
        desc_locators = [
            page.locator("#description-textarea #textbox").first,
            page.locator("ytcp-uploads-dialog ytcp-social-suggestions-textbox#description-textarea #textbox").first,
            page.locator("#description-textarea [contenteditable='true']").first,
            page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").get_by_role(
                "textbox", name=re.compile(r"description|mô tả", re.IGNORECASE)
            ).first,
        ]
        _fill_contenteditable(page, desc_locators, job.description, "description")


def _validate_thumbnail_file(thumbnail_path: Path) -> int:
    if not thumbnail_path.is_file():
        raise FileNotFoundError(f"Thumbnail file not found: {thumbnail_path}")
    size = thumbnail_path.stat().st_size
    if size <= 0:
        raise ValueError(f"Thumbnail file is empty (0 bytes): {thumbnail_path}")
    if size > MAX_THUMBNAIL_BYTES:
        raise NonRetryableUploadError(
            f"Thumbnail file exceeds YouTube {MAX_THUMBNAIL_BYTES:,}-byte (2 MB) limit "
            f"({size:,} bytes): {thumbnail_path}"
        )
    return size


def _inspect_custom_thumbnail_state(
    page: Any,
    *,
    previous_src: str = "",
    require_change: bool = False,
) -> dict[str, Any]:
    """Read custom thumbnail preview status, rejection errors, and phone prompts."""
    res = page.evaluate(
        """([prevSrc, requireChange]) => {
            const doc = globalThis.document;
            if (!doc) return { status: "unmocked" };
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
            };
            const phonePat = /verify your phone number|add custom thumbnails|xác minh số điện thoại|hình thu nhỏ (?:tuỳ|tùy) chỉnh/i;
            const rejectPat = /bigger than 2\\s*mb|larger than 2\\s*mb|exceeds.*2\\s*mb|lớn hơn 2\\s*mb|vượt quá 2\\s*mb|file is too big|invalid image|không thể tải hình thu nhỏ|tệp quá lớn/i;
            const dialogs = Array.from(doc.querySelectorAll("tp-yt-paper-dialog, ytcp-dialog, [role='dialog']"));
            for (const d of dialogs) {
                if (d.closest("ytcp-uploads-dialog, ytcp-video-upload-dialog")) continue;
                if (visible(d) && phonePat.test(d.textContent || "")) {
                    return { status: "phone_verification" };
                }
            }
            const errContainers = Array.from(doc.querySelectorAll(
                "ytcp-thumbnail-uploader, ytcp-video-thumbnail-uploader, ytcp-thumbnail-editor, tp-yt-paper-toast, ytcp-toast, .error-message, [role='alert']"
            )).filter(visible);
            for (const el of errContainers) {
                const txt = (el.innerText || el.textContent || "").replace(/\\s+/g, " ").trim();
                if (rejectPat.test(txt)) {
                    return { status: "rejected", error: txt.slice(0, 240) };
                }
            }
            const uploaders = Array.from(doc.querySelectorAll(
                "ytcp-video-thumbnail-uploader, ytcp-thumbnail-uploader, ytcp-thumbnail-editor, ytcp-still-cell"
            ));
            for (const up of uploaders) {
                if (!visible(up)) continue;
                const selectBtn = up.querySelector("button#select-button");
                const selectVisible = Boolean(selectBtn && visible(selectBtn));
                const imgs = Array.from(up.querySelectorAll("img"));
                for (const img of imgs) {
                    const src = (img.getAttribute("src") || img.currentSrc || "").trim();
                    if (!src || /default_thumbnail|no_thumbnail|placeholder/i.test(src)) continue;
                    const isLocalPreview = /^(?:data:image|blob:)/i.test(src);
                    if (selectVisible && !isLocalPreview) continue;
                    if (requireChange && !isLocalPreview && (!prevSrc || src === prevSrc)) continue;
                    const w = Number(img.naturalWidth || 0);
                    const h = Number(img.naturalHeight || 0);
                    if (img.complete && w > 0 && h > 0) {
                        return { status: "ok", naturalWidth: w, naturalHeight: h, src: src.slice(0, 160) };
                    }
                }
            }
            return { status: "pending", naturalWidth: 0, naturalHeight: 0 };
        }""",
        [previous_src, require_change],
    )
    return res if isinstance(res, dict) else {"status": "unmocked"}


def _upload_thumbnail(
    page: Any,
    thumbnail_path: Path,
    *,
    scope_prefix: str = "ytcp-uploads-dialog, ytcp-video-upload-dialog",
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    _validate_thumbnail_file(thumbnail_path)

    prev_state = _inspect_custom_thumbnail_state(page)
    prev_src = str(prev_state.get("src") or "")
    is_edit_surface = "ytcp-video-thumbnail-uploader" in scope_prefix or "ytcp-thumbnail-editor" in scope_prefix

    attached = False
    # Branch 1: Active A/B thumbnail experiment (#thumbnail-experiment-editor) -> Options -> Upload file -> Continue.
    ab_opts = page.locator("#thumbnail-experiment-editor #options-button button, #thumbnail-experiment-editor #options-button").first
    if is_edit_surface and _is_visible_locator(ab_opts, timeout_ms=400):
        try:
            page.evaluate("document.querySelector('#thumbnail-experiment-editor')?.scrollIntoView({block: 'center'})")
            page.wait_for_timeout(300)
            page.evaluate("""() => {
                const btn = document.querySelector('#thumbnail-experiment-editor #options-button button, #thumbnail-experiment-editor #options-button');
                if (btn) btn.click();
            }""")
            page.wait_for_timeout(500)
            up_re = re.compile(r"^(upload file|tải tệp lên)$", flags=re.IGNORECASE)
            up_item = page.locator("tp-yt-paper-item, [role='menuitem']").filter(has_text=up_re).last
            if _is_visible_locator(up_item, timeout_ms=1_500):
                up_item.click(timeout=3_000)
                page.wait_for_timeout(700)
                cont_re = re.compile(r"^(continue|tiếp tục)$", flags=re.IGNORECASE)
                conf_btn = page.locator(
                    "ytcp-confirmation-dialog #confirm-button button, ytcp-confirmation-dialog #confirm-button, "
                    "tp-yt-paper-dialog #confirm-button button"
                ).filter(has_text=cont_re).last
                if _is_visible_locator(conf_btn, timeout_ms=2_000):
                    try:
                        with page.expect_file_chooser(timeout=4_000) as fc_info:
                            conf_btn.click(timeout=3_000)
                        fc_info.value.set_files(str(thumbnail_path))
                        attached = True
                        page.wait_for_timeout(800)
                    except Exception:
                        page.wait_for_timeout(800)
                    # Clean up any lingering confirmation dialog / overlay backdrop so Save isn't intercepted.
                    try:
                        backdrop = page.locator("tp-yt-iron-overlay-backdrop.opened, ytcp-confirmation-dialog[opened]").first
                        if _is_visible_locator(backdrop, timeout_ms=250):
                            try:
                                page.keyboard.press("Escape")
                            except Exception:
                                pass
                            page.wait_for_timeout(300)
                        if _is_visible_locator(backdrop, timeout_ms=200):
                            page.evaluate("""() => {
                                document.querySelectorAll('ytcp-confirmation-dialog tp-yt-paper-dialog, tp-yt-paper-dialog[opened]').forEach(d => {
                                    if (typeof d.close === 'function') d.close();
                                });
                                document.querySelectorAll('tp-yt-iron-overlay-backdrop.opened').forEach(b => {
                                    b.classList.remove('opened');
                                    b.removeAttribute('opened');
                                    b.style.display = 'none';
                                });
                            }""")
                            page.wait_for_timeout(300)
                    except Exception:
                        pass
                    if not attached:
                        page.wait_for_timeout(1_500)
        except Exception:
            attached = False

    # Branch 2: Existing custom thumbnail on /edit (#select-button hidden, ytcp-thumbnail-editor #options-button visible).
    if not attached and is_edit_surface:
        sel_btn = page.locator("ytcp-thumbnail-editor button#select-button").first
        ed_opts = page.locator("ytcp-thumbnail-editor #options-button button, ytcp-thumbnail-editor #options-button").first
        if not _is_visible_locator(sel_btn, timeout_ms=300) and _is_visible_locator(ed_opts, timeout_ms=400):
            try:
                page.evaluate("document.querySelector('ytcp-thumbnail-editor')?.scrollIntoView({block: 'center'})")
                page.wait_for_timeout(300)
                page.evaluate("""() => {
                    const btn = document.querySelector('ytcp-thumbnail-editor #options-button button, ytcp-thumbnail-editor #options-button');
                    if (btn) btn.click();
                }""")
                page.wait_for_timeout(500)
                change_re = re.compile(r"^(change|thay đổi)$", flags=re.IGNORECASE)
                change_item = page.locator("tp-yt-paper-item, [role='menuitem']").filter(has_text=change_re).last
                if _is_visible_locator(change_item, timeout_ms=2_000):
                    with page.expect_file_chooser(timeout=5_000) as fc_info:
                        change_item.click(timeout=3_000)
                    fc_info.value.set_files(str(thumbnail_path))
                    attached = True
                    page.wait_for_timeout(800)
            except Exception:
                attached = False

    # Branch 3: Standard fresh upload input#file-loader or #select-button.
    if not attached:
        file_selectors = [
            "ytcp-uploads-dialog ytcp-thumbnail-uploader input#file-loader[accept*='image']",
            "ytcp-uploads-dialog ytcp-thumbnail-uploader #file-loader input[type='file']",
            "ytcp-uploads-dialog input[type='file'][accept*='image']",
            "ytcp-video-upload-dialog input[type='file'][accept*='image']",
            "ytcp-video-thumbnail-uploader input#file-loader[accept*='image']",
            "ytcp-thumbnail-uploader input#file-loader[accept*='image']",
            "ytcp-video-thumbnail-uploader input[type='file'], ytcp-thumbnail-uploader input[type='file']",
        ]
        for selector in file_selectors:
            loc = page.locator(selector).first
            try:
                if loc.count() > 0:
                    loc.set_input_files(str(thumbnail_path), timeout=10_000)
                    page.wait_for_timeout(800)
                    attached = True
                    break
            except Exception:
                continue

    if not attached:
        picker_locators = [
            page.locator("ytcp-uploads-dialog ytcp-thumbnail-uploader button#select-button").first,
            page.locator("ytcp-video-thumbnail-uploader button#select-button, ytcp-thumbnail-uploader button#select-button, ytcp-thumbnail-editor button#select-button").first,
            page.locator(scope_prefix).get_by_role(
                "button", name=re.compile(r"upload thumbnail|upload file|tải hình thu nhỏ|tải tệp lên", re.IGNORECASE)
            ).first,
        ]
        for picker in picker_locators:
            if not _is_visible_locator(picker, timeout_ms=500):
                continue
            try:
                with page.expect_file_chooser(timeout=5_000) as fc_info:
                    picker.click(timeout=5_000)
                fc_info.value.set_files(str(thumbnail_path))
                attached = True
                break
            except Exception:
                continue

    if not attached:
        raise RuntimeError("Could not find YouTube thumbnail upload input or button.")

    # Verify preview image loaded cleanly (naturalWidth > 0) and no size rejection / phone prompt occurred.
    require_change = bool(is_edit_surface and prev_src)
    deadline = time.monotonic() + 12.0
    last_state: dict[str, Any] = {"status": "pending"}
    while time.monotonic() < deadline:
        last_state = _inspect_custom_thumbnail_state(
            page,
            previous_src=prev_src,
            require_change=require_change,
        )
        st = last_state.get("status")
        if st == "phone_verification":
            save_debug_screenshot(page, "thumbnail-phone-verification", debug_dir)
            raise NonRetryableUploadError(
                "YouTube custom thumbnails require phone verification on this channel."
            )
        if st == "rejected":
            save_debug_screenshot(page, "thumbnail-rejected", debug_dir)
            raise NonRetryableUploadError(
                f"YouTube rejected custom thumbnail {thumbnail_path}: {last_state.get('error', 'unknown error')}"
            )
        if st in ("ok", "unmocked"):
            return last_state
        page.wait_for_timeout(400)

    save_debug_screenshot(page, "thumbnail-readback-failed", debug_dir)
    raise RuntimeError(
        f"Custom thumbnail preview readback failed (naturalWidth <= 0) for {thumbnail_path}: {last_state}"
    )


def _upload_thumbnail_on_edit(
    page: Any,
    video_id: str,
    thumbnail_path: Path,
    *,
    job: UploadJob,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Upload ``thumbnail_path`` on ``/video/<video_id>/edit``, save, reload, and verify."""
    thumb_bytes = _validate_thumbnail_file(thumbnail_path)
    edit_url = f"https://studio.youtube.com/video/{video_id}/edit"
    _navigate_studio(page, edit_url)

    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        if _is_visible_locator(
            page.locator("ytcp-video-thumbnail-uploader, ytcp-thumbnail-uploader, #still-picker").first,
            timeout_ms=400,
        ):
            break
        page.wait_for_timeout(300)

    _verify_video_route_channel_guard(
        page,
        job,
        stage="before-edit-thumbnail",
        debug_dir=debug_dir,
    )

    _upload_thumbnail(
        page,
        thumbnail_path,
        scope_prefix="ytcp-video-thumbnail-uploader, ytcp-thumbnail-uploader, body",
        debug_dir=debug_dir,
    )

    save_re = re.compile(r"^(save|lưu)$", flags=re.IGNORECASE)
    save_candidates = [
        page.locator("ytcp-button#save").first,
        page.get_by_role("button", name=save_re).first,
        page.locator("ytcp-button, button").filter(has_text=save_re).last,
    ]
    save_clicked = False
    save_deadline = time.monotonic() + 6.0
    while time.monotonic() < save_deadline and not save_clicked:
        for btn in save_candidates:
            if not _is_visible_locator(btn, timeout_ms=300):
                continue
            try:
                if btn.get_attribute("aria-disabled") == "true":
                    continue
            except Exception:
                pass
            try:
                btn.click(timeout=3_000)
                save_clicked = True
                break
            except Exception:
                continue
        if not save_clicked:
            page.wait_for_timeout(250)

    if not save_clicked:
        raise RuntimeError(f"Save/Lưu button stayed disabled after uploading thumbnail for {video_id}.")

    done_deadline = time.monotonic() + 10.0
    while time.monotonic() < done_deadline:
        save_btn = page.locator("ytcp-button#save").first
        try:
            if not _is_visible_locator(save_btn, timeout_ms=200) or save_btn.get_attribute("aria-disabled") == "true":
                break
        except Exception:
            pass
        page.wait_for_timeout(300)
    page.wait_for_timeout(800)

    page.reload(wait_until="domcontentloaded", timeout=30_000)
    page.wait_for_timeout(2_500)
    _verify_video_route_channel_guard(
        page,
        job,
        stage="after-edit-thumbnail-reload",
        debug_dir=debug_dir,
    )
    readback = _inspect_custom_thumbnail_state(page)
    if readback.get("status") not in ("ok", "unmocked") or (
        readback.get("status") == "ok" and int(readback.get("naturalWidth") or 0) <= 0
    ):
        save_debug_screenshot(page, f"thumbnail-reload-missing-{video_id}", debug_dir)
        raise RuntimeError(
            f"Thumbnail reload readback failed for {video_id} after Save: {readback}"
        )
    return {
        "status": "thumbnail_updated",
        "video_id": video_id,
        "thumbnail_path": str(thumbnail_path),
        "thumbnail_bytes": thumb_bytes,
        "natural_width": readback.get("naturalWidth"),
        "natural_height": readback.get("naturalHeight"),
        "src": readback.get("src"),
    }


def _select_not_made_for_kids(page: Any) -> None:
    selected = page.evaluate(
        """() => {
            const noPat = /^(no,?\\s*(it'?s\\s*)?not made for kids|not made for kids|không,?\\s*nội dung này không dành cho trẻ em)/i;
            const yesPat = /^(yes,?\\s*(it'?s\\s*)?made for kids|có,?\\s*nội dung này dành cho trẻ em)/i;
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
            };
            const scope = Array.from(document.querySelectorAll(
                "ytcp-uploads-dialog tp-yt-paper-dialog#dialog, ytcp-video-upload-dialog tp-yt-paper-dialog#dialog, ytcp-uploads-dialog, ytcp-video-upload-dialog"
            )).find(visible) || document.body;
            const candidates = Array.from(scope.querySelectorAll("tp-yt-paper-radio-button, [role='radio'], label, ytcp-radio-button"))
                .filter(visible);
            for (const el of candidates) {
                const txt = [el.textContent || "", el.getAttribute("aria-label") || ""].join(" ").replace(/\\s+/g, " ").trim();
                if (noPat.test(txt) && !yesPat.test(txt)) {
                    el.scrollIntoView({ block: "center", inline: "center" });
                    el.click();
                    return true;
                }
            }
            return false;
        }"""
    )
    if selected:
        page.wait_for_timeout(400)
        return

    not_kids_re = re.compile(
        r"no,?\s*(?:it'?s\s*)?not made for kids|not made for kids|không,?\s*nội dung này không dành cho trẻ em",
        flags=re.IGNORECASE,
    )
    if not _click_first_visible([
        page.get_by_role("radio", name=not_kids_re).first,
        page.locator("tp-yt-paper-radio-button").filter(has_text=not_kids_re).first,
    ], timeout_ms=5_000):
        raise RuntimeError("Could not select 'No, it's not made for kids' audience option.")


_PLAYLIST_PLACEHOLDER_RE = re.compile(
    r"^(select|chọn|select playlists?|chọn danh sách phát)$",
    flags=re.IGNORECASE,
)


def _read_playlist_trigger_text(page: Any) -> str:
    """Return normalized text currently displayed on the Playlists dropdown trigger."""
    for sel in (
        "ytcp-video-metadata-playlists ytcp-text-dropdown-trigger",
        "ytcp-video-metadata-playlists ytcp-dropdown-trigger",
        "ytcp-video-metadata-playlists .dropdown-trigger-text",
        "ytcp-video-metadata-playlists",
    ):
        loc = page.locator(sel).first
        if not _is_visible_locator(loc, timeout_ms=400):
            continue
        try:
            txt = re.sub(r"\s+", " ", (loc.inner_text() or "").strip())
        except Exception:
            txt = ""
        if txt:
            return txt
    return ""


def _is_playlist_chip_confirmed(chip_text: str, playlist_name: str) -> bool:
    norm_chip = re.sub(r"\s+", " ", (chip_text or "").strip())
    norm_target = re.sub(r"\s+", " ", (playlist_name or "").strip())
    if not norm_chip or not norm_target:
        return False
    if _PLAYLIST_PLACEHOLDER_RE.match(norm_chip):
        return False
    return norm_target.casefold() in norm_chip.casefold()


def _verify_playlist_chip(page: Any, playlist_name: str) -> tuple[bool, str]:
    chip = _read_playlist_trigger_text(page)
    return _is_playlist_chip_confirmed(chip, playlist_name), chip


def _select_or_create_playlist(
    page: Any,
    playlist_name: str,
    *,
    playlist_id: str | None = None,
    allow_create_playlist: bool = False,
) -> str | None:
    """Select an existing playlist (or create it when ``allow_create_playlist=True``).

    Returns a warning message on non-critical failure, or None on success.
    """
    target = unicodedata.normalize("NFC", re.sub(r"\s+", " ", (playlist_name or "").strip()))
    target_id = (playlist_id or "").strip()
    if not target:
        return None

    try:
        triggers = [
            page.locator(
                "ytcp-uploads-dialog ytcp-video-metadata-playlists ytcp-text-dropdown-trigger, "
                "ytcp-video-upload-dialog ytcp-video-metadata-playlists ytcp-text-dropdown-trigger"
            ).first,
            page.locator(
                "ytcp-video-metadata-playlists #trigger, "
                "ytcp-video-metadata-playlists ytcp-text-dropdown-trigger, "
                "ytcp-video-metadata-playlists ytcp-dropdown-trigger"
            ).first,
            page.locator("#playlists-section ytcp-text-dropdown-trigger").first,
            page.locator("ytcp-video-metadata-playlists").first,
        ]
        if not _click_first_visible(triggers, timeout_ms=4_000):
            return f"Playlist dropdown trigger not visible; skipped adding to {target!r}."

        page.wait_for_timeout(500)
        dlg_selector = (
            "ytcp-playlist-dialog tp-yt-paper-dialog#dialog, "
            "ytcp-playlist-dialog tp-yt-paper-dialog, "
            "ytcp-playlist-dialog, tp-yt-paper-dialog, ytcp-dialog"
        )
        dlg_re = re.compile(
            r"new playlist|danh sách phát mới|select playlists?|chọn danh sách phát|done|xong",
            flags=re.IGNORECASE,
        )
        playlist_dlg = page.locator(dlg_selector).filter(has_text=dlg_re).last
        if not _is_visible_locator(playlist_dlg, timeout_ms=4_000):
            playlist_dlg = page.locator(
                "ytcp-playlist-dialog tp-yt-paper-dialog#dialog, ytcp-playlist-dialog"
            ).first
        if not _is_visible_locator(playlist_dlg, timeout_ms=2_000):
            page.keyboard.press("Escape")
            return f"Playlist selection dialog did not open for {target!r}."

        # Wait up to 6s for lazy Polymer playlist dialog spinner to finish and checkboxes/empty state to render.
        items_deadline = time.monotonic() + 6.0
        while time.monotonic() < items_deadline:
            spinner_vis = _is_visible_locator(
                page.locator("tp-yt-paper-spinner-lite, tp-yt-paper-spinner, [role='progressbar']").first,
                timeout_ms=150,
            )
            has_items = _is_visible_locator(
                playlist_dlg.locator("label, ytcp-checkbox-lit").first,
                timeout_ms=150,
            )
            has_empty = False
            if not has_items:
                try:
                    has_empty = bool(page.evaluate(
                        """() => {
                            const dlg = document.querySelector("[role='dialog']");
                            return Boolean(dlg && /no playlists|không có danh sách phát/i.test(dlg.textContent || ""));
                        }"""
                    ))
                except Exception:
                    has_empty = False
            if not spinner_vis and (has_items or has_empty):
                break
            page.wait_for_timeout(200)

        def _toggle_matching_checkbox() -> str:
            res = page.evaluate(
                """([targetName, targetId]) => {
                    const norm = (s) => (s || "").normalize("NFC").replace(/\\s+/g, " ").trim();
                    const want = norm(targetName).toLowerCase();
                    const wantId = (targetId || "").trim();
                    const visible = (el) => {
                        const r = el.getBoundingClientRect();
                        const s = getComputedStyle(el);
                        return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
                    };
                    const isBoxChecked = (box, innerCb) => Boolean(
                        (innerCb && (
                            innerCb.getAttribute("aria-checked") === "true"
                            || innerCb.hasAttribute("checked")
                            || Boolean(innerCb.checked)
                        ))
                        || box.getAttribute("aria-checked") === "true"
                        || box.hasAttribute("checked")
                        || box.querySelector("[aria-checked='true'], input:checked")
                    );
                    const matchesId = (box) => {
                        if (!wantId) return false;
                        const row = box.closest("ytcp-playlist-row, li, [role='option'], div") || box;
                        const attrs = [
                            box.id || "",
                            box.getAttribute("data-playlist-id") || "",
                            row.getAttribute("data-playlist-id") || "",
                        ];
                        if (attrs.some((a) => a === wantId)) return true;
                        const link = row.querySelector(`a[href*="${wantId}"]`);
                        if (link) return true;
                        const pid = (row.__data && row.__data.playlist && row.__data.playlist.playlistId)
                            || (box.__data && box.__data.playlist && box.__data.playlist.playlistId);
                        return pid === wantId;
                    };
                    const dlg = Array.from(document.querySelectorAll("ytcp-playlist-dialog, tp-yt-paper-dialog, ytcp-dialog"))
                        .filter(visible)
                        .find((el) => /new playlist|danh sách phát mới|done|xong/i.test(el.textContent || "") || el.tagName.toLowerCase() === "ytcp-playlist-dialog");
                    if (!dlg) return "no_dialog";
                    const boxes = Array.from(dlg.querySelectorAll("label, ytcp-checkbox-lit, tp-yt-paper-checkbox, [role='checkbox']"))
                        .filter(visible);
                    for (const box of boxes) {
                        const lbl = box.querySelector("#checkbox-label, .checkbox-label, .label, label");
                        const txt = norm((lbl ? (lbl.innerText || lbl.textContent) : "") || box.innerText || box.textContent || box.getAttribute("aria-label") || "");
                        const matched = matchesId(box) || (Boolean(txt) && txt.toLowerCase() === want);
                        if (!matched) continue;
                        const innerCb = box.querySelector("[role='checkbox'], input[type='checkbox'], #checkbox") || box;
                        if (isBoxChecked(box, innerCb)) {
                            return "already_selected";
                        }
                        box.scrollIntoView({ block: "center", inline: "center" });
                        innerCb.click();
                        if (!isBoxChecked(box, innerCb) && innerCb !== box) {
                            box.click();
                        }
                        return isBoxChecked(box, innerCb) ? "selected" : "clicked_unverified";
                    }
                    return "not_found";
                }""",
                [target, target_id],
            )
            return str(res or "not_found")

        match_state = _toggle_matching_checkbox()
        if match_state == "clicked_unverified":
            exact_label_re = re.compile(rf"^\s*{re.escape(target)}\s*$", flags=re.IGNORECASE)
            lbl_loc = playlist_dlg.locator("label").filter(has_text=exact_label_re).first
            if _is_visible_locator(lbl_loc, timeout_ms=1_000):
                try:
                    lbl_loc.scroll_into_view_if_needed(timeout=1_500)
                    lbl_loc.click(timeout=2_500)
                    page.wait_for_timeout(300)
                    match_state = _toggle_matching_checkbox()
                except Exception:
                    pass
        if match_state == "not_found":
            # Optional playlist search box inside ytcp-playlist-dialog
            search_inp = playlist_dlg.locator("input#search-input, input[type='search'], input").first
            if _is_visible_locator(search_inp, timeout_ms=500):
                try:
                    search_inp.fill(target, timeout=2_000)
                    page.wait_for_timeout(600)
                    match_state = _toggle_matching_checkbox()
                except Exception:
                    pass

        if match_state == "not_found":
            if not allow_create_playlist:
                page.keyboard.press("Escape")
                return (
                    f"Playlist {target!r} (id={target_id or None}) not found in playlist dialog "
                    f"and allow_create_playlist=False; refusing to create duplicate."
                )
            new_btn_re = re.compile(
                r"^(new playlist|danh sách phát mới|create playlist|tạo danh sách phát)$",
                flags=re.IGNORECASE,
            )
            clicked_new = _click_first_visible([
                playlist_dlg.locator("#new-playlist-button, ytcp-button#new-playlist-button, .new-playlist-button").first,
                playlist_dlg.get_by_role("button", name=new_btn_re).first,
                playlist_dlg.locator("ytcp-button, button").filter(has_text=new_btn_re).first,
            ], timeout_ms=3_000)
            if not clicked_new:
                page.keyboard.press("Escape")
                return f"Could not find 'New playlist / Danh sách phát mới' button for {target!r}."

            page.wait_for_timeout(600)
            # Newer Studio UI opens an animated ytcp-text-menu ("Danh sách phát mới" / "New playlist").
            # Click via DOM .click() on exact matching label so animation offsets cannot hit "Podcast mới".
            clicked_submenu = bool(page.evaluate(
                """() => {
                    const norm = (s) => (s || "").replace(/\\s+/g, " ").trim();
                    const re = /^(new playlist|danh sách phát mới)$/i;
                    const visible = (el) => {
                        const r = el.getBoundingClientRect();
                        const s = getComputedStyle(el);
                        return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
                    };
                    const items = Array.from(
                        document.querySelectorAll("ytcp-text-menu tp-yt-paper-item, ytcp-text-menu [role='menuitem']")
                    ).filter(visible);
                    for (const match of items.reverse()) {
                        if (re.test(norm(match.innerText || match.textContent || ""))) {
                            match.click();
                            return true;
                        }
                    }
                    return false;
                }"""
            ))
            if clicked_submenu:
                page.wait_for_timeout(700)

            title_inp_locators = [
                page.locator(
                    "ytcp-playlist-creation-dialog #textbox[contenteditable='true'], "
                    "ytcp-playlist-creation-dialog #textbox, "
                    "ytcp-playlist-creation-dialog [role='textbox']"
                ).first,
                page.locator(
                    "ytcp-playlist-creation-dialog textarea, ytcp-playlist-creation-dialog input, "
                    "#create-playlist-form textarea, #create-playlist-form input"
                ).first,
                page.locator("ytcp-playlist-creation-dialog").get_by_role(
                    "textbox", name=re.compile(r"title|tiêu đề|thêm tiêu đề|playlist|danh sách", re.IGNORECASE)
                ).first,
            ]
            filled_name = False
            select_all = "Meta+A" if sys.platform == "darwin" else "Control+A"
            for inp in title_inp_locators:
                if not _is_visible_locator(inp, timeout_ms=1_500):
                    continue
                try:
                    inp.click(timeout=2_000)
                    inp.press(select_all, timeout=1_000)
                    inp.press("Backspace", timeout=1_000)
                    inp.fill(target, timeout=3_000)
                    filled_name = True
                    break
                except Exception:
                    try:
                        inp.click(timeout=2_000)
                        inp.press(select_all, timeout=1_000)
                        inp.press("Backspace", timeout=1_000)
                        page.keyboard.insert_text(target)
                        filled_name = True
                        break
                    except Exception:
                        continue
            if not filled_name:
                page.evaluate(
                    """() => {
                        const closeSel = "ytcp-playlist-creation-dialog #close-button, ytcp-playlist-creation-dialog ytcp-icon-button, ytcp-playlist-dialog .done-button, ytcp-playlist-dialog #done-button";
                        for (const btn of Array.from(document.querySelectorAll(closeSel))) {
                            if (btn.getBoundingClientRect().width > 0) btn.click();
                        }
                    }"""
                )
                return f"Could not locate playlist title input when creating {target!r}."

            page.wait_for_timeout(400)
            create_re = re.compile(r"^(create|tạo)$", flags=re.IGNORECASE)
            if not _click_first_visible([
                page.locator(
                    "ytcp-playlist-creation-dialog #create-button, "
                    "ytcp-playlist-dialog #create-button, #create-playlist-form #create-button, "
                    "ytcp-playlist-creation-dialog .create-playlist-button"
                ).first,
                page.locator("ytcp-playlist-creation-dialog, ytcp-playlist-dialog, tp-yt-paper-dialog, ytcp-dialog")
                .get_by_role("button", name=create_re)
                .last,
                page.locator("ytcp-playlist-creation-dialog, ytcp-playlist-dialog, tp-yt-paper-dialog, ytcp-dialog")
                .locator("ytcp-button, button")
                .filter(has_text=create_re)
                .last,
            ], timeout_ms=4_000):
                page.evaluate(
                    """() => {
                        const closeSel = "ytcp-playlist-creation-dialog #close-button, ytcp-playlist-creation-dialog ytcp-icon-button, ytcp-playlist-dialog .done-button, ytcp-playlist-dialog #done-button";
                        for (const btn of Array.from(document.querySelectorAll(closeSel))) {
                            if (btn.getBoundingClientRect().width > 0) btn.click();
                        }
                    }"""
                )
                return f"Could not click Create/Tạo button for playlist {target!r}."

            # Wait for creation dialog to finish and close
            cd_deadline = time.monotonic() + 8.0
            while time.monotonic() < cd_deadline:
                if not _is_visible_locator(page.locator("ytcp-playlist-creation-dialog").first, timeout_ms=250):
                    break
                page.wait_for_timeout(250)
            page.wait_for_timeout(600)
            match_state = _toggle_matching_checkbox()

        done_re = re.compile(r"^(done|xong|save|lưu)$", flags=re.IGNORECASE)
        clicked_done = _click_first_visible([
            playlist_dlg.locator(".done-button, #done-button, ytcp-button.done-button").first,
            playlist_dlg.get_by_role("button", name=done_re).last,
            playlist_dlg.locator("ytcp-button, button").filter(has_text=done_re).last,
            page.locator("ytcp-playlist-dialog .done-button, ytcp-playlist-dialog #done-button").last,
        ], timeout_ms=4_000)
        if not clicked_done:
            page.keyboard.press("Escape")
            return f"Could not click Done/Xong button after selecting playlist {target!r}."

        page.wait_for_timeout(500)
        chip = _read_playlist_trigger_text(page)
        if chip and not _is_playlist_chip_confirmed(chip, target):
            return (
                f"Playlist {target!r} selection did not register on form "
                f"(trigger shows {chip!r})."
            )
        return None
    except Exception as exc:  # noqa: BLE001
        try:
            page.evaluate(
                """() => {
                    const closeSel = "ytcp-playlist-creation-dialog #close-button, ytcp-playlist-creation-dialog ytcp-icon-button, ytcp-playlist-dialog .done-button, ytcp-playlist-dialog #done-button";
                    for (const btn of Array.from(document.querySelectorAll(closeSel))) {
                        if (btn.getBoundingClientRect().width > 0) btn.click();
                    }
                }"""
            )
            page.keyboard.press("Escape")
        except Exception:
            pass
        return f"Playlist selection skipped for {target!r}: {exc}"


def _ensure_playlist_on_edit(
    page: Any,
    video_id: str,
    playlist_name: str,
    *,
    job: UploadJob,
    debug_dir: Path = DEBUG_DIR,
) -> str | None:
    """Verify or apply ``playlist_name`` on ``/video/<video_id>/edit`` and save cleanly."""
    target = unicodedata.normalize("NFC", re.sub(r"\s+", " ", (playlist_name or "").strip()))
    if not video_id or not target:
        return None

    try:
        edit_url = f"https://studio.youtube.com/video/{video_id}/edit"
        _navigate_studio(page, edit_url)

        pl_deadline = time.monotonic() + 15.0
        while time.monotonic() < pl_deadline:
            if _is_visible_locator(page.locator("ytcp-video-metadata-playlists").first, timeout_ms=400):
                break
            page.wait_for_timeout(300)

        _verify_video_route_channel_guard(
            page,
            job,
            stage="before-edit-playlist",
            debug_dir=debug_dir,
        )

        chip = _read_playlist_trigger_text(page)
        if _is_playlist_chip_confirmed(chip, target):
            _log(f"Playlist {target!r} already confirmed on /edit for {video_id}.")
            return None

        sel_warn = _select_or_create_playlist(
            page,
            target,
            playlist_id=job.playlist_id,
            allow_create_playlist=job.allow_create_playlist,
        )
        if sel_warn:
            return f"Playlist /edit fallback failed for {target!r}: {sel_warn}"

        save_re = re.compile(r"^(save|lưu)$", flags=re.IGNORECASE)
        save_candidates = [
            page.locator("ytcp-button#save").first,
            page.get_by_role("button", name=save_re).first,
            page.locator("ytcp-button, button").filter(has_text=save_re).last,
        ]
        save_clicked = False
        save_deadline = time.monotonic() + 5.0
        while time.monotonic() < save_deadline and not save_clicked:
            for btn in save_candidates:
                if not _is_visible_locator(btn, timeout_ms=300):
                    continue
                try:
                    aria_dis = btn.get_attribute("aria-disabled")
                except Exception:
                    aria_dis = None
                if aria_dis == "true":
                    continue
                try:
                    btn.click(timeout=3_000)
                    save_clicked = True
                    break
                except Exception:
                    continue
            if not save_clicked:
                page.wait_for_timeout(250)

        if not save_clicked:
            return f"Playlist /edit fallback selected {target!r} but Save/Lưu button was unavailable."

        # Wait for save XHR to finish (#save flips back to aria-disabled="true" or toast shows).
        done_deadline = time.monotonic() + 8.0
        while time.monotonic() < done_deadline:
            save_btn = page.locator("ytcp-button#save").first
            try:
                if not _is_visible_locator(save_btn, timeout_ms=200) or save_btn.get_attribute("aria-disabled") == "true":
                    break
            except Exception:
                pass
            page.wait_for_timeout(300)
        page.wait_for_timeout(800)
        try:
            page.reload(wait_until="domcontentloaded", timeout=30_000)
            page.wait_for_timeout(2_000)
        except Exception:
            pass

        chip_after = _read_playlist_trigger_text(page)
        if chip_after and not _is_playlist_chip_confirmed(chip_after, target):
            return (
                f"Playlist /edit fallback saved {target!r} but reload shows {chip_after!r}."
            )
        _log(f"Playlist /edit fallback saved {target!r} for {video_id}.")
        return None
    except ChannelGuardError:
        raise
    except Exception as exc:  # noqa: BLE001
        return f"Playlist /edit fallback failed for {target!r}: {exc}"


def _check_daily_upload_limit(page: Any) -> None:
    text = _collect_dialog_text(page)
    if re.search(
        r"daily upload limit reached|upload more videos daily after a one-time verification|đạt giới hạn tải lên",
        text,
        flags=re.IGNORECASE,
    ):
        raise NonRetryableUploadError("YouTube daily upload limit reached for this channel.")


def _open_show_more_and_fill_tags(page: Any, tags: list[str]) -> None:
    if not tags:
        return
    _check_daily_upload_limit(page)

    tags_locators = [
        page.locator("ytcp-uploads-dialog #tags-container input, ytcp-video-upload-dialog #tags-container input").first,
        page.locator("ytcp-uploads-dialog ytcp-chip-bar input, ytcp-video-upload-dialog ytcp-chip-bar input").first,
        page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").get_by_role(
            "textbox", name=re.compile(r"tags?|thẻ", re.IGNORECASE)
        ).last,
    ]
    if not any(_is_visible_locator(loc, timeout_ms=300) for loc in tags_locators):
        show_more_re = re.compile(r"show more|hiện thêm|xem thêm", flags=re.IGNORECASE)
        _click_first_visible([
            page.locator("ytcp-uploads-dialog #toggle-button, ytcp-video-upload-dialog #toggle-button").filter(has_text=show_more_re).first,
            page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").get_by_role("button", name=show_more_re).last,
        ], timeout_ms=3_000)
        page.wait_for_timeout(500)

    tag_text = ", ".join(tags)
    for loc in tags_locators:
        if _is_visible_locator(loc, timeout_ms=800):
            try:
                loc.scroll_into_view_if_needed(timeout=2_000)
                loc.click(timeout=3_000)
                loc.fill(tag_text, timeout=5_000)
                page.keyboard.press("Enter")
                page.wait_for_timeout(300)
                return
            except Exception:
                continue
    raise RuntimeError("Could not fill YouTube tags input after opening Show more.")


def _collect_dialog_text(page: Any) -> str:
    try:
        raw = str(page.evaluate(
            """() => {
                const doc = globalThis.document;
                if (!doc) return "";
                const parts = [];
                const seen = new Set();
                const visit = (node) => {
                    if (!node || seen.has(node)) return;
                    seen.add(node);
                    const t = typeof node.innerText === "string" ? node.innerText : (node.textContent || "");
                    const clean = String(t).replace(/\\s+/g, " ").trim();
                    if (clean) parts.push(clean);
                    if (typeof node.getAttribute === "function") {
                        for (const a of ["aria-label", "title", "aria-valuetext"]) {
                            const v = node.getAttribute(a);
                            if (v && v.trim()) parts.push(v.trim());
                        }
                    }
                    if (node.shadowRoot) visit(node.shadowRoot);
                    for (const c of Array.from(node.children || [])) visit(c);
                };
                for (const d of Array.from(doc.querySelectorAll("ytcp-uploads-dialog, ytcp-video-upload-dialog, ytcp-video-upload-progress, ytcp-uploads-progress"))) {
                    visit(d);
                }
                return Array.from(new Set(parts)).join("\\n");
            }"""
        ) or "")
        return unicodedata.normalize("NFC", raw)
    except Exception:
        return ""


def _click_next_button(page: Any) -> bool:
    clicked = page.evaluate(
        """() => {
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none";
            };
            const enabled = (el) => {
                const s = getComputedStyle(el);
                return !el.hasAttribute("disabled") && el.getAttribute("aria-disabled") !== "true" && !el.classList.contains("disabled") && s.pointerEvents !== "none";
            };
            const dialogs = Array.from(document.querySelectorAll(
                "ytcp-uploads-dialog tp-yt-paper-dialog#dialog, ytcp-video-upload-dialog tp-yt-paper-dialog#dialog, ytcp-uploads-dialog, ytcp-video-upload-dialog"
            )).filter(visible);
            const dlg = dialogs[dialogs.length - 1];
            if (!dlg) return false;
            const btn = Array.from(dlg.querySelectorAll("#next-button, ytcp-button#next-button, tp-yt-paper-button#next-button, button, ytcp-button"))
                .filter((el) => visible(el) && enabled(el))
                .find((el) => el.id === "next-button" || /^(next|tiếp|kế tiếp|tiếp theo)$/i.test((el.textContent || "").replace(/\\s+/g, " ").trim()));
            if (!btn) return false;
            btn.scrollIntoView({ block: "center", inline: "center" });
            btn.click();
            return true;
        }"""
    )
    if clicked:
        page.wait_for_timeout(500)
        return True
    next_re = re.compile(r"^(next|tiếp|kế tiếp|tiếp theo)$", flags=re.IGNORECASE)
    return _click_first_visible([
        page.locator("ytcp-uploads-dialog #next-button, ytcp-video-upload-dialog #next-button").first,
        page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").get_by_role("button", name=next_re).last,
    ], timeout_ms=5_000)


def _advance_wizard_step(page: Any, target_pattern: re.Pattern[str], step_label: str, timeout_s: float = 45.0) -> None:
    if not _click_next_button(page):
        raise RuntimeError(f"Could not find Next button to advance to {step_label}.")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        text = _collect_dialog_text(page)
        if target_pattern.search(text):
            return
        if re.search(
            r"processing (?:has )?(?:abandoned|stopped|failed)|unable to process|đã ngừng xử lý",
            text,
            flags=re.IGNORECASE,
        ):
            raise RuntimeError(f"YouTube stopped processing video before {step_label}: {text[:240]}")
        page.wait_for_timeout(500)
    raise RuntimeError(f"Timed out waiting for {step_label} step to appear at {_safe_page_url(page)}")


def _click_video_element_add_button(
    page: Any,
    include_pattern: str,
    exclude_pattern: str,
) -> bool:
    """Click the Add button inside a Video elements card matching ``include_pattern``."""
    return bool(page.evaluate(
        """([incSrc, excSrc]) => {
            const incPat = new RegExp(incSrc, "i");
            const excPat = new RegExp(excSrc, "i");
            const addPat = /^(add|thêm)$/i;
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
            };
            const enabled = (el) => !el.hasAttribute("disabled") && el.getAttribute("aria-disabled") !== "true";
            const dlg = Array.from(document.querySelectorAll(
                "ytcp-uploads-dialog tp-yt-paper-dialog#dialog, ytcp-video-upload-dialog tp-yt-paper-dialog#dialog, ytcp-uploads-dialog, ytcp-video-upload-dialog"
            )).find(visible) || document.querySelector("ytcp-uploads-dialog, ytcp-video-upload-dialog");
            if (!dlg) return false;
            const cards = Array.from(dlg.querySelectorAll("ytcp-video-upload-add-element, ytcp-video-elements-card, ytcp-card, [role='listitem'], section, div"))
                .filter((el) => visible(el) && incPat.test((el.textContent || "").normalize("NFC")) && !excPat.test((el.textContent || "").normalize("NFC")))
                .sort((a, b) => a.getBoundingClientRect().height - b.getBoundingClientRect().height);
            for (const card of cards) {
                const rect = card.getBoundingClientRect();
                if (rect.height < 36 || rect.height > 260) continue;
                const btn = Array.from(card.querySelectorAll("button, ytcp-button, tp-yt-paper-button, [role='button']"))
                    .find((b) => visible(b) && enabled(b) && addPat.test((b.innerText || b.textContent || "").trim()));
                if (btn) {
                    btn.scrollIntoView({ block: "center", inline: "center" });
                    btn.click();
                    return true;
                }
            }
            return false;
        }""",
        [include_pattern, exclude_pattern],
    ))


def _handle_related_video(page: Any, query: str) -> str | None:
    """Attempt to attach Related Video on Shorts Video elements step; returns warning or None."""
    try:
        clicked_add = _click_video_element_add_button(
            page,
            r"add related video|related video|thêm video có liên quan|video có liên quan|video liên quan",
            r"add subtitles?|thêm phụ đề",
        )
        if not clicked_add:
            return "Related video Add button was unavailable or disabled."

        page.wait_for_timeout(800)
        picker_re = re.compile(
            r"select a specific video|choose a specific video|chọn một video cụ thể|chọn video",
            flags=re.IGNORECASE,
        )
        picker = page.locator("tp-yt-paper-dialog, ytcp-dialog, ytcp-video-picker, [role='dialog']").filter(
            has_text=picker_re
        ).last
        if not _is_visible_locator(picker, timeout_ms=4_000):
            page.keyboard.press("Escape")
            return "Related video picker did not open (may require channel verification)."

        search_input = picker.locator("input").first
        if query and _is_visible_locator(search_input, timeout_ms=1_500):
            search_input.fill(query, timeout=2_000)
            page.wait_for_timeout(1_200)

        tile = picker.locator("ytcp-video-row, ytcp-video-list-cell-video, [role='option'], [role='row']").first
        if not _is_visible_locator(tile, timeout_ms=3_000) and query:
            search_input.fill("", timeout=2_000)
            page.wait_for_timeout(1_000)
            tile = picker.locator("ytcp-video-row, ytcp-video-list-cell-video, [role='option'], [role='row']").first

        if not _is_visible_locator(tile, timeout_ms=2_000):
            _click_first_visible([picker.get_by_role("button", name=re.compile(r"cancel|close|hủy|huỷ|đóng", re.IGNORECASE)).last])
            return f"No selectable video found in Related video picker for query {query!r}."

        tile.click(timeout=3_000)
        page.wait_for_timeout(800)
        if _is_visible_locator(picker, timeout_ms=500):
            _click_first_visible([picker.get_by_role("button", name=re.compile(r"^(done|save|xong|lưu)$", re.IGNORECASE)).last])
            page.wait_for_timeout(500)
        return None
    except Exception as exc:  # noqa: BLE001
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        return f"Related video selection skipped: {exc}"


def _handle_subtitles_upload(page: Any, subtitles_path: Path) -> str | None:
    """Attempt to upload .srt subtitles on Video elements step; returns warning or None."""
    try:
        clicked_add = _click_video_element_add_button(
            page,
            r"add subtitles?|thêm phụ đề",
            r"related video|video có liên quan",
        )
        if not clicked_add:
            return "Subtitles Add button is disabled (likely requires video language or finished SD processing)."

        page.wait_for_timeout(800)
        cap_dlg = page.locator("ytcp-captions-dialog, tp-yt-paper-dialog, ytcp-dialog, [role='dialog']").filter(
            has_text=re.compile(r"upload file|type manually|auto-sync|tải tệp lên", flags=re.IGNORECASE)
        ).last
        if not _is_visible_locator(cap_dlg, timeout_ms=4_000):
            page.keyboard.press("Escape")
            return "Subtitles dialog did not open."

        if not _click_first_visible([
            cap_dlg.get_by_role("button", name=re.compile(r"upload file|tải tệp lên", re.IGNORECASE)).first,
            cap_dlg.get_by_text(re.compile(r"upload file|tải tệp lên", re.IGNORECASE)).first,
        ], timeout_ms=3_000):
            page.keyboard.press("Escape")
            return "Subtitles 'Upload file' option not found."

        page.wait_for_timeout(500)
        _click_first_visible([
            cap_dlg.get_by_role("radio", name=re.compile(r"with timing|có thông tin thời gian", re.IGNORECASE)).first,
        ], timeout_ms=1_000)
        _click_first_visible([
            cap_dlg.get_by_role("button", name=re.compile(r"^(continue|tiếp tục)$", re.IGNORECASE)).first,
        ], timeout_ms=2_000)
        page.wait_for_timeout(400)

        file_input = cap_dlg.locator("input[type='file']").first
        if file_input.count() > 0:
            file_input.set_input_files(str(subtitles_path), timeout=5_000)
        else:
            page.keyboard.press("Escape")
            return "Subtitles file input not found."

        page.wait_for_timeout(800)
        _click_first_visible([
            cap_dlg.get_by_role("button", name=re.compile(r"^(done|save|xong|lưu)$", re.IGNORECASE)).last,
        ], timeout_ms=5_000)
        page.wait_for_timeout(400)
        return None
    except Exception as exc:  # noqa: BLE001
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        return f"Subtitles upload skipped: {exc}"


def _upload_and_publish_subtitles_via_translations(
    page: Any,
    video_id: str,
    subtitles_path: Path,
    *,
    job: UploadJob,
    debug_dir: Path = DEBUG_DIR,
    auto_caption_wait_s: float = 210.0,
) -> str | None:
    """Upload & publish ``subtitles_path`` via ``/video/<video_id>/translations`` (#m2-editor-button)."""
    if not video_id:
        return "Subtitles /translations fallback skipped: missing video_id."

    try:
        tr_url = f"https://studio.youtube.com/video/{video_id}/translations"
        _navigate_studio(page, tr_url)

        # Wait if Studio is still generating automatic captions (~1-3m right after upload)
        # so #m2-editor-button opens a hydrated editor with #more-actions-menu.
        auto_deadline = time.monotonic() + max(0.0, auto_caption_wait_s)
        while time.monotonic() < auto_deadline:
            _verify_video_route_channel_guard(
                page,
                job,
                stage="before-translations-srt",
                debug_dir=debug_dir,
            )
            try:
                generating = bool(page.evaluate(
                    """() => {
                        const txt = (document.body && document.body.innerText) || "";
                        return /đang tạo phụ đề tự động|generating automatic captions/i.test(txt);
                    }"""
                ))
            except Exception:
                generating = False
            if not generating:
                break
            _log(f"Waiting for automatic captions setup on {video_id}/translations before SRT upload ...")
            page.wait_for_timeout(10_000)
            try:
                page.reload(wait_until="domcontentloaded", timeout=25_000)
                page.wait_for_timeout(2_500)
            except Exception:
                pass

        # Wait for /translations page controls and enforce Channel Guard.
        m2_re = re.compile(
            r"chỉnh sửa phụ đề|edit captions|edit subtitles|duplicate and edit",
            flags=re.IGNORECASE,
        )
        m2_locators = [
            page.locator("#m2-editor-button").first,
            page.get_by_role("button", name=m2_re).first,
            page.locator("ytcp-button, button").filter(has_text=m2_re).first,
        ]

        deadline = time.monotonic() + 20.0
        reloaded_once = False
        guard_checked = False
        clicked_m2 = False
        while time.monotonic() < deadline:
            if not guard_checked:
                _verify_video_route_channel_guard(
                    page,
                    job,
                    stage="before-translations-srt",
                    debug_dir=debug_dir,
                )
                guard_checked = True
            for loc in m2_locators:
                if not _is_visible_locator(loc, timeout_ms=300):
                    continue
                try:
                    if loc.get_attribute("aria-disabled") == "true":
                        continue
                except Exception:
                    pass
                try:
                    loc.click(timeout=3_000)
                    clicked_m2 = True
                    break
                except Exception:
                    continue
            if clicked_m2:
                break
            if not reloaded_once and (deadline - time.monotonic()) < 10.0:
                reloaded_once = True
                try:
                    page.reload(wait_until="domcontentloaded", timeout=25_000)
                    guard_checked = False
                except Exception:
                    pass
            page.wait_for_timeout(400)

        if not clicked_m2:
            return "Subtitles /translations fallback failed: #m2-editor-button did not become ready."

        # Wait for ytve-captions-editor-modal loading spinner to clear and options menu to appear.
        more_btn_locators = [
            page.locator("ytve-captions-editor-options-panel #more-actions-menu").first,
            page.locator(
                "ytve-captions-editor-options-panel ytcp-icon-button[aria-label*='Tùy chọn' i], "
                "ytve-captions-editor-options-panel ytcp-icon-button[aria-label*='Options' i]"
            ).first,
            page.locator("#more-actions-menu").first,
        ]
        spinner = page.locator("ytve-captions-editor-modal tp-yt-paper-spinner-lite").first
        modal_deadline = time.monotonic() + 20.0
        menu_opened = False
        while time.monotonic() < modal_deadline:
            if _is_visible_locator(spinner, timeout_ms=150):
                page.wait_for_timeout(300)
                continue
            if _click_first_visible(more_btn_locators, timeout_ms=2_000):
                menu_opened = True
                break
            page.wait_for_timeout(300)

        if not menu_opened:
            return "Subtitles /translations fallback failed: caption editor #more-actions-menu not ready."

        page.wait_for_timeout(600)
        upload_re = re.compile(r"upload file|tải tệp lên", flags=re.IGNORECASE)
        if not _click_first_visible([
            page.locator("tp-yt-paper-item, [role='menuitem']").filter(has_text=upload_re).first,
            page.get_by_role("menuitem", name=upload_re).first,
            page.get_by_text(re.compile(r"^(upload file|tải tệp lên)$", re.IGNORECASE)).last,
        ], timeout_ms=4_000):
            return "Subtitles /translations fallback failed: 'Upload file / Tải tệp lên' menu item not found."

        page.wait_for_timeout(800)
        cap_dlg = page.locator("tp-yt-paper-dialog, ytcp-dialog").filter(
            has_text=re.compile(r"with timing|có thông tin thời gian|continue|tiếp tục", flags=re.IGNORECASE)
        ).last
        if not _is_visible_locator(cap_dlg, timeout_ms=5_000):
            cap_dlg = page.locator("tp-yt-paper-dialog, ytcp-dialog").last

        timing_re = re.compile(r"with timing|có thông tin thời gian", flags=re.IGNORECASE)
        _click_first_visible([
            cap_dlg.locator("tp-yt-paper-radio-button, [role='radio']").filter(has_text=timing_re).first,
            cap_dlg.get_by_role("radio", name=timing_re).first,
        ], timeout_ms=1_500)
        page.wait_for_timeout(300)

        cont_re = re.compile(r"^(continue|tiếp tục)$", flags=re.IGNORECASE)
        cont_candidates = [
            cap_dlg.locator("ytcp-button, button").filter(has_text=cont_re).last,
            cap_dlg.get_by_role("button", name=cont_re).last,
        ]
        cont_btn = next((c for c in cont_candidates if _is_visible_locator(c, timeout_ms=800)), None)
        if cont_btn is None:
            return "Subtitles /translations fallback failed: 'Continue / Tiếp tục' button not found."

        attached = False
        if hasattr(page, "expect_file_chooser"):
            try:
                with page.expect_file_chooser(timeout=8_000) as fc_info:
                    cont_btn.click(timeout=5_000)
                fc_info.value.set_files(str(subtitles_path))
                attached = True
            except Exception:
                attached = False

        if not attached:
            if _is_visible_locator(cont_btn, timeout_ms=300):
                try:
                    cont_btn.click(timeout=4_000)
                except Exception:
                    pass
                page.wait_for_timeout(500)
            for scope in (cap_dlg, page):
                inp = scope.locator("input[type='file']").last
                try:
                    if inp.count() > 0:
                        inp.set_input_files(str(subtitles_path), timeout=5_000)
                        attached = True
                        break
                except Exception:
                    continue

        if not attached:
            return "Subtitles /translations fallback failed: could not attach .srt file."

        # Wait for cues/Publish button to become ready.
        pub_re = re.compile(r"^(publish|xuất bản)$", flags=re.IGNORECASE)
        pub_locators = [
            page.locator("ytve-captions-editor-modal ytcp-button#publish-button").first,
            page.locator("ytcp-button#publish-button").first,
            page.locator("ytve-captions-editor-modal button, ytve-captions-editor-modal ytcp-button").filter(has_text=pub_re).first,
        ]
        pub_btn = None
        pub_deadline = time.monotonic() + 12.0
        while time.monotonic() < pub_deadline and pub_btn is None:
            has_cues = False
            try:
                has_cues = bool(page.evaluate(
                    """() => {
                        const areas = Array.from(document.querySelectorAll('ytve-captions-editor-modal textarea'));
                        return areas.some(a => (a.value || '').trim().length > 0);
                    }"""
                ))
            except Exception:
                has_cues = False
            for cand in pub_locators:
                if not _is_visible_locator(cand, timeout_ms=250):
                    continue
                try:
                    if cand.get_attribute("aria-disabled") == "true":
                        continue
                except Exception:
                    pass
                if has_cues or (pub_deadline - time.monotonic()) < 8.0:
                    pub_btn = cand
                    break
            if pub_btn is None:
                page.wait_for_timeout(350)

        if pub_btn is None:
            return "Subtitles /translations fallback failed: Publish/Xuất bản button stayed disabled or missing."

        pub_btn.click(timeout=5_000)

        # Wait for caption editor modal to close (or detect empty-captions toast/dialog).
        close_deadline = time.monotonic() + 10.0
        modal_loc = page.locator("ytve-captions-editor-modal").first
        while time.monotonic() < close_deadline:
            if not _is_visible_locator(modal_loc, timeout_ms=250):
                _log(f"Published subtitles via /translations for {video_id}.")
                return None
            page.wait_for_timeout(350)

        # Still open: check if an error like empty subtitles prevented publish.
        try:
            err_txt = page.evaluate(
                """() => {
                    const b = (document.body && document.body.innerText) || '';
                    if (/phụ đề còn trống|cannot publish empty|không thể xuất bản phụ đề trống/i.test(b)) {
                        return 'empty_captions';
                    }
                    return '';
                }"""
            )
            if err_txt:
                return f"Subtitles /translations fallback error after Publish click: {err_txt}"
        except Exception:
            pass
        _log(f"Clicked Publish/Xuất bản for subtitles via /translations on {video_id}.")
        return None
    except ChannelGuardError:
        raise
    except Exception as exc:  # noqa: BLE001
        return f"Subtitles /translations fallback failed: {exc}"


def _select_visibility(
    page: Any,
    visibility: str,
    schedule_at: str | None,
    *,
    debug_dir: Path = DEBUG_DIR,
) -> None:
    if visibility == "scheduled":
        selected = page.evaluate(
            """() => {
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
                };
                const root = Array.from(document.querySelectorAll("ytcp-video-visibility-select")).find(visible);
                if (!root) return false;
                const second = root.querySelector("#second-container, .second-container");
                if (!second || !visible(second)) return false;
                const hdr = second.querySelector(".early-access-header, tp-yt-paper-radio-button, [role='radio']") || second;
                hdr.scrollIntoView({ block: "center", inline: "center" });
                hdr.click();
                return true;
            }"""
        )
        if not selected:
            raise RuntimeError("Could not expand YouTube Schedule visibility panel.")
        page.wait_for_timeout(500)
        if schedule_at:
            _fill_schedule_datetime(page, schedule_at, debug_dir=debug_dir)
        return

    patterns = {
        "public": r"^(public|công khai)$",
        "unlisted": r"^(unlisted|không công khai)$",
        "private": r"^(private|riêng tư)$",
    }
    pat_src = patterns[visibility]
    selected = page.evaluate(
        """(patSrc) => {
            const re = new RegExp(patSrc, "i");
            const visible = (el) => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
            };
            const root = Array.from(document.querySelectorAll("ytcp-video-visibility-select")).find(visible)
                || document.querySelector("ytcp-uploads-dialog, ytcp-video-upload-dialog");
            if (!root) return false;
            const first = root.querySelector("#first-container, .first-container") || root;
            const candidates = Array.from(first.querySelectorAll("tp-yt-paper-radio-button, ytcp-radio-button, [role='radio'], label"))
                .filter(visible);
            for (const el of candidates) {
                const txt = [el.textContent || "", el.getAttribute("aria-label") || ""].join(" ").replace(/\\s+/g, " ").trim();
                if (re.test(txt)) {
                    el.scrollIntoView({ block: "center", inline: "center" });
                    el.click();
                    return true;
                }
            }
            return false;
        }""",
        pat_src,
    )
    if not selected:
        raise RuntimeError(f"Could not select YouTube visibility option '{visibility}'.")
    page.wait_for_timeout(400)


EN_MONTH_ABBR = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}

EN_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def parse_studio_date(raw: str, *, prefer_dmy: bool = True) -> tuple[int, int, int] | None:
    """Parse bilingual (EN/VI) YouTube Studio date display into ``(year, month, day)``."""
    text = re.sub(r"[\s\u00a0\u202f]+", " ", str(raw or "")).strip()
    if not text:
        return None

    year = month = day = None

    # Vietnamese: "10 thg 12, 2026" | "10 thg 12 2026" | "10 tháng 12, 2026"
    m_vi = re.match(r"^(\d{1,2})\s+(?:thg|tháng)\s+(\d{1,2}),?\s+(\d{4})$", text, flags=re.IGNORECASE)
    if m_vi:
        day, month, year = int(m_vi.group(1)), int(m_vi.group(2)), int(m_vi.group(3))
    else:
        # ISO: "2026-12-10"
        m_iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", text)
        if m_iso:
            year, month, day = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        else:
            # English Month Day, Year: "Dec 10, 2026" | "December 10 2026"
            m_en_mdy = re.match(r"^([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$", text)
            if m_en_mdy and m_en_mdy.group(1).lower() in EN_MONTH_MAP:
                month = EN_MONTH_MAP[m_en_mdy.group(1).lower()]
                day = int(m_en_mdy.group(2))
                year = int(m_en_mdy.group(3))
            else:
                # English Day Month Year: "10 Dec 2026"
                m_en_dmy = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\.?,?\s+(\d{4})$", text)
                if m_en_dmy and m_en_dmy.group(2).lower() in EN_MONTH_MAP:
                    day = int(m_en_dmy.group(1))
                    month = EN_MONTH_MAP[m_en_dmy.group(2).lower()]
                    year = int(m_en_dmy.group(3))
                else:
                    # Numeric: "10/12/2026" | "12/10/2026" | "10-12-2026"
                    m_num = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$", text)
                    if m_num:
                        a, b, year = int(m_num.group(1)), int(m_num.group(2)), int(m_num.group(3))
                        if a > 12 and 1 <= b <= 12:
                            day, month = a, b
                        elif b > 12 and 1 <= a <= 12:
                            month, day = a, b
                        elif prefer_dmy:
                            day, month = a, b
                        else:
                            month, day = a, b

    if year is None or month is None or day is None:
        return None
    try:
        datetime(year, month, day)
    except ValueError:
        return None
    return (year, month, day)


def parse_studio_time(raw: str) -> tuple[int, int] | None:
    """Parse 24h or 12h (EN/VI) YouTube Studio time string into ``(hour_24, minute)``."""
    text = re.sub(r"[\s\u00a0\u202f]+", " ", str(raw or "")).strip()
    if not text:
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})(?:\s*(AM|PM|SA|CH))?$", text, flags=re.IGNORECASE)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2))
    ampm = (m.group(3) or "").upper()
    if not (0 <= minute <= 59):
        return None
    if ampm:
        if not (1 <= hour <= 12):
            return None
        if ampm in ("AM", "SA"):
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
    else:
        if not (0 <= hour <= 23):
            return None
    return (hour, minute)


def format_schedule_date_candidates(
    dt: datetime,
    existing_text: str = "",
    *,
    is_vi: bool | None = None,
) -> list[str]:
    """Generate ordered date strings matching the existing YouTube Studio UI format first."""
    existing = re.sub(r"[\s\u00a0\u202f]+", " ", (existing_text or "")).strip()
    vi_thg_comma = f"{dt.day} thg {dt.month}, {dt.year}"
    vi_thg_nocomma = f"{dt.day} thg {dt.month} {dt.year}"
    vi_thang_comma = f"{dt.day} tháng {dt.month}, {dt.year}"
    en_mdy = f"{EN_MONTH_ABBR[dt.month]} {dt.day}, {dt.year}"
    en_dmy = f"{dt.day} {EN_MONTH_ABBR[dt.month]} {dt.year}"
    dmy_slash_pad = f"{dt.day:02d}/{dt.month:02d}/{dt.year}"
    dmy_slash = f"{dt.day}/{dt.month}/{dt.year}"
    mdy_slash_pad = f"{dt.month:02d}/{dt.day:02d}/{dt.year}"
    mdy_slash = f"{dt.month}/{dt.day}/{dt.year}"
    iso = dt.strftime("%Y-%m-%d")

    ordered: list[str] = []
    if re.search(r"\bthg\b", existing, flags=re.IGNORECASE):
        ordered.extend(
            [vi_thg_comma, vi_thg_nocomma] if "," in existing else [vi_thg_nocomma, vi_thg_comma]
        )
        ordered.extend([dmy_slash_pad, en_mdy, iso])
    elif re.search(r"\btháng\b", existing, flags=re.IGNORECASE):
        ordered.extend([vi_thang_comma, vi_thg_comma, dmy_slash_pad, en_mdy, iso])
    elif re.match(r"^\d{4}-\d{1,2}-\d{1,2}$", existing):
        ordered.extend([iso, en_mdy, vi_thg_comma, dmy_slash_pad])
    elif re.match(r"^\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}$", existing):
        sep_m = re.search(r"[/.\-]", existing)
        sep = sep_m.group(0) if sep_m else "/"
        parts = re.split(r"[/.\-]", existing)
        a, b = int(parts[0]), int(parts[1])
        use_dmy = (a > 12) or (not (b > 12) and (is_vi is not False))
        padded = len(parts[0]) == 2 or len(parts[1]) == 2
        if use_dmy:
            primary = (
                f"{dt.day:02d}{sep}{dt.month:02d}{sep}{dt.year}"
                if padded
                else f"{dt.day}{sep}{dt.month}{sep}{dt.year}"
            )
            ordered.extend([primary, dmy_slash_pad, dmy_slash, vi_thg_comma, en_mdy, iso])
        else:
            primary = (
                f"{dt.month:02d}{sep}{dt.day:02d}{sep}{dt.year}"
                if padded
                else f"{dt.month}{sep}{dt.day}{sep}{dt.year}"
            )
            ordered.extend([primary, mdy_slash_pad, mdy_slash, en_mdy, dmy_slash_pad, iso])
    elif re.match(r"^\d{1,2}\s+[A-Za-z]+\.?,?\s+\d{4}$", existing):
        ordered.extend([en_dmy, en_mdy, vi_thg_comma, dmy_slash_pad, iso])
    elif re.match(r"^[A-Za-z]+\.?\s+\d{1,2},?\s+\d{4}$", existing):
        ordered.extend([en_mdy, en_dmy, vi_thg_comma, mdy_slash_pad, iso])
    elif is_vi:
        ordered.extend([vi_thg_comma, dmy_slash_pad, vi_thg_nocomma, en_mdy, iso])
    else:
        ordered.extend([en_mdy, vi_thg_comma, dmy_slash_pad, en_dmy, iso])

    deduped: list[str] = []
    for item in ordered:
        if item not in deduped:
            deduped.append(item)
    return deduped


def format_schedule_time_candidates(dt: datetime, existing_text: str = "") -> list[str]:
    """Generate ordered 24h/12h time strings matching the existing YouTube Studio UI format first."""
    existing = re.sub(r"[\s\u00a0\u202f]+", " ", (existing_text or "")).strip().upper()
    h12 = dt.hour % 12 or 12
    ampm = "AM" if dt.hour < 12 else "PM"
    vi_ampm = "SA" if dt.hour < 12 else "CH"
    t24_pad = f"{dt.hour:02d}:{dt.minute:02d}"
    t24_nopad = f"{dt.hour}:{dt.minute:02d}"
    t12_nopad = f"{h12}:{dt.minute:02d} {ampm}"
    t12_pad = f"{h12:02d}:{dt.minute:02d} {ampm}"
    t12_vi = f"{h12}:{dt.minute:02d} {vi_ampm}"

    if "SA" in existing or "CH" in existing:
        ordered = [t12_vi, t12_nopad, t24_pad, t12_pad]
    elif "AM" in existing or "PM" in existing:
        ordered = [t12_nopad, t12_pad, t24_pad]
    else:
        ordered = [t24_pad, t24_nopad, t12_nopad, t12_pad]

    deduped: list[str] = []
    for item in ordered:
        if item not in deduped:
            deduped.append(item)
    return deduped


def _read_scheduler_state(page: Any) -> dict[str, Any]:
    try:
        state = page.evaluate(
            """() => {
                const doc = globalThis.document;
                if (!doc) return {};
                const visible = (el) => {
                    if (!el || !el.getBoundingClientRect) return false;
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
                };
                const sched = Array.from(doc.querySelectorAll("ytcp-visibility-scheduler, ytcp-datetime-picker")).find(visible)
                    || doc.querySelector("ytcp-visibility-scheduler, ytcp-datetime-picker");
                const scope = sched || doc;
                const dateTrigger = scope.querySelector("#datepicker-trigger, ytcp-text-dropdown-trigger");
                let dateText = dateTrigger ? (dateTrigger.innerText || dateTrigger.textContent || "").replace(/\\s+/g, " ").trim() : "";
                const inputs = Array.from(scope.querySelectorAll("input"));
                let timeText = "";
                for (const inp of inputs) {
                    const val = (inp.value || "").replace(/\\s+/g, " ").trim();
                    if (/\\d{1,2}:\\d{2}/.test(val)) {
                        timeText = val;
                    } else if (!dateText && val) {
                        dateText = val;
                    }
                }
                const lang = (doc.documentElement && doc.documentElement.lang) ? String(doc.documentElement.lang) : "";
                const bodyTxt = sched ? (sched.innerText || "") : (doc.body ? doc.body.innerText || "" : "");
                const isVi = /^vi/i.test(lang) || /\\bthg\\b|tháng|lên lịch|chế độ hiển thị/i.test(dateText + " " + bodyTxt);
                return { date_text: dateText, time_text: timeText, lang, is_vi: isVi };
            }"""
        )
        return state if isinstance(state, dict) else {}
    except Exception:
        return {}


def _select_calendar_day_fallback(page: Any, dt: datetime) -> bool:
    """Fallback calendar popup selector if typing into ytcp-date-picker input does not commit."""
    target_iso = dt.strftime("%Y-%m-%d")
    month_name_en = EN_MONTH_ABBR[dt.month]
    try:
        clicked = bool(page.evaluate(
            """([targetIso, dayStr, monthNumStr, monthEn, yearStr]) => {
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
                };
                const pickers = Array.from(document.querySelectorAll("ytcp-date-picker, ytcp-date-picker-dialog, tp-yt-paper-dialog")).filter(visible);
                for (const picker of pickers) {
                    const cells = Array.from(picker.querySelectorAll("[data-date], [aria-label], td button, .calendar-day, button"));
                    for (const cell of cells) {
                        if (!visible(cell)) continue;
                        const dataDate = cell.getAttribute("data-date") || "";
                        const aria = (cell.getAttribute("aria-label") || "").replace(/\\s+/g, " ").trim();
                        if (dataDate === targetIso) {
                            cell.click();
                            return true;
                        }
                        if (aria && aria.includes(yearStr) && aria.includes(dayStr)
                            && (aria.toLowerCase().includes(monthEn.toLowerCase()) || aria.includes("thg " + monthNumStr) || aria.includes("tháng " + monthNumStr))) {
                            cell.click();
                            return true;
                        }
                    }
                }
                return false;
            }""",
            [target_iso, str(dt.day), str(dt.month), month_name_en, str(dt.year)],
        ))
        if clicked:
            page.wait_for_timeout(400)
        return clicked
    except Exception:
        return False


def _fill_schedule_datetime(
    page: Any,
    schedule_at: str,
    *,
    debug_dir: Path = DEBUG_DIR,
) -> None:
    dt = datetime.fromisoformat(schedule_at.strip().replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone()
    target_date = (dt.year, dt.month, dt.day)
    target_time = (dt.hour, dt.minute)

    initial_state = _read_scheduler_state(page)
    existing_date = str(initial_state.get("date_text") or "")
    existing_time = str(initial_state.get("time_text") or "")
    is_vi = bool(initial_state.get("is_vi"))
    prefer_dmy = is_vi or bool(re.search(r"\bthg\b|tháng", existing_date, flags=re.IGNORECASE))

    date_candidates = format_schedule_date_candidates(dt, existing_date, is_vi=is_vi)
    time_candidates = format_schedule_time_candidates(dt, existing_time)

    # 1. Set Date cleanly (with fallback to date-picker input / calendar day selection)
    if parse_studio_date(existing_date, prefer_dmy=prefer_dmy) != target_date:
        date_set = False
        date_trigger = page.locator(
            "ytcp-visibility-scheduler #datepicker-trigger, "
            "ytcp-datetime-picker #datepicker-trigger, "
            "ytcp-datetime-picker ytcp-text-dropdown-trigger, "
            "ytcp-visibility-scheduler ytcp-text-dropdown-trigger"
        ).first
        if _is_visible_locator(date_trigger, timeout_ms=2_000):
            date_trigger.click(timeout=2_000)
            page.wait_for_timeout(300)

        date_input = page.locator(
            "ytcp-date-picker input, ytcp-date-picker-dialog input, "
            "tp-yt-paper-dialog ytcp-date-picker input, "
            "ytcp-visibility-scheduler input[aria-label*='date' i], "
            "ytcp-visibility-scheduler input[aria-label*='ngày' i]"
        ).first
        if _is_visible_locator(date_input, timeout_ms=1_500):
            select_all = "Meta+A" if sys.platform == "darwin" else "Control+A"
            for date_cand in date_candidates:
                try:
                    date_input.click(timeout=1_500)
                    date_input.press(select_all, timeout=1_000)
                    date_input.press("Backspace", timeout=1_000)
                except Exception:
                    pass
                date_input.fill(date_cand, timeout=2_000)
                page.keyboard.press("Enter")
                page.wait_for_timeout(350)
                cur_state = _read_scheduler_state(page)
                if parse_studio_date(str(cur_state.get("date_text") or ""), prefer_dmy=prefer_dmy) == target_date:
                    date_set = True
                    break

        if not date_set:
            _select_calendar_day_fallback(page, dt)

    # 2. Set Time cleanly (typing or selecting dropdown option)
    time_input_locators = [
        page.locator("ytcp-visibility-scheduler ytcp-time-of-day-picker input, ytcp-datetime-picker ytcp-time-of-day-picker input").first,
    ]
    try:
        all_sched_inputs = page.locator("ytcp-visibility-scheduler input, ytcp-datetime-picker input").all()
    except Exception:
        all_sched_inputs = []
    for inp in all_sched_inputs:
        if not _is_visible_locator(inp, timeout_ms=400):
            continue
        val = ""
        try:
            val = inp.input_value(timeout=500)
        except Exception:
            val = ""
        if ":" in val or any(tok in val.upper() for tok in ("AM", "PM", "SA", "CH")):
            time_input_locators.insert(0, inp)
            break

    time_set = False
    select_all = "Meta+A" if sys.platform == "darwin" else "Control+A"
    for time_inp in time_input_locators:
        if not _is_visible_locator(time_inp, timeout_ms=800):
            continue
        for time_cand in time_candidates:
            try:
                time_inp.click(timeout=1_500)
                time_inp.press(select_all, timeout=1_000)
                time_inp.press("Backspace", timeout=1_000)
            except Exception:
                pass
            time_inp.fill(time_cand, timeout=2_000)
            page.wait_for_timeout(200)

            # Check if a dropdown option matches target time
            option_clicked = bool(page.evaluate(
                """(cand) => {
                    const norm = (s) => (s || "").replace(/[\\s\\u00a0\\u202f]+/g, " ").trim().toLowerCase();
                    const want = norm(cand);
                    const opts = Array.from(document.querySelectorAll("ytcp-time-of-day-picker tp-yt-paper-item, tp-yt-paper-dialog tp-yt-paper-item, [role='option']"));
                    for (const opt of opts) {
                        const r = opt.getBoundingClientRect();
                        const s = getComputedStyle(opt);
                        if (r.width <= 0 || r.height <= 0 || s.display === "none") continue;
                        if (norm(opt.innerText || opt.textContent || "") === want) {
                            opt.scrollIntoView({ block: "center" });
                            opt.click();
                            return true;
                        }
                    }
                    return false;
                }""",
                time_cand,
            ))
            if not option_clicked:
                page.keyboard.press("Enter")
                page.keyboard.press("Tab")
            page.wait_for_timeout(350)

            cur_state = _read_scheduler_state(page)
            if parse_studio_time(str(cur_state.get("time_text") or "")) == target_time:
                time_set = True
                break
        if time_set:
            break

    # 3. Read back displayed date and time on ytcp-visibility-scheduler and fail-fast on mismatch
    page.wait_for_timeout(300)
    final_state = _read_scheduler_state(page)
    raw_date = str(final_state.get("date_text") or "")
    raw_time = str(final_state.get("time_text") or "")
    final_prefer_dmy = prefer_dmy or bool(final_state.get("is_vi"))
    got_date = parse_studio_date(raw_date, prefer_dmy=final_prefer_dmy)
    got_time = parse_studio_time(raw_time)

    if got_date != target_date or got_time != target_time:
        shot = save_debug_screenshot(page, "schedule-datetime-mismatch", debug_dir)
        shot_note = f" (screenshot: {shot})" if shot else ""
        raise RuntimeError(
            f"Schedule datetime verification mismatch on ytcp-visibility-scheduler: "
            f"expected {dt.strftime('%Y-%m-%d %H:%M')}, got date={raw_date!r} ({got_date}) "
            f"time={raw_time!r} ({got_time}){shot_note}"
        )


def _read_upload_progress_label(page: Any) -> str:
    """Read the footer upload/processing status label inside ytcp-uploads-dialog."""
    try:
        raw = str(page.evaluate(
            """() => {
                const dlg = document.querySelector("ytcp-uploads-dialog, ytcp-video-upload-dialog");
                if (!dlg) return "";
                const nodes = Array.from(dlg.querySelectorAll(
                    "ytcp-video-upload-progress, .progress-label, #progress-status-text, .left-button-area span"
                ));
                const parts = [];
                for (const el of nodes) {
                    const t = (el.innerText || el.textContent || "").replace(/\\s+/g, " ").trim();
                    if (t) parts.push(t);
                }
                return Array.from(new Set(parts)).join(" | ");
            }"""
        ) or "")
        return unicodedata.normalize("NFC", raw)
    except Exception:
        return ""


def _wait_for_upload_complete(
    page: Any,
    timeout_s: float = DEFAULT_UPLOAD_TIMEOUT_S,
    stall_timeout_s: float = DEFAULT_STALL_TIMEOUT_S,
) -> None:
    """Wait until video transfer reaches 100% / ready to save/publish."""
    complete_re = re.compile(
        r"upload(?: is)? complete|upload completed|checks complete|"
        r"processing (?:hd|sd|4k|version|complete)|"
        r"(?:uploaded|đã tải lên|đã tải được)\s*100%|100%\s*(?:uploaded|đã tải)|"
        r"đã tải (?:video )?xong|tải lên hoàn tất|kiểm tra hoàn tất|"
        r"đã kiểm tra xong|không (?:tìm|phát hiện) thấy vấn đề nào|"
        r"không phát hiện vấn đề nào|đang xử lý (?:bản |độ phân giải )?(?:sd|hd|4k)|"
        r"đã hoàn tất quá trình (?:tải lên|xử lý)",
        flags=re.IGNORECASE,
    )
    active_re = re.compile(
        r"uploading\s*\d*%?|still uploading|upload in progress|after the file is uploaded|"
        r"đang tải(?:\s+video)?\s+lên|vẫn đang tải|"
        r"đã tải (?:được|lên)\s*(?!100\b)\d+%|còn\s*(?:chưa đầy\s*)?\d+\s*(?:giây|phút|giờ)|"
        r"sau khi video được tải lên",
        flags=re.IGNORECASE,
    )
    failed_re = re.compile(
        r"processing (?:has )?(?:abandoned|stopped|failed)|unable to process|"
        r"đã ngừng xử lý|không tải được video lên|quá trình tải lên bị gián đoạn",
        flags=re.IGNORECASE,
    )

    deadline = time.monotonic() + timeout_s
    last_change_at = time.monotonic()
    last_sig = ""
    last_logged_progress = ""
    while time.monotonic() < deadline:
        text = _collect_dialog_text(page)
        progress_label = _read_upload_progress_label(page)
        status_text = f"{progress_label}\n{text}" if progress_label else text
        if failed_re.search(status_text):
            raise RuntimeError(f"YouTube upload/processing failed: {(progress_label or text)[:240]}")

        is_active = bool(active_re.search(progress_label or status_text))
        if progress_label and progress_label != last_logged_progress:
            last_logged_progress = progress_label
            _log(f"upload progress: {progress_label[:160]}")

        if complete_re.search(progress_label or status_text) and not is_active:
            return

        sig = hashlib.sha256(status_text.encode("utf-8", errors="replace")).hexdigest()
        if sig != last_sig:
            last_sig = sig
            last_change_at = time.monotonic()
        if time.monotonic() - last_change_at > stall_timeout_s:
            raise RuntimeError(
                f"YouTube upload stalled for >{int(stall_timeout_s)}s: {(progress_label or text)[:240]}"
            )
        page.wait_for_timeout(2_000)
    raise RuntimeError(f"Timed out waiting for YouTube upload 100% after {int(timeout_s)}s.")


def extract_youtube_video_id(url: str | None) -> str | None:
    """Extract an 11-character YouTube video ID from watch/short/youtu.be URLs."""
    if not url:
        return None
    match = re.search(
        r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^#]*&)?v=|shorts/|embed/|v/))([a-zA-Z0-9_-]{11})",
        url,
    )
    return match.group(1) if match else None


def find_youtube_view_url(page: Any) -> str | None:
    """Locate the published/uploaded YouTube video URL inside Studio UI."""
    try:
        href = page.evaluate(
            """() => {
                const links = Array.from(document.querySelectorAll("a[href*='youtu.be/'], a[href*='youtube.com/watch'], a[href*='youtube.com/shorts/']"));
                for (const a of links) {
                    if (a.href) return String(a.href);
                }
                const txt = (document.body?.innerText || "");
                const m = txt.match(/https?:\\/\\/(?:youtu\\.be\\/|www\\.youtube\\.com\\/(?:watch\\?v=|shorts\\/))[a-zA-Z0-9_-]{11}/);
                return m ? m[0] : null;
            }"""
        )
        return str(href) if href else None
    except Exception:
        return None


def _is_upload_dialog_open(page: Any) -> bool:
    try:
        return bool(page.evaluate(
            """() => {
                const visible = (el) => {
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
                };
                const inner = Array.from(document.querySelectorAll(
                    "ytcp-uploads-dialog tp-yt-paper-dialog#dialog, ytcp-video-upload-dialog tp-yt-paper-dialog#dialog"
                ));
                if (inner.length) return inner.some(visible);
                return Array.from(document.querySelectorAll("ytcp-uploads-dialog, ytcp-video-upload-dialog")).some(visible);
            }"""
        ))
    except Exception:
        return False


def _click_final_action_and_confirm(page: Any, visibility: str) -> str | None:
    label_map = {
        "public": re.compile(r"^(publish|post|xuất bản|đăng)$", flags=re.IGNORECASE),
        "scheduled": re.compile(r"schedule|lên lịch|đặt lịch", flags=re.IGNORECASE),
        "private": re.compile(r"^(save|done|lưu|xong)$", flags=re.IGNORECASE),
        "unlisted": re.compile(r"^(save|done|lưu|xong)$", flags=re.IGNORECASE),
    }
    btn_re = label_map[visibility]
    clicked = _click_first_visible([
        page.locator("ytcp-uploads-dialog #done-button, ytcp-video-upload-dialog #done-button").first,
        page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").get_by_role("button", name=btn_re).last,
    ], timeout_ms=10_000)
    if not clicked:
        raise RuntimeError(f"Could not click final '{visibility}' action button (#done-button).")

    if visibility == "scheduled":
        page.wait_for_timeout(800)
        warning_dlg = page.locator("ytcp-dialog, tp-yt-paper-dialog, [role='dialog']").filter(
            has_text=re.compile(
                r"still checking your content|still uploading|vẫn đang kiểm tra|chúng tôi vẫn đang kiểm tra|vẫn đang tải lên",
                re.IGNORECASE,
            )
        ).last
        if _is_visible_locator(warning_dlg, timeout_ms=2_500):
            _click_first_visible([
                warning_dlg.get_by_role("button", name=re.compile(r"^(got it|ok|schedule|đã hiểu|lên lịch)$", re.IGNORECASE)).last,
                warning_dlg.locator("ytcp-button, button").filter(
                    has_text=re.compile(r"^(got it|ok|schedule|đã hiểu|lên lịch)$", re.IGNORECASE)
                ).last,
            ])
            page.wait_for_timeout(600)
            if _is_upload_dialog_open(page):
                _click_first_visible([
                    page.locator("ytcp-uploads-dialog #done-button, ytcp-video-upload-dialog #done-button").first,
                ], timeout_ms=3_000)

    final_re = re.compile(
        r"video published|video scheduled|has been scheduled|saved|"
        r"đã lưu|đã xuất bản|đã lên lịch|video sẽ được chuyển sang chế độ công khai|sẽ phát hành",
        flags=re.IGNORECASE,
    )
    deadline = time.monotonic() + 60.0
    view_url: str | None = None
    confirmed = False
    while time.monotonic() < deadline:
        view_url = find_youtube_view_url(page) or view_url
        body_text = ""
        try:
            body_text = unicodedata.normalize("NFC", page.locator("body").inner_text(timeout=1_000))
        except Exception:
            pass
        share_open = _is_visible_locator(
            page.locator("ytcp-video-share-dialog tp-yt-paper-dialog, ytcp-post-publish-dialog tp-yt-paper-dialog, ytcp-video-share-dialog, ytcp-post-publish-dialog").first,
            timeout_ms=250,
        )
        dialog_open = _is_upload_dialog_open(page)
        if final_re.search(body_text) or share_open or not dialog_open:
            confirmed = True
            break
        page.wait_for_timeout(500)

    if not confirmed:
        raise RuntimeError(
            f"Timed out waiting for YouTube Studio to confirm '{visibility}' publish/schedule (upload dialog stayed open)."
        )

    page.wait_for_timeout(1_200)
    # Dismiss share confirmation dialog if shown so tab stays tidy before closing
    _click_first_visible([
        page.locator("ytcp-video-share-dialog #close-button, ytcp-post-publish-dialog #close-button").last,
        page.locator("ytcp-video-share-dialog, ytcp-post-publish-dialog").get_by_role(
            "button", name=re.compile(r"^(close|done|đóng|xong)$", re.IGNORECASE)
        ).last,
    ], timeout_ms=1_500)
    return view_url


# ---------------------------------------------------------------------------
# End-to-End Runner (CDP Attach -> New Tab -> Verify / Upload -> Close Tab)
# ---------------------------------------------------------------------------

def _resolve_cdp_url(attached: Any, port: int) -> str:
    if isinstance(attached, str) and attached.strip():
        return attached.strip()
    if isinstance(attached, dict):
        for key in ("cdp_url", "ws_url", "browser_url", "url"):
            val = attached.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        if "port" in attached:
            return f"http://127.0.0.1:{attached['port']}"
    for attr in ("cdp_url", "ws_url", "url"):
        val = getattr(attached, attr, None)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return f"http://127.0.0.1:{port}"


def run_upload(
    job: UploadJob,
    *,
    profile: str = DEFAULT_PROFILE,
    port: int = DEFAULT_CDP_PORT,
    dry_run: bool = False,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Validate job, attach to Chrome over CDP in a new tab, verify Studio, and upload."""
    validate_upload_job(job)
    profile_dir = resolve_profile_dir(profile)

    from tools import browser_session
    from playwright.sync_api import sync_playwright

    attached = browser_session.ensure_attached_cdp(str(profile_dir), port, auto_start=True)
    cdp_url = _resolve_cdp_url(attached, port)

    warnings: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url, timeout=30_000)
        if not browser.contexts:
            raise RuntimeError(f"No Chrome browser context exposed over CDP at {cdp_url}")
        ctx = browser.contexts[0]
        page = ctx.new_page()
        try:
            studio_state = retry_ui_step(
                page,
                "verify_studio",
                lambda: open_youtube_studio_and_verify(page, debug_dir=debug_dir),
                attempts=3,
                debug_dir=debug_dir,
            )
            channel_guard_info = retry_ui_step(
                page,
                "verify_target_channel",
                lambda: ensure_target_channel_active(
                    page,
                    target_channel_id=job.target_channel_id,
                    target_channel_name=job.target_channel_name,
                    forbidden_channel_ids=job.forbidden_channel_ids,
                    debug_dir=debug_dir,
                ),
                attempts=2,
                debug_dir=debug_dir,
            )
            studio_state["channel_id"] = channel_guard_info["channel_id"]
            studio_state["channel_name"] = channel_guard_info.get("channel_name")

            surface_method = retry_ui_step(
                page,
                "open_upload_dialog",
                lambda: open_upload_dialog(
                    page,
                    debug_dir=debug_dir,
                    channel_id=channel_guard_info.get("channel_id"),
                ),
                attempts=3,
                debug_dir=debug_dir,
            )

            if dry_run:
                return {
                    "status": "dry_run_ok",
                    "dry_run": True,
                    "auth_status": studio_state.get("status", "ready"),
                    "cdp_url": cdp_url,
                    "profile_dir": str(profile_dir),
                    "studio": studio_state,
                    "active_channel_id": channel_guard_info["channel_id"],
                    "active_channel_name": channel_guard_info.get("channel_name"),
                    "channel_verified": True,
                    "channel_guard": channel_guard_info,
                    "playlist": job.playlist,
                    "upload_surface_detected": True,
                    "upload_surface_ready": True,
                    "upload_surface_method": surface_method,
                    "video_exists": job.video_path.is_file() and job.video_path.stat().st_size > 0,
                    "thumbnail_exists": bool(
                        job.thumbnail_path
                        and not job.is_short
                        and job.thumbnail_path.is_file()
                        and job.thumbnail_path.stat().st_size > 0
                    ),
                    "subtitles_exists": bool(
                        job.subtitles_path
                        and not job.is_short
                        and job.subtitles_path.is_file()
                        and job.subtitles_path.stat().st_size > 0
                    ),
                    "is_short": job.is_short,
                    "job": job.to_summary(),
                }

            _verify_active_channel_on_page(page, job, stage="before-attach", debug_dir=debug_dir)
            retry_ui_step(
                page,
                "attach_video_file",
                lambda: _attach_video_file(page, job.video_path),
                attempts=2,
                debug_dir=debug_dir,
            )
            retry_ui_step(
                page,
                "wait_details_surface",
                lambda: _wait_for_details_surface(page),
                attempts=2,
                debug_dir=debug_dir,
            )
            retry_ui_step(
                page,
                "fill_title_description",
                lambda: _fill_title_and_description(page, job),
                attempts=3,
                debug_dir=debug_dir,
            )
            if job.thumbnail_path and not job.is_short:
                retry_ui_step(
                    page,
                    "upload_thumbnail",
                    lambda: _upload_thumbnail(page, job.thumbnail_path, debug_dir=debug_dir),
                    attempts=3,
                    debug_dir=debug_dir,
                )
            if job.not_for_kids:
                retry_ui_step(
                    page,
                    "select_not_for_kids",
                    lambda: _select_not_made_for_kids(page),
                    attempts=3,
                    debug_dir=debug_dir,
                )
            playlist_warn: str | None = None
            playlist_chip_ok = False
            if job.playlist:
                playlist_warn = _select_or_create_playlist(
                    page,
                    job.playlist,
                    playlist_id=job.playlist_id,
                    allow_create_playlist=job.allow_create_playlist,
                )
                playlist_chip_ok, _ = _verify_playlist_chip(page, job.playlist)
            if job.tags:
                retry_ui_step(
                    page,
                    "fill_tags",
                    lambda: _open_show_more_and_fill_tags(page, job.tags),
                    attempts=3,
                    debug_dir=debug_dir,
                )

            retry_ui_step(
                page,
                "advance_to_video_elements",
                lambda: _advance_wizard_step(
                    page,
                    re.compile(
                        r"add subtitles|end screen|add cards|related video|video elements|"
                        r"thêm phụ đề|phụ đề|màn hình kết thúc|các thành phần của video|video có liên quan|video liên quan",
                        re.IGNORECASE,
                    ),
                    "Video elements",
                ),
                attempts=3,
                debug_dir=debug_dir,
            )

            if job.is_short and job.related_video_query:
                warn = _handle_related_video(page, job.related_video_query)
                if warn:
                    warnings.append(warn)
            subtitles_warn: str | None = None
            if job.subtitles_path and not job.is_short:
                subtitles_warn = _handle_subtitles_upload(page, job.subtitles_path)

            retry_ui_step(
                page,
                "advance_to_checks",
                lambda: _advance_wizard_step(
                    page,
                    re.compile(r"copyright|ad suitability|no issues found|checks complete|checking|bản quyền|kiểm tra", re.IGNORECASE),
                    "Checks",
                ),
                attempts=3,
                debug_dir=debug_dir,
            )
            retry_ui_step(
                page,
                "advance_to_visibility",
                lambda: _advance_wizard_step(
                    page,
                    re.compile(r"save or publish|who can watch your video|choose when to publish|lưu hoặc xuất bản|chế độ hiển thị", re.IGNORECASE),
                    "Visibility",
                ),
                attempts=3,
                debug_dir=debug_dir,
            )
            retry_ui_step(
                page,
                "select_visibility",
                lambda: _select_visibility(page, job.visibility, job.schedule_at, debug_dir=debug_dir),
                attempts=3,
                debug_dir=debug_dir,
            )

            _wait_for_upload_complete(page)
            _verify_active_channel_on_page(page, job, stage="before-finalize", debug_dir=debug_dir)
            view_url = retry_ui_step(
                page,
                "finalize_publish",
                lambda: _click_final_action_and_confirm(page, job.visibility),
                attempts=2,
                debug_dir=debug_dir,
            )
            video_url = view_url or find_youtube_view_url(page)
            video_id = extract_youtube_video_id(video_url)

            playlist_fallback_used = False
            if job.playlist:
                if video_id and (playlist_warn or not playlist_chip_ok):
                    playlist_fallback_used = True
                    _log(f"Verifying/applying playlist {job.playlist!r} on /video/{video_id}/edit ...")
                    edit_pl_warn = _ensure_playlist_on_edit(
                        page, video_id, job.playlist, job=job, debug_dir=debug_dir
                    )
                    if edit_pl_warn:
                        warnings.append(edit_pl_warn)
                elif playlist_warn:
                    warnings.append(playlist_warn)

            subtitles_fallback_used = False
            if job.subtitles_path and not job.is_short and subtitles_warn:
                if video_id:
                    subtitles_fallback_used = True
                    _log(f"Applying subtitles /translations fallback for {video_id} ...")
                    tr_warn = _upload_and_publish_subtitles_via_translations(
                        page, video_id, job.subtitles_path, job=job, debug_dir=debug_dir
                    )
                    if tr_warn:
                        warnings.append(subtitles_warn)
                        warnings.append(tr_warn)
                else:
                    warnings.append(subtitles_warn)

            return {
                "status": "uploaded",
                "dry_run": False,
                "video_id": video_id,
                "video_url": video_url,
                "studio_url": _safe_page_url(page),
                "active_channel_id": channel_guard_info["channel_id"],
                "active_channel_name": channel_guard_info.get("channel_name"),
                "channel_verified": True,
                "playlist": job.playlist,
                "playlist_fallback_used": playlist_fallback_used,
                "subtitles_fallback_used": subtitles_fallback_used,
                "visibility": job.visibility,
                "schedule_at": job.schedule_at,
                "warnings": warnings,
                "job": job.to_summary(),
            }
        finally:
            try:
                page.close()
            except Exception:
                pass
            # NEVER call ctx.close() on a shared CDP Chrome profile.
            try:
                browser.close()
            except Exception:
                pass


def run_update_thumbnail(
    video_id: str,
    thumbnail_path: Path,
    *,
    target_channel_id: str | None = DEFAULT_TARGET_CHANNEL_ID,
    target_channel_name: str | None = DEFAULT_TARGET_CHANNEL_NAME,
    forbidden_channel_ids: Sequence[str] = DEFAULT_FORBIDDEN_CHANNEL_IDS,
    profile: str = DEFAULT_PROFILE,
    port: int = DEFAULT_CDP_PORT,
    dry_run: bool = False,
    debug_dir: Path = DEBUG_DIR,
) -> dict[str, Any]:
    """Update and verify a custom thumbnail on an existing YouTube video via /edit."""
    clean_vid = (video_id or "").strip()
    if not clean_vid:
        raise ValueError("video_id cannot be empty for update-thumbnail.")
    thumb = Path(thumbnail_path).expanduser().resolve()
    thumb_bytes = _validate_thumbnail_file(thumb)

    job = UploadJob(
        video_path=thumb,
        title=f"Thumbnail Update ({clean_vid})",
        thumbnail_path=thumb,
        target_channel_id=target_channel_id,
        target_channel_name=target_channel_name,
        forbidden_channel_ids=tuple(forbidden_channel_ids),
    )

    from tools.browser_session import ensure_attached_cdp

    profile_dir = resolve_profile_dir(profile)
    cdp_url = ensure_attached_cdp(profile_dir=profile_dir, port=port, auto_start=True, minimized=True)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright Python package is not installed. Run: pip install playwright"
        ) from exc

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        if not browser.contexts:
            raise RuntimeError(f"Attached Chrome at {cdp_url} has no open browser contexts.")
        ctx = browser.contexts[0]
        page = ctx.new_page()
        try:
            studio_state = open_youtube_studio_and_verify(page, debug_dir=debug_dir)
            if studio_state.get("status") != "ready":
                raise RuntimeError(f"YouTube Studio is not ready: {studio_state}")
            channel_guard_info = ensure_target_channel_active(
                page,
                target_channel_id=job.target_channel_id,
                target_channel_name=job.target_channel_name,
                forbidden_channel_ids=job.forbidden_channel_ids,
                debug_dir=debug_dir,
            )
            if dry_run:
                edit_url = f"https://studio.youtube.com/video/{clean_vid}/edit"
                _navigate_studio(page, edit_url)
                _verify_video_route_channel_guard(
                    page,
                    job,
                    stage="dry-run-edit-thumbnail",
                    debug_dir=debug_dir,
                )
                return {
                    "status": "dry_run_ok",
                    "dry_run": True,
                    "video_id": clean_vid,
                    "thumbnail_path": str(thumb),
                    "thumbnail_bytes": thumb_bytes,
                    "active_channel_id": channel_guard_info["channel_id"],
                    "active_channel_name": channel_guard_info.get("channel_name"),
                    "channel_verified": True,
                }
            res = _upload_thumbnail_on_edit(page, clean_vid, thumb, job=job, debug_dir=debug_dir)
            res["active_channel_id"] = channel_guard_info["channel_id"]
            res["active_channel_name"] = channel_guard_info.get("channel_name")
            res["channel_verified"] = True
            res["dry_run"] = False
            return res
        finally:
            try:
                page.close()
            except Exception:
                pass
            try:
                browser.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="upload_youtube",
        description="Upload a Papercraft video or Short to YouTube Studio over CDP.",
    )
    parser.add_argument("--package", help="Path to youtube-package.md")
    parser.add_argument("--update-thumbnail", metavar="VIDEO_ID", help="Update thumbnail on an existing YouTube video ID via /edit")
    parser.add_argument("--asset", default="main", help="Asset key in package (main, short01, short02, ...)")
    parser.add_argument("--title-index", type=int, default=1, help="1-based title option index under ## 1.")
    parser.add_argument("--video", help="Override video file path")
    parser.add_argument("--title", help="Override video title")
    parser.add_argument("--description", help="Override video description text")
    parser.add_argument("--description-file", help="Override description from UTF-8 text file")
    parser.add_argument("--tags", help="Override comma-separated tags")
    parser.add_argument("--thumbnail", help="Override thumbnail image path")
    parser.add_argument("--subtitles", help="Override .srt subtitles path")
    parser.add_argument("--related-video", help="Override related video search query (Shorts)")
    parser.add_argument(
        "--visibility",
        default="private",
        choices=list(VALID_VISIBILITIES),
        help="YouTube publish visibility (default: private)",
    )
    parser.add_argument("--schedule-at", help="ISO-8601 datetime when --visibility=scheduled")
    parser.add_argument(
        "--target-channel-id",
        default=DEFAULT_TARGET_CHANNEL_ID,
        help=f"Required active YouTube channel ID (default: {DEFAULT_TARGET_CHANNEL_ID})",
    )
    parser.add_argument(
        "--target-channel-name",
        default=DEFAULT_TARGET_CHANNEL_NAME,
        help=f"Expected active YouTube channel name (default: {DEFAULT_TARGET_CHANNEL_NAME})",
    )
    parser.add_argument(
        "--forbidden-channel-ids",
        nargs="+",
        default=list(DEFAULT_FORBIDDEN_CHANNEL_IDS),
        help="Channel IDs hard-blocked from upload (comma or space separated)",
    )
    parser.add_argument(
        "--playlist",
        default=None,
        help="Optional YouTube playlist name to select (or create when --allow-create-playlist is set)",
    )
    parser.add_argument(
        "--playlist-id",
        default=None,
        help="Optional canonical YouTube playlist ID to match in playlist dialog",
    )
    parser.add_argument(
        "--allow-create-playlist",
        action="store_true",
        help="Allow creating a new playlist if --playlist is not found (default: False to prevent duplicates)",
    )
    parser.add_argument("--profile", default=DEFAULT_PROFILE, help="Chrome profile name or path (default: life)")
    parser.add_argument("--port", type=int, default=DEFAULT_CDP_PORT, help=f"CDP port (default: {DEFAULT_CDP_PORT})")
    parser.add_argument("--dry-run", action="store_true", help="Verify metadata, CDP attach, and Studio upload surface without uploading")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    return parser


def build_job_from_args(args: argparse.Namespace) -> UploadJob:
    """Construct and validate an ``UploadJob`` from parsed CLI arguments."""
    if args.package:
        job = parse_youtube_package(
            args.package,
            asset=args.asset,
            title_index=args.title_index,
            validate=False,
        )
    else:
        if not args.video:
            raise ValueError("Either --package or --video must be provided.")
        if not args.title:
            raise ValueError("--title is required when --package is not provided.")
        is_short = str(args.asset).lower().startswith("short")
        job = UploadJob(
            video_path=Path(args.video).expanduser().resolve(),
            title=args.title.strip(),
            is_short=is_short,
            asset=args.asset,
        )

    if args.video:
        job.video_path = Path(args.video).expanduser().resolve()
    if args.title is not None:
        job.title = args.title.strip()
    if args.description_file:
        desc_path = Path(args.description_file).expanduser().resolve()
        if not desc_path.is_file():
            raise FileNotFoundError(f"Description file not found: {desc_path}")
        job.description = desc_path.read_text(encoding="utf-8").strip()
    if args.description is not None:
        job.description = args.description
    if args.tags is not None:
        job.tags = _normalize_tags(args.tags)
    if args.thumbnail is not None:
        job.thumbnail_path = Path(args.thumbnail).expanduser().resolve()
    if args.subtitles is not None:
        job.subtitles_path = Path(args.subtitles).expanduser().resolve()
    if args.related_video is not None:
        job.related_video_query = args.related_video.strip() or None

    visibility = args.visibility
    if args.schedule_at and visibility == "private":
        visibility = "scheduled"
    elif args.schedule_at and visibility != "scheduled":
        raise ValueError(f"--schedule-at cannot be combined with --visibility={visibility}")
    job.visibility = visibility
    job.schedule_at = args.schedule_at.strip() if args.schedule_at else None

    target_channel_id = getattr(args, "target_channel_id", DEFAULT_TARGET_CHANNEL_ID)
    target_channel_name = getattr(args, "target_channel_name", DEFAULT_TARGET_CHANNEL_NAME)
    raw_forbidden = getattr(args, "forbidden_channel_ids", DEFAULT_FORBIDDEN_CHANNEL_IDS)
    if isinstance(raw_forbidden, str):
        raw_forbidden = [raw_forbidden]
    forbidden_list: list[str] = []
    for item in raw_forbidden or ():
        for part in str(item).split(","):
            cleaned = part.strip()
            if cleaned and cleaned not in forbidden_list:
                forbidden_list.append(cleaned)
    for default_bad in DEFAULT_FORBIDDEN_CHANNEL_IDS:
        if default_bad not in forbidden_list:
            forbidden_list.append(default_bad)

    job.target_channel_id = target_channel_id.strip() if isinstance(target_channel_id, str) and target_channel_id.strip() else None
    job.target_channel_name = target_channel_name.strip() if isinstance(target_channel_name, str) and target_channel_name.strip() else None
    job.forbidden_channel_ids = tuple(forbidden_list)
    raw_playlist = getattr(args, "playlist", None)
    job.playlist = raw_playlist.strip() if isinstance(raw_playlist, str) and raw_playlist.strip() else None
    raw_playlist_id = getattr(args, "playlist_id", None)
    job.playlist_id = raw_playlist_id.strip() if isinstance(raw_playlist_id, str) and raw_playlist_id.strip() else None
    job.allow_create_playlist = bool(getattr(args, "allow_create_playlist", False))

    return validate_upload_job(job)


def _parse_channel_guard_cli(args: argparse.Namespace) -> tuple[str | None, str | None, tuple[str, ...]]:
    target_channel_id = getattr(args, "target_channel_id", DEFAULT_TARGET_CHANNEL_ID)
    target_channel_name = getattr(args, "target_channel_name", DEFAULT_TARGET_CHANNEL_NAME)
    raw_forbidden = getattr(args, "forbidden_channel_ids", DEFAULT_FORBIDDEN_CHANNEL_IDS)
    if isinstance(raw_forbidden, str):
        raw_forbidden = [raw_forbidden]
    forbidden_list: list[str] = []
    for item in raw_forbidden or ():
        for part in str(item).split(","):
            cleaned = part.strip()
            if cleaned and cleaned not in forbidden_list:
                forbidden_list.append(cleaned)
    for default_bad in DEFAULT_FORBIDDEN_CHANNEL_IDS:
        if default_bad not in forbidden_list:
            forbidden_list.append(default_bad)
    cid = target_channel_id.strip() if isinstance(target_channel_id, str) and target_channel_id.strip() else None
    cname = target_channel_name.strip() if isinstance(target_channel_name, str) and target_channel_name.strip() else None
    return cid, cname, tuple(forbidden_list)


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        if getattr(args, "update_thumbnail", None):
            if not args.thumbnail:
                raise ValueError("--thumbnail is required when --update-thumbnail is specified.")
            cid, cname, forbidden = _parse_channel_guard_cli(args)
            result = run_update_thumbnail(
                args.update_thumbnail,
                Path(args.thumbnail),
                target_channel_id=cid,
                target_channel_name=cname,
                forbidden_channel_ids=forbidden,
                profile=args.profile,
                port=args.port,
                dry_run=args.dry_run,
            )
        else:
            job = build_job_from_args(args)
            result = run_upload(
                job,
                profile=args.profile,
                port=args.port,
                dry_run=args.dry_run,
            )
    except Exception as exc:  # noqa: BLE001
        payload = {"error": str(exc), "type": type(exc).__name__}
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
