#!/usr/bin/env python3
"""Validate, inspect, and execute the Folded Systems YouTube publishing queue.

Subcommands:
  - validate: mathematically verify channel guard, cadence, timezone offsets,
              Dec 24-25 exclusion, Shorts 24h-96h funnel window, series & chain.
  - status:   render a concise summary table of series, episodes, and next up.
  - schedule-episode: validate schedule + exports/<ep_id>/youtube-package.md,
              sequentially invoke tools/upload_youtube.py (main -> short01 -> short02),
              and atomically update schedule.json.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any, Sequence
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import upload_youtube  # noqa: E402
from tools.browser_session import DEFAULT_CDP_PORT  # noqa: E402

DEFAULT_SCHEDULE_PATH = REPO_ROOT / "studio" / "schedule.json"
DEFAULT_EXPORTS_DIR = REPO_ROOT / "exports"
UPLOAD_YOUTUBE_PY = REPO_ROOT / "tools" / "upload_youtube.py"
DEFAULT_ASSETS_ORDER: tuple[str, ...] = ("main", "short01", "short02")

TZ_NY = ZoneInfo("America/New_York")
TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")
UTC_TZ = timezone.utc

_STOPWORDS = frozenset({
    "the", "a", "an", "and", "or", "of", "in", "on", "to", "for", "how", "why",
    "what", "when", "inside", "without", "with", "into", "over", "from", "at", "by",
})


class ScheduleValidationError(ValueError):
    """Raised when schedule.json fails mathematical or structural validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        summary = "\n".join(f"  - {e}" for e in errors)
        super().__init__(f"Schedule validation failed with {len(errors)} error(s):\n{summary}")


