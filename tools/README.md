# Papercraft Browser & Upload Tools

Post-render automation tools for managing the local `life` Google Chrome CDP session and publishing rendered episodes/shorts to YouTube Studio.

## Important Security & Profile Constraint

The local `.profiles/life` browser profile uses **Windows App-Bound Encryption** (`app_bound_encrypted_key`), which is cryptographically bound to system **Google Chrome** (`C:\Program Files\Google\Chrome\Application\chrome.exe`).

- **Never** launch `.profiles/life` with Playwright's bundled Chromium (`ms-playwright`); cookies cannot be decrypted and session state breaks.
- `tools/browser_session.py` strictly resolves system Chrome (`PAPERCRAFT_CHROME_EXE` override or standard Windows Chrome paths) and fails fast with `RuntimeError` if missing.
- When attaching via `connect_over_cdp`, tools only close the temporary tabs they open (`page.close()`). They never call `context.close()` or kill Chrome during `check-auth` or uploads.

## Environment Overrides

| Variable | Default | Description |
| --- | --- | --- |
| `PAPERCRAFT_BROWSER_PROFILE_DIR` | `<repo>\.profiles\life` | Chrome `--user-data-dir` path |
| `PAPERCRAFT_CDP_PORT` | `9225` | Localhost CDP port (`127.0.0.1`; defaults to `9225` to avoid personal Chrome on `9222`) |
| `PAPERCRAFT_CHROME_EXE` | Auto-detected system Chrome | Explicit `chrome.exe` path override |

> **Port conflict tip:** `DEFAULT_CDP_PORT` defaults to `9225` so it does not collide with personal Chrome running on `9222`. If port `9225` is occupied (`port_occupied_by_other`), pass `--port <free_port>` or set `PAPERCRAFT_CDP_PORT`. `browser_session.py` never hijacks another profile's CDP port.

## 1. Attached Chrome CDP Session (`tools/browser_session.py`)

Supports both `python tools/browser_session.py` and `python -m tools.browser_session`.

```powershell
# Start detached Chrome with CDP on 127.0.0.1:9225 (idempotent if already running for this profile)
python tools/browser_session.py start

# Start minimized
python tools/browser_session.py start --minimized

# Inspect CDP readiness, PID, browser version, and open tab count
python tools/browser_session.py status

# Concurrently check login status across youtube, google, chatgpt, facebook (auto-starts minimized if needed)
python tools/browser_session.py check-auth

# Check specific targets and save debug screenshots
python tools/browser_session.py check-auth --targets youtube google --screenshot-dir .upload-debug/auth

# Stop ONLY the Chrome process bound to this profile and remove <profile_dir>.cdp.json
python tools/browser_session.py stop
```

## 2. YouTube Studio Upload (`tools/upload_youtube.py`)

Run after rendering episode MP4s and generating `youtube-package.md`:

```powershell
# Always verify auth first
python tools/browser_session.py check-auth --targets youtube google

# Dry-run: validates package, files, CDP attach, and YouTube Studio upload readiness without uploading
python tools/upload_youtube.py --package exports/ep01-carcassonne/youtube-package.md --asset main --dry-run

# Upload main video as private (default)
python tools/upload_youtube.py --package exports/ep01-carcassonne/youtube-package.md --asset main --visibility private

# Upload Shorts from the same package
python tools/upload_youtube.py --package exports/ep01-carcassonne/youtube-package.md --asset short01 --visibility private
```

## 3. Facebook Meta Business Suite Upload (`tools/upload_facebook.py`)

Uses the same `.profiles/life` Chrome CDP session and CDP `DOM.setFileInputFiles` so full 1080p MP4 masters (1.0-1.6 GB) and Reels attach without the 50 MiB sandbox limit. Managed Chrome launches always include `--mute-audio` by default so auto-playing preview videos stay silent during background uploads:

```powershell
# 1. Sign into Facebook once in .profiles/life and verify Folded Systems Business Suite access
python tools/upload_facebook.py login

# 2. Inspect live Meta Business Suite composer DOM & capture verification screenshots
python tools/upload_facebook.py inspect-ui

# 3. Schedule one episode concurrently (1 main Feed Video + 2 Reels) or run the full queue
python tools/upload_facebook.py schedule-episode --ep s1e01-roman-aqueduct
python tools/upload_facebook.py schedule-queue

# 4. Verify scheduled posts list against studio/facebook_schedule.json
python tools/upload_facebook.py verify-scheduled
```

> **Shell persistence note:** In a normal interactive terminal, `start` leaves detached Chrome running across commands. In environments that wrap each command in an OS job object that terminates child processes on exit, run `start`, `check-auth`, and `upload_youtube.py` in the same shell session (or let `ensure_attached_cdp` auto-start Chrome inside that session).
