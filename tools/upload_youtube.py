"""YouTube Studio browser uploader for Papercraft publishing packages.

Supports running both directly (`python tools/upload_youtube.py`) and as a
module (`python -m tools.upload_youtube`), attaching over CDP to an existing
Chrome profile via ``tools.browser_session.ensure_attached_cdp``.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable, TypeVar

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.browser_session import DEFAULT_CDP_PORT  # noqa: E402

DEFAULT_PROFILE = "life"
DEBUG_DIR = REPO_ROOT / ".upload-debug"
MAX_TITLE_CHARS = 100
MAX_DESCRIPTION_CHARS = 5000
MAX_TAGS_CHARS = 500
VALID_VISIBILITIES = ("private", "unlisted", "public", "scheduled")

YOUTUBE_HOME_URL = "https://studio.youtube.com/"
YOUTUBE_UPLOAD_URL = "https://studio.youtube.com/channel/UC/videos/upload?d=ud"

DEFAULT_UPLOAD_TIMEOUT_S = 45 * 60.0
DEFAULT_STALL_TIMEOUT_S = 8 * 60.0

T = TypeVar("T")


class NonRetryableUploadError(RuntimeError):
    """Error that should fail fast without retrying UI actions."""


class LoginRequiredError(NonRetryableUploadError):
    """Raised when the Chrome profile is not signed into YouTube Studio."""


class ChallengeBlockedError(NonRetryableUploadError):
    """Raised when Google/YouTube shows a CAPTCHA or identity verification challenge."""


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

    def to_summary(self) -> dict[str, Any]:
        """Return a JSON-serializable summary of this job."""
        data = asdict(self)
        for key in ("video_path", "thumbnail_path", "subtitles_path", "package_path"):
            if data[key] is not None:
                data[key] = str(data[key])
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
        if job.thumbnail_path.stat().st_size <= 0:
            raise ValueError(f"Thumbnail file is empty (0 bytes): {job.thumbnail_path}")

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
            channel_match = re.search(r"/channel/([^/?#]+)", url)
            return {
                "status": "ready",
                "url": url,
                "channel_id": channel_match.group(1) if channel_match else None,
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


def open_upload_dialog(page: Any, debug_dir: Path = DEBUG_DIR) -> str:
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
    _navigate_studio(page, YOUTUBE_UPLOAD_URL)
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


def _attach_video_file(page: Any, video_path: Path) -> None:
    for selector in (
        "ytcp-uploads-dialog input[type='file'][accept*='video']",
        "ytcp-uploads-dialog input[type='file'][accept*='.mp4']",
        "ytcp-video-upload-dialog input[type='file'][accept*='video']",
        "ytcp-uploads-dialog input[type='file']",
        "input[type='file']",
    ):
        loc = page.locator(selector).first
        try:
            if loc.count() > 0:
                loc.set_input_files(str(video_path), timeout=15_000)
                return
        except Exception:
            continue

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


def _upload_thumbnail(page: Any, thumbnail_path: Path) -> None:
    for selector in (
        "ytcp-uploads-dialog ytcp-thumbnail-uploader input#file-loader[accept*='image']",
        "ytcp-uploads-dialog ytcp-thumbnail-uploader #file-loader input[type='file']",
        "ytcp-uploads-dialog input[type='file'][accept*='image']",
        "ytcp-video-upload-dialog input[type='file'][accept*='image']",
    ):
        loc = page.locator(selector).first
        try:
            if loc.count() > 0:
                loc.set_input_files(str(thumbnail_path), timeout=10_000)
                page.wait_for_timeout(800)
                break
        except Exception:
            continue
    else:
        picker_locators = [
            page.locator("ytcp-uploads-dialog ytcp-thumbnail-uploader button#select-button").first,
            page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").get_by_role(
                "button", name=re.compile(r"upload thumbnail|upload file|tải hình thu nhỏ", re.IGNORECASE)
            ).first,
        ]
        uploaded = False
        for picker in picker_locators:
            if not _is_visible_locator(picker, timeout_ms=500):
                continue
            try:
                with page.expect_file_chooser(timeout=5_000) as fc_info:
                    picker.click(timeout=5_000)
                fc_info.value.set_files(str(thumbnail_path))
                uploaded = True
                break
            except Exception:
                continue
        if not uploaded:
            raise RuntimeError("Could not find YouTube thumbnail upload input or button.")

    # Verify phone verification prompt did not block thumbnail upload
    verify_prompt = page.evaluate(
        """() => {
            const pat = /verify your phone number|add custom thumbnails|xác minh số điện thoại|hình thu nhỏ tuỳ chỉnh/i;
            const dialogs = Array.from(document.querySelectorAll("tp-yt-paper-dialog, ytcp-dialog, [role='dialog']"));
            for (const d of dialogs) {
                if (d.closest("ytcp-uploads-dialog, ytcp-video-upload-dialog")) continue;
                const r = d.getBoundingClientRect();
                const s = getComputedStyle(d);
                if (r.width > 0 && r.height > 0 && s.display !== "none" && pat.test(d.textContent || "")) {
                    return true;
                }
            }
            return false;
        }"""
    )
    if verify_prompt:
        raise NonRetryableUploadError(
            "YouTube custom thumbnails require phone verification on this channel."
        )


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
            const scope = Array.from(document.querySelectorAll("ytcp-uploads-dialog, ytcp-video-upload-dialog")).find(visible) || document.body;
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
        return str(page.evaluate(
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
            const dialogs = Array.from(document.querySelectorAll("ytcp-uploads-dialog, ytcp-video-upload-dialog")).filter(visible);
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
            const dlg = Array.from(document.querySelectorAll("ytcp-uploads-dialog, ytcp-video-upload-dialog")).find(visible);
            if (!dlg) return false;
            const cards = Array.from(dlg.querySelectorAll("ytcp-video-upload-add-element, ytcp-video-elements-card, ytcp-card, [role='listitem'], section, div"))
                .filter((el) => visible(el) && incPat.test(el.textContent || "") && !excPat.test(el.textContent || ""));
            for (const card of cards) {
                const rect = card.getBoundingClientRect();
                if (rect.height < 36 || rect.height > 200) continue;
                const btn = Array.from(card.querySelectorAll("button, ytcp-button, tp-yt-paper-button, [role='button']"))
                    .find((b) => visible(b) && enabled(b) && addPat.test((b.textContent || "").trim()));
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
            r"add related video|related video|thêm video có liên quan|video có liên quan",
            r"add subtitles?|thêm phụ đề",
        )
        if not clicked_add:
            return "Related video Add button was unavailable or disabled."

        page.wait_for_timeout(800)
        picker_re = re.compile(r"select a specific video|choose a specific video|chọn một video cụ thể", flags=re.IGNORECASE)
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
            _click_first_visible([picker.get_by_role("button", name=re.compile(r"cancel|close|hủy|đóng", re.IGNORECASE)).last])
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


def _select_visibility(page: Any, visibility: str, schedule_at: str | None) -> None:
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
            _fill_schedule_datetime(page, schedule_at)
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


def _fill_schedule_datetime(page: Any, schedule_at: str) -> None:
    dt = datetime.fromisoformat(schedule_at.strip().replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone()
    date_en = f"{dt.strftime('%b')} {dt.day}, {dt.year}"
    date_iso = dt.strftime("%Y-%m-%d")
    time_12 = dt.strftime("%I:%M %p").lstrip("0")
    time_24 = dt.strftime("%H:%M")

    # Set date picker input if present
    date_trigger = page.locator("ytcp-datetime-picker ytcp-text-dropdown-trigger, ytcp-visibility-scheduler ytcp-text-dropdown-trigger").first
    if _is_visible_locator(date_trigger, timeout_ms=2_000):
        date_trigger.click(timeout=2_000)
        page.wait_for_timeout(300)
        date_input = page.locator("ytcp-date-picker input, ytcp-date-picker-dialog input").first
        if _is_visible_locator(date_input, timeout_ms=1_500):
            date_input.fill(date_en, timeout=2_000)
            page.keyboard.press("Enter")
            page.wait_for_timeout(400)

    # Set time input inside scheduler
    time_inputs = page.locator("ytcp-datetime-picker input, ytcp-visibility-scheduler input").all()
    for inp in time_inputs:
        if not _is_visible_locator(inp, timeout_ms=400):
            continue
        val = ""
        try:
            val = inp.input_value(timeout=500)
        except Exception:
            val = ""
        if ":" in val or "AM" in val.upper() or "PM" in val.upper():
            inp.click(timeout=1_500)
            inp.fill(time_12 if ("AM" in val.upper() or "PM" in val.upper()) else time_24, timeout=2_000)
            page.keyboard.press("Enter")
            page.wait_for_timeout(400)
            break
    else:
        raise RuntimeError(f"Could not set schedule time ({date_iso} {time_24}) in YouTube scheduler.")


def _wait_for_upload_complete(
    page: Any,
    timeout_s: float = DEFAULT_UPLOAD_TIMEOUT_S,
    stall_timeout_s: float = DEFAULT_STALL_TIMEOUT_S,
) -> None:
    """Wait until video transfer reaches 100% / ready to save/publish."""
    complete_re = re.compile(
        r"(?:^|[^\d])100%(?!\d)|upload(?: is)? complete|upload completed|checks complete|"
        r"processing (?:hd|sd|version|complete)|đã tải lên\s*100%|tải lên hoàn tất|kiểm tra hoàn tất",
        flags=re.IGNORECASE,
    )
    active_re = re.compile(
        r"uploading\s*\d*%?|still uploading|upload in progress|after the file is uploaded|"
        r"đang tải lên|vẫn đang tải",
        flags=re.IGNORECASE,
    )
    failed_re = re.compile(
        r"processing (?:has )?(?:abandoned|stopped|failed)|unable to process|đã ngừng xử lý",
        flags=re.IGNORECASE,
    )

    deadline = time.monotonic() + timeout_s
    last_change_at = time.monotonic()
    last_sig = ""
    while time.monotonic() < deadline:
        text = _collect_dialog_text(page)
        if failed_re.search(text):
            raise RuntimeError(f"YouTube upload/processing failed: {text[:240]}")
        if complete_re.search(text) and not active_re.search(text):
            return
        if not active_re.search(text) and extract_youtube_video_id(find_youtube_view_url(page)):
            # Also check if done-button is enabled when no active upload text appears
            done_enabled = page.evaluate(
                """() => {
                    const btn = document.querySelector("ytcp-uploads-dialog #done-button, ytcp-video-upload-dialog #done-button");
                    return Boolean(btn && !btn.hasAttribute("disabled") && btn.getAttribute("aria-disabled") !== "true");
                }"""
            )
            if done_enabled and "0%" not in text:
                return
        sig = text[:500]
        if sig != last_sig:
            last_sig = sig
            last_change_at = time.monotonic()
        if time.monotonic() - last_change_at > stall_timeout_s:
            raise RuntimeError(f"YouTube upload stalled for >{int(stall_timeout_s)}s: {text[:240]}")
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
        warning_dlg = page.locator("ytcp-dialog, tp-yt-paper-dialog, [role='dialog']").filter(
            has_text=re.compile(r"still checking your content|vẫn đang kiểm tra nội dung", re.IGNORECASE)
        ).last
        if _is_visible_locator(warning_dlg, timeout_ms=2_500):
            _click_first_visible([
                warning_dlg.get_by_role("button", name=re.compile(r"^(got it|ok|đã hiểu)$", re.IGNORECASE)).last
            ])
            page.wait_for_timeout(500)
            _click_first_visible([
                page.locator("ytcp-uploads-dialog #done-button, ytcp-video-upload-dialog #done-button").first,
            ], timeout_ms=5_000)

    final_re = re.compile(
        r"video published|video scheduled|has been scheduled|saved|đã lưu|đã xuất bản|đã lên lịch",
        flags=re.IGNORECASE,
    )
    deadline = time.monotonic() + 45.0
    view_url: str | None = None
    while time.monotonic() < deadline:
        view_url = find_youtube_view_url(page) or view_url
        body_text = ""
        try:
            body_text = page.locator("body").inner_text(timeout=1_000)
        except Exception:
            pass
        if view_url and final_re.search(body_text):
            break
        dialog_open = _is_visible_locator(
            page.locator("ytcp-uploads-dialog, ytcp-video-upload-dialog").first,
            timeout_ms=300,
        )
        if not dialog_open and view_url:
            break
        page.wait_for_timeout(500)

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
            surface_method = retry_ui_step(
                page,
                "open_upload_dialog",
                lambda: open_upload_dialog(page, debug_dir=debug_dir),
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
                    lambda: _upload_thumbnail(page, job.thumbnail_path),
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
                    re.compile(r"add subtitles|end screen|add cards|related video|thêm phụ đề|màn hình kết thúc", re.IGNORECASE),
                    "Video elements",
                ),
                attempts=3,
                debug_dir=debug_dir,
            )

            if job.is_short and job.related_video_query:
                warn = _handle_related_video(page, job.related_video_query)
                if warn:
                    warnings.append(warn)
            if job.subtitles_path and not job.is_short:
                warn = _handle_subtitles_upload(page, job.subtitles_path)
                if warn:
                    warnings.append(warn)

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
                lambda: _select_visibility(page, job.visibility, job.schedule_at),
                attempts=3,
                debug_dir=debug_dir,
            )

            _wait_for_upload_complete(page)
            view_url = retry_ui_step(
                page,
                "finalize_publish",
                lambda: _click_final_action_and_confirm(page, job.visibility),
                attempts=2,
                debug_dir=debug_dir,
            )
            video_url = view_url or find_youtube_view_url(page)
            video_id = extract_youtube_video_id(video_url)
            return {
                "status": "uploaded",
                "dry_run": False,
                "video_id": video_id,
                "video_url": video_url,
                "studio_url": _safe_page_url(page),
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


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="upload_youtube",
        description="Upload a Papercraft video or Short to YouTube Studio over CDP.",
    )
    parser.add_argument("--package", help="Path to youtube-package.md")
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

    return validate_upload_job(job)


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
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