def load_schedule(schedule_path: Path) -> dict[str, Any]:
    """Load and parse schedule.json."""
    resolved = Path(schedule_path).expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Schedule file not found: {resolved}")
    data = json.loads(resolved.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Schedule root must be a JSON object: {resolved}")
    return data


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically write JSON via a temp file in the target directory + os.replace."""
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


def _parse_aware_iso(raw: Any, label: str, errors: list[str]) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        errors.append(f"{label}: missing ISO-8601 timestamp string.")
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        errors.append(f"{label}: invalid ISO-8601 timestamp {raw!r}: {exc}")
        return None
    if dt.tzinfo is None:
        errors.append(f"{label}: timestamp must include timezone offset: {raw!r}")
        return None
    return dt


def _validate_slot(slot: Any, label: str, errors: list[str]) -> tuple[datetime, datetime, datetime] | None:
    if not isinstance(slot, dict):
        errors.append(f"{label}: publish slot must be an object with vn_local, ny_local, utc.")
        return None
    utc_dt = _parse_aware_iso(slot.get("utc"), f"{label}.utc", errors)
    ny_dt = _parse_aware_iso(slot.get("ny_local"), f"{label}.ny_local", errors)
    vn_dt = _parse_aware_iso(slot.get("vn_local"), f"{label}.vn_local", errors)
    if utc_dt is None or ny_dt is None or vn_dt is None:
        return None

    if utc_dt.utcoffset() != timedelta(0):
        errors.append(f"{label}.utc: expected +00:00/Z offset, got {utc_dt.utcoffset()} ({slot.get('utc')!r}).")
    if vn_dt.utcoffset() != timedelta(hours=7):
        errors.append(f"{label}.vn_local: expected +07:00 offset, got {vn_dt.utcoffset()} ({slot.get('vn_local')!r}).")

    expected_ny = utc_dt.astimezone(TZ_NY)
    expected_vn = utc_dt.astimezone(TZ_VN)

    if ny_dt.utcoffset() != expected_ny.utcoffset():
        errors.append(
            f"{label}.ny_local: EST/EDT offset mismatch for {slot.get('utc')!r} — "
            f"expected {expected_ny.utcoffset()} ({expected_ny.tzname()}), got {ny_dt.utcoffset()} ({slot.get('ny_local')!r})."
        )
    if ny_dt != utc_dt:
        errors.append(
            f"{label}.ny_local: instant {slot.get('ny_local')!r} does not match utc {slot.get('utc')!r}."
        )
    if vn_dt != expected_vn:
        errors.append(
            f"{label}.vn_local: instant {slot.get('vn_local')!r} does not match utc {slot.get('utc')!r}."
        )
    return (utc_dt, ny_dt, vn_dt)


def _validate_channel(data: dict[str, Any], errors: list[str]) -> None:
    ch = data.get("channel")
    if not isinstance(ch, dict):
        errors.append("channel: missing or invalid 'channel' object.")
        return
    cid = str(ch.get("id") or "").strip()
    cname = str(ch.get("name") or "").strip()
    forbidden = ch.get("forbidden_ids")

    if cid != upload_youtube.DEFAULT_TARGET_CHANNEL_ID:
        errors.append(
            f"channel.id: expected {upload_youtube.DEFAULT_TARGET_CHANNEL_ID!r}, got {cid!r}."
        )
    if not cname or cname.casefold() != upload_youtube.DEFAULT_TARGET_CHANNEL_NAME.casefold():
        errors.append(
            f"channel.name: expected {upload_youtube.DEFAULT_TARGET_CHANNEL_NAME!r}, got {cname!r}."
        )
    if not isinstance(forbidden, list):
        errors.append("channel.forbidden_ids: must be a list.")
        return
    clean_forbidden = {str(x).strip() for x in forbidden if str(x).strip()}
    for req_bad in upload_youtube.DEFAULT_FORBIDDEN_CHANNEL_IDS:
        if req_bad not in clean_forbidden:
            errors.append(f"channel.forbidden_ids: must contain {req_bad!r}.")
    if cid and cid in clean_forbidden:
        errors.append(f"channel.id {cid!r} must NOT appear in channel.forbidden_ids.")


def validate_schedule(data: dict[str, Any]) -> dict[str, Any]:
    """Validate schedule.json mathematically and structurally; raises ScheduleValidationError on failure."""
    errors: list[str] = []
    _validate_channel(data, errors)

    series_raw = data.get("series")
    if not isinstance(series_raw, list) or not series_raw:
        errors.append("series: must be a non-empty list.")
        series_raw = []

    series_map: dict[str, dict[str, Any]] = {}
    for idx, sr in enumerate(series_raw):
        if not isinstance(sr, dict):
            errors.append(f"series[{idx}]: must be an object.")
            continue
        sid = str(sr.get("id") or "").strip()
        if not sid:
            errors.append(f"series[{idx}]: missing non-empty 'id'.")
            continue
        if sid in series_map:
            errors.append(f"series[{idx}]: duplicate series id {sid!r}.")
            continue
        if not str(sr.get("playlist_name") or "").strip():
            errors.append(f"series[{sid}]: missing non-empty 'playlist_name'.")
        pl_id = sr.get("playlist_id")
        if pl_id is not None and (not isinstance(pl_id, str) or not pl_id.strip() or any(ch.isspace() for ch in pl_id)):
            errors.append(f"series[{sid}]: playlist_id must be null or a non-whitespace string, got {pl_id!r}.")
        series_map[sid] = sr

    shorts_pl_val = data.get("shorts_playlist_name")
    if shorts_pl_val is None and isinstance(data.get("channel"), dict):
        shorts_pl_val = data["channel"].get("shorts_playlist_name")
    if shorts_pl_val is not None:
        if not isinstance(shorts_pl_val, str) or not shorts_pl_val.strip():
            errors.append(f"shorts_playlist_name: must be a non-empty string when present, got {shorts_pl_val!r}.")
        else:
            for sid, sr in series_map.items():
                if str(sr.get("playlist_name") or "").strip().casefold() == shorts_pl_val.strip().casefold():
                    errors.append(
                        f"shorts_playlist_name {shorts_pl_val!r} must be distinct from series[{sid}].playlist_name."
                    )

    episodes_raw = data.get("episodes")
    if not isinstance(episodes_raw, list) or not episodes_raw:
        errors.append("episodes: must be a non-empty list.")
        raise ScheduleValidationError(errors)

    episode_map: dict[str, dict[str, Any]] = {}
    week_counts: Counter[int] = Counter()
    main_times: dict[str, datetime] = {}

    for idx, ep in enumerate(episodes_raw):
        if not isinstance(ep, dict):
            errors.append(f"episodes[{idx}]: must be an object.")
            continue
        ep_id = str(ep.get("id") or "").strip()
        if not ep_id:
            errors.append(f"episodes[{idx}]: missing non-empty 'id'.")
            continue
        if ep_id in episode_map:
            errors.append(f"episodes[{idx}]: duplicate episode id {ep_id!r}.")
            continue
        episode_map[ep_id] = ep

        sid = str(ep.get("series_id") or "").strip()
        if sid not in series_map:
            errors.append(f"episode[{ep_id}]: invalid series_id {sid!r} (valid: {sorted(series_map)}).")
        else:
            sr_playlist = str(series_map[sid].get("playlist_name") or "").strip()
            ep_playlist = str(ep.get("playlist_name") or "").strip()
            if ep_playlist and sr_playlist and ep_playlist != sr_playlist:
                errors.append(
                    f"episode[{ep_id}]: playlist_name {ep_playlist!r} != series[{sid}].playlist_name {sr_playlist!r}."
                )

        if not str(ep.get("title") or "").strip():
            errors.append(f"episode[{ep_id}]: missing non-empty 'title'.")

        week_val = ep.get("week")
        if not isinstance(week_val, int) or isinstance(week_val, bool) or week_val < 1:
            errors.append(f"episode[{ep_id}]: 'week' must be an integer >= 1, got {week_val!r}.")
        else:
            week_counts[week_val] += 1

        main_parsed = _validate_slot(ep.get("publish_main"), f"episode[{ep_id}].publish_main", errors)
        s1_parsed = _validate_slot(ep.get("publish_short01"), f"episode[{ep_id}].publish_short01", errors)
        s2_parsed = _validate_slot(ep.get("publish_short02"), f"episode[{ep_id}].publish_short02", errors)

        if main_parsed is not None:
            main_utc, main_ny, main_vn = main_parsed
            main_times[ep_id] = main_utc
            if (main_ny.month == 12 and main_ny.day in (24, 25)) or (
                main_vn.month == 12 and main_vn.day in (24, 25)
            ):
                errors.append(
                    f"episode[{ep_id}]: main upload falls on Dec 24-25 holiday dead-zone "
                    f"(ny={main_ny.isoformat()}, vn={main_vn.isoformat()})."
                )

            for short_name, s_parsed in (("publish_short01", s1_parsed), ("publish_short02", s2_parsed)):
                if s_parsed is not None:
                    s_utc = s_parsed[0]
                    diff_h = (s_utc - main_utc).total_seconds() / 3600.0
                    if not (24.0 <= diff_h <= 96.0):
                        errors.append(
                            f"episode[{ep_id}].{short_name}: scheduled {diff_h:.2f}h after main "
                            f"(must be within 24.0h..96.0h)."
                        )
            if s1_parsed is not None and s2_parsed is not None and s2_parsed[0] <= s1_parsed[0]:
                errors.append(
                    f"episode[{ep_id}]: publish_short02 ({s2_parsed[0].isoformat()}) must be strictly after "
                    f"publish_short01 ({s1_parsed[0].isoformat()})."
                )

    # Validate series.episode_ids references & completeness
    for sid, sr in series_map.items():
        ep_ids_list = sr.get("episode_ids")
        if ep_ids_list is None:
            continue
        if not isinstance(ep_ids_list, list):
            errors.append(f"series[{sid}].episode_ids: must be a list.")
            continue
        seen_in_sr: set[str] = set()
        for eid in ep_ids_list:
            if eid not in episode_map:
                errors.append(f"series[{sid}].episode_ids: references unknown episode {eid!r}.")
            elif str(episode_map[eid].get("series_id") or "").strip() != sid:
                errors.append(
                    f"series[{sid}].episode_ids: episode {eid!r} has series_id="
                    f"{episode_map[eid].get('series_id')!r}."
                )
            if eid in seen_in_sr:
                errors.append(f"series[{sid}].episode_ids: duplicate episode {eid!r}.")
            seen_in_sr.add(eid)
        expected_eps = {eid for eid, ep in episode_map.items() if str(ep.get("series_id") or "").strip() == sid}
        missing_eps = expected_eps - seen_in_sr
        if missing_eps:
            errors.append(f"series[{sid}].episode_ids: missing episodes {sorted(missing_eps)}.")

    # Validate cadence: W1-W3 == 4 main videos, W4+ == 2 main videos/week
    cadence = data.get("cadence_rules") if isinstance(data.get("cadence_rules"), dict) else {}
    tz_primary = cadence.get("timezone_primary")
    if tz_primary is not None and tz_primary != "America/New_York":
        errors.append(f"cadence_rules.timezone_primary: expected 'America/New_York', got {tz_primary!r}.")
    tz_local = cadence.get("timezone_local")
    if tz_local is not None and tz_local != "Asia/Ho_Chi_Minh":
        errors.append(f"cadence_rules.timezone_local: expected 'Asia/Ho_Chi_Minh', got {tz_local!r}.")
    if cadence.get("dst_switch_utc") is not None:
        _parse_aware_iso(cadence.get("dst_switch_utc"), "cadence_rules.dst_switch_utc", errors)

    warmup_weeks = int(cadence.get("warmup_weeks", 3))
    warmup_target = int(cadence.get("warmup_video_count", 4))
    scale_per_week = int(cadence.get("scale_videos_per_week", 2))

    warmup_count = sum(cnt for w, cnt in week_counts.items() if 1 <= w <= warmup_weeks)
    if warmup_count != warmup_target:
        errors.append(
            f"cadence: W1-W{warmup_weeks} must have {warmup_target} main videos, got {warmup_count}."
        )

    scale_weeks = [w for w in week_counts if w > warmup_weeks]
    if scale_weeks:
        max_w = max(scale_weeks)
        for w in range(warmup_weeks + 1, max_w + 1):
            cnt = week_counts.get(w, 0)
            if cnt != scale_per_week:
                errors.append(
                    f"cadence: W{w} must have {scale_per_week} main videos, got {cnt}."
                )

    # Validate next_episode_id chain (single linear chain covering all episodes)
    if episode_map:
        incoming: dict[str, list[str]] = {eid: [] for eid in episode_map}
        tail_ids: list[str] = []
        for eid, ep in episode_map.items():
            nxt = ep.get("next_episode_id")
            if nxt is None or nxt == "":
                tail_ids.append(eid)
            elif not isinstance(nxt, str) or nxt not in episode_map:
                errors.append(f"episode[{eid}].next_episode_id: unknown episode id {nxt!r}.")
            elif nxt == eid:
                errors.append(f"episode[{eid}].next_episode_id: cannot reference itself.")
            else:
                incoming[nxt].append(eid)
                if eid in main_times and nxt in main_times and main_times[nxt] <= main_times[eid]:
                    errors.append(
                        f"episode[{eid}].next_episode_id={nxt!r}: next episode publishes at "
                        f"{main_times[nxt].isoformat()} which is not after {main_times[eid].isoformat()}."
                    )

        for target_id, sources in incoming.items():
            if len(sources) > 1:
                errors.append(
                    f"next_episode_id chain: multiple episodes point to {target_id!r}: {sources}."
                )
        if len(tail_ids) != 1:
            errors.append(
                f"next_episode_id chain: expected exactly 1 terminal episode (next_episode_id=null), "
                f"found {len(tail_ids)}: {tail_ids}."
            )

        heads = [eid for eid, srcs in incoming.items() if not srcs]
        if len(heads) != 1:
            errors.append(
                f"next_episode_id chain: expected exactly 1 start episode, found {len(heads)}: {heads}."
            )
        else:
            visited: list[str] = []
            seen: set[str] = set()
            cur: str | None = heads[0]
            while cur is not None:
                if cur in seen:
                    errors.append(f"next_episode_id chain: cycle detected at {cur!r}.")
                    break
                seen.add(cur)
                visited.append(cur)
                nxt = episode_map[cur].get("next_episode_id")
                cur = nxt if isinstance(nxt, str) and nxt in episode_map else None
            if len(visited) != len(episode_map) and len(seen) == len(visited):
                unreached = sorted(set(episode_map) - seen)
                errors.append(
                    f"next_episode_id chain: unreachable/disconnected episodes {unreached}."
                )

    if errors:
        raise ScheduleValidationError(errors)

    return {
        "valid": True,
        "channel_id": data["channel"]["id"],
        "channel_name": data["channel"]["name"],
        "series_count": len(series_map),
        "episode_count": len(episode_map),
        "warmup_videos": warmup_count,
        "weeks": sorted(week_counts.keys()),
    }


def _find_episode(data: dict[str, Any], ep_id: str) -> dict[str, Any]:
    for ep in data.get("episodes", []):
        if isinstance(ep, dict) and str(ep.get("id") or "").strip() == ep_id:
            return ep
    available = [str(ep.get("id")) for ep in data.get("episodes", []) if isinstance(ep, dict)]
    raise KeyError(f"Episode {ep_id!r} not found in schedule.json (available: {available[:10]}...)")


def _resolve_playlist_name(data: dict[str, Any], ep: dict[str, Any]) -> str | None:
    ep_pl = str(ep.get("playlist_name") or "").strip()
    if ep_pl:
        return ep_pl
    sid = str(ep.get("series_id") or "").strip()
    for sr in data.get("series", []):
        if isinstance(sr, dict) and str(sr.get("id") or "").strip() == sid:
            sr_pl = str(sr.get("playlist_name") or "").strip()
            if sr_pl:
                return sr_pl
    return None


def _resolve_asset_playlist(
    data: dict[str, Any],
    ep: dict[str, Any],
    asset: str,
) -> tuple[str | None, str | None]:
    """Return ``(playlist_name, playlist_id)`` routing main episodes to Series and Shorts to Shorts playlist."""
    if asset != "main":
        channel = data.get("channel") if isinstance(data.get("channel"), dict) else {}
        shorts_name = (
            str(data.get("shorts_playlist_name") or channel.get("shorts_playlist_name") or "").strip()
            or upload_youtube.DEFAULT_SHORTS_PLAYLIST_NAME
        )
        shorts_id = (
            str(data.get("shorts_playlist_id") or channel.get("shorts_playlist_id") or "").strip()
            or None
        )
        return shorts_name, shorts_id

    pl_name = _resolve_playlist_name(data, ep)
    pl_id = str(ep.get("playlist_id") or "").strip() or None
    if not pl_id:
        sid = str(ep.get("series_id") or "").strip()
        for sr in data.get("series", []):
            if isinstance(sr, dict) and str(sr.get("id") or "").strip() == sid:
                sr_pid = str(sr.get("playlist_id") or "").strip()
                if sr_pid:
                    pl_id = sr_pid
                    break
    return pl_name, pl_id


def _significant_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {t for t in tokens if len(t) > 2 and t not in _STOPWORDS}


def validate_package_matches_episode(
    ep: dict[str, Any],
    package_path: Path,
    *,
    assets: Sequence[str] = DEFAULT_ASSETS_ORDER,
) -> dict[str, upload_youtube.UploadJob]:
    """Parse requested assets from youtube-package.md and verify it matches ``ep``."""
    pkg_path = Path(package_path).expanduser().resolve()
    if not pkg_path.is_file():
        raise FileNotFoundError(f"YouTube package file not found: {pkg_path}")

    pkg_text = pkg_path.read_text(encoding="utf-8")
    ep_id = str(ep.get("id") or "").strip()
    ep_title = re.sub(r"\s+", " ", str(ep.get("title") or "").strip())

    # Always parse main so we have main_title for validation and Shorts --related-video
    main_job = upload_youtube.parse_youtube_package(str(pkg_path), asset="main", title_index=1, validate=True)
    jobs: dict[str, upload_youtube.UploadJob] = {"main": main_job}
    for asset in assets:
        if asset != "main":
            jobs[asset] = upload_youtube.parse_youtube_package(str(pkg_path), asset=asset, title_index=1, validate=True)

    # Check for conflicting episode slug (e.g. ep01-carcassonne or s1e02-panama-canal inside s1e01 package)
    preamble = upload_youtube._extract_preamble(pkg_text)
    cleaned_source = re.sub(
        r"-(?:\d+p|4k|uhd|master|hd)\b",
        "",
        preamble + " " + main_job.video_path.stem,
        flags=re.IGNORECASE,
    )
    slug_candidates = set(
        re.findall(r"\b(?:s\d+e\d+|ep\d+)-[a-z0-9-]+\b", cleaned_source, flags=re.IGNORECASE)
    )
    conflicting_slugs = {s for s in slug_candidates if s.lower() != ep_id.lower()}
    if conflicting_slugs:
        raise ValueError(
            f"Package {pkg_path} appears to belong to {sorted(conflicting_slugs)!r}, not episode {ep_id!r}."
        )

    sec1 = upload_youtube._extract_section(pkg_text, 1)
    pkg_titles = upload_youtube._parse_main_titles(sec1)
    norm_ep_title = ep_title.casefold()
    exact_title_match = any(
        re.sub(r"\s+", " ", t.strip()).casefold() == norm_ep_title
        for t in pkg_titles
    )
    has_ep_id_ref = ep_id.lower() in pkg_text.lower() or ep_id.lower() in main_job.video_path.name.lower()

    ep_tokens = _significant_tokens(ep_title)
    pkg_title_tokens = _significant_tokens(main_job.title)
    overlap = ep_tokens & pkg_title_tokens
    min_overlap = 1 if len(ep_tokens) <= 2 else 2

    if not exact_title_match:
        if len(overlap) < min_overlap or (not has_ep_id_ref and len(overlap) < max(2, len(ep_tokens) // 2)):
            raise ValueError(
                f"Package {pkg_path} title {main_job.title!r} does not match schedule episode "
                f"{ep_id!r} ({ep_title!r})."
            )

    if not main_job.not_for_kids:
        raise ValueError(f"Package {pkg_path} is marked 'Made for Kids', which violates Folded Systems policy.")

    return jobs


def format_status_report(data: dict[str, Any], exports_dir: Path = DEFAULT_EXPORTS_DIR) -> str:
    """Build a human-readable summary table of series, episodes, and next episode."""
    ch = data.get("channel", {})
    lines = [
        f"Channel: {ch.get('name', '?')} ({ch.get('id', '?')})",
        "",
        "Series Summary:",
        f"  {'Series ID':<24} {'Playlist':<32} {'Weeks':<10} {'Eps':>3} {'Sched':>5}",
    ]
    episodes = [ep for ep in data.get("episodes", []) if isinstance(ep, dict)]
    ep_by_id = {str(ep.get("id")): ep for ep in episodes}

    for sr in data.get("series", []):
        if not isinstance(sr, dict):
            continue
        sid = str(sr.get("id") or "")
        sr_eps = [ep for ep in episodes if ep.get("series_id") == sid]
        sched_cnt = sum(1 for ep in sr_eps if ep.get("status") == "scheduled")
        weeks = sr.get("weeks") or []
        wk_str = f"W{min(weeks)}-W{max(weeks)}" if weeks else "-"
        lines.append(
            f"  {sid:<24} {str(sr.get('playlist_name') or '')[:31]:<32} {wk_str:<10} {len(sr_eps):>3} {sched_cnt:>5}"
        )

    lines.extend([
        "",
        "Episodes:",
        f"  {'#':>2} {'Episode ID':<28} {'Wk':>3} {'Status':<10} {'Pkg':<5} {'Main VN Local':<26} {'Uploads'}",
    ])
    next_ep: dict[str, Any] | None = None
    for idx, ep in enumerate(episodes, 1):
        eid = str(ep.get("id") or "")
        wk = f"W{ep.get('week', '?')}"
        status = str(ep.get("status") or "planned")
        pkg_ready = (Path(exports_dir) / eid / "youtube-package.md").is_file()
        pkg_str = "yes" if pkg_ready else "no"
        main_vn = str((ep.get("publish_main") or {}).get("vn_local") or "-")
        uploads = ep.get("uploads") or {}
        up_flags = "/".join(
            f"{k[0].upper()}:{'ok' if isinstance(uploads.get(k), dict) and uploads[k].get('video_id') else '-'}"
            for k in DEFAULT_ASSETS_ORDER
        )
        ep_num = ep.get("episode_index", idx)
        lines.append(f"  {ep_num:>2} {eid:<28} {wk:>3} {status:<10} {pkg_str:<5} {main_vn:<26} {up_flags}")
        if next_ep is None and status not in ("scheduled", "published"):
            next_ep = ep

    lines.append("")
    if next_ep is not None:
        nid = str(next_ep.get("id") or "")
        pkg_exists = (Path(exports_dir) / nid / "youtube-package.md").is_file()
        lines.append(
            f"Next episode: {nid} (status={next_ep.get('status', 'planned')}, "
            f"main={next_ep.get('publish_main', {}).get('vn_local', '?')}, "
            f"package={'ready' if pkg_exists else 'missing exports/' + nid + '/youtube-package.md'})"
        )
    else:
        lines.append("Next episode: all episodes scheduled/published.")
    return "\n".join(lines)


def _extract_last_json_object(stdout_text: str) -> dict[str, Any]:
    raw = (stdout_text or "").strip()
    if not raw:
        raise ValueError("Empty JSON stdout from upload_youtube.py")
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = raw.rfind("{")
    if start != -1:
        parsed = json.loads(raw[start:])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError(f"Could not parse JSON object from upload_youtube.py stdout: {raw[:400]!r}")


def schedule_episode(
    *,
    ep_id: str,
    schedule_path: Path = DEFAULT_SCHEDULE_PATH,
    exports_dir: Path = DEFAULT_EXPORTS_DIR,
    assets: Sequence[str] = DEFAULT_ASSETS_ORDER,
    dry_run: bool = False,
    profile: str = upload_youtube.DEFAULT_PROFILE,
    port: int = DEFAULT_CDP_PORT,
    force: bool = False,
) -> dict[str, Any]:
    """Validate episode + package, run upload_youtube.py sequentially, and atomically update schedule.json."""
    sched_path = Path(schedule_path).expanduser().resolve()
    data = load_schedule(sched_path)
    validate_schedule(data)

    ep = _find_episode(data, ep_id)
    channel = data["channel"]
    target_channel_id = str(channel["id"]).strip()
    target_channel_name = str(channel["name"]).strip()
    forbidden_ids = [str(x).strip() for x in channel.get("forbidden_ids", []) if str(x).strip()]
    if target_channel_id != upload_youtube.DEFAULT_TARGET_CHANNEL_ID or target_channel_id in forbidden_ids:
        raise upload_youtube.ChannelGuardError(
            f"Channel Guard BLOCKED in schedule.json: channel_id={target_channel_id!r}"
        )

    ordered_assets = list(dict.fromkeys(assets or DEFAULT_ASSETS_ORDER))
    pkg_path = Path(exports_dir).expanduser().resolve() / ep_id / "youtube-package.md"
    jobs = validate_package_matches_episode(ep, pkg_path, assets=ordered_assets)
    main_title = jobs["main"].title
    playlist_name, _ = _resolve_asset_playlist(data, ep, "main")
    shorts_playlist_name, _ = _resolve_asset_playlist(data, ep, "short01")

    uploads = ep.setdefault("uploads", {"main": None, "short01": None, "short02": None})
    if not isinstance(uploads, dict):
        uploads = {"main": None, "short01": None, "short02": None}
        ep["uploads"] = uploads

    asset_results: dict[str, Any] = {}
    for asset in ordered_assets:
        existing = uploads.get(asset)
        if not dry_run and not force and isinstance(existing, dict) and existing.get("video_id"):
            asset_results[asset] = {"status": "skipped_existing", **existing}
            continue

        slot = ep.get(f"publish_{asset}")
        if not isinstance(slot, dict) or not slot.get("vn_local"):
            raise ValueError(f"Episode {ep_id!r} missing publish_{asset}.vn_local in {sched_path}")
        schedule_at = str(slot["vn_local"])

        cmd = [
            sys.executable,
            str(UPLOAD_YOUTUBE_PY),
            "--package", str(pkg_path),
            "--asset", asset,
            "--visibility", "scheduled",
            "--schedule-at", schedule_at,
            "--target-channel-id", target_channel_id,
            "--target-channel-name", target_channel_name,
            "--forbidden-channel-ids", ",".join(forbidden_ids),
            "--profile", profile,
            "--port", str(port),
            "--json",
        ]
        asset_playlist_name, asset_playlist_id = _resolve_asset_playlist(data, ep, asset)
        if asset_playlist_name:
            cmd.extend(["--playlist", asset_playlist_name])
        if asset_playlist_id:
            cmd.extend(["--playlist-id", asset_playlist_id])
        if asset != "main":
            cmd.extend(["--related-video", main_title])
        if dry_run:
            cmd.append("--dry-run")

        proc = subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"upload_youtube.py failed for {ep_id}/{asset} (exit {proc.returncode}):\n"
                f"STDERR: {proc.stderr.strip()}\nSTDOUT: {proc.stdout.strip()}"
            )

        res_payload = _extract_last_json_object(proc.stdout)
        asset_results[asset] = res_payload

        if not dry_run:
            video_url = res_payload.get("video_url")
            video_id = res_payload.get("video_id") or upload_youtube.extract_youtube_video_id(video_url)
            if not video_id and not video_url:
                raise RuntimeError(
                    f"upload_youtube.py did not return video_id or video_url for {ep_id}/{asset}: {res_payload}"
                )
            if not video_url and video_id:
                video_url = (
                    f"https://www.youtube.com/shorts/{video_id}"
                    if asset != "main"
                    else f"https://youtu.be/{video_id}"
                )
            uploads[asset] = {
                "video_id": video_id,
                "video_url": video_url,
                "scheduled_at": schedule_at,
                "uploaded_at": datetime.now(UTC_TZ).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            if all(
                isinstance(uploads.get(k), dict) and (uploads[k].get("video_id") or uploads[k].get("video_url"))
                for k in DEFAULT_ASSETS_ORDER
            ):
                ep["status"] = "scheduled"
            atomic_write_json(sched_path, data)

    return {
        "episode_id": ep_id,
        "dry_run": dry_run,
        "status": ep.get("status"),
        "playlist": playlist_name,
        "shorts_playlist": shorts_playlist_name,
        "target_channel_id": target_channel_id,
        "assets": asset_results,
        "uploads": uploads,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_schedule_queue",
        description="Folded Systems schedule validator, status viewer, and sequential upload runner.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_val = subparsers.add_parser("validate", help="Mathematically validate schedule.json")
    p_val.add_argument("--schedule", default=str(DEFAULT_SCHEDULE_PATH), help="Path to schedule.json")
    p_val.add_argument("--json", action="store_true", help="Emit JSON output")

    p_stat = subparsers.add_parser("status", help="Print series/episode queue status table")
    p_stat.add_argument("--schedule", default=str(DEFAULT_SCHEDULE_PATH), help="Path to schedule.json")
    p_stat.add_argument("--exports-dir", default=str(DEFAULT_EXPORTS_DIR), help="Path to exports directory")

    p_run = subparsers.add_parser("schedule-episode", help="Upload and schedule main + Shorts for an episode")
    p_run.add_argument("--ep", required=True, help="Episode ID in schedule.json (e.g. s1e01-roman-aqueduct)")
    p_run.add_argument("--schedule", default=str(DEFAULT_SCHEDULE_PATH), help="Path to schedule.json")
    p_run.add_argument("--exports-dir", default=str(DEFAULT_EXPORTS_DIR), help="Path to exports directory")
    p_run.add_argument("--dry-run", action="store_true", help="Verify package, CDP, and channel guard without uploading")
    p_run.add_argument(
        "--assets",
        nargs="+",
        choices=list(DEFAULT_ASSETS_ORDER),
        default=list(DEFAULT_ASSETS_ORDER),
        help="Assets to process sequentially (default: main short01 short02)",
    )
    p_run.add_argument("--profile", default=upload_youtube.DEFAULT_PROFILE, help="Chrome profile name/path")
    p_run.add_argument("--port", type=int, default=DEFAULT_CDP_PORT, help=f"CDP port (default: {DEFAULT_CDP_PORT})")
    p_run.add_argument("--force", action="store_true", help="Re-upload even if uploads.{asset} already exists")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            data = load_schedule(Path(args.schedule))
            summary = validate_schedule(data)
            if args.json:
                print(json.dumps(summary, ensure_ascii=False, indent=2))
            else:
                print(
                    f"Schedule VALID: {summary['channel_name']} ({summary['channel_id']}) | "
                    f"{summary['series_count']} series, {summary['episode_count']} episodes "
                    f"(W1-W3={summary['warmup_videos']}, weeks={summary['weeks'][0]}..{summary['weeks'][-1]})"
                )
            return 0

        if args.command == "status":
            data = load_schedule(Path(args.schedule))
            print(format_status_report(data, exports_dir=Path(args.exports_dir)))
            return 0

        if args.command == "schedule-episode":
            result = schedule_episode(
                ep_id=args.ep,
                schedule_path=Path(args.schedule),
                exports_dir=Path(args.exports_dir),
                assets=args.assets,
                dry_run=bool(args.dry_run),
                profile=args.profile,
                port=args.port,
                force=bool(args.force),
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
