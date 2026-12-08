# Folded Systems Studio — Quy trình Sản xuất & Xuất bản Video Papercraft 3D

> **Định vị kênh 100% Thuần Ngách (`Niche #4`):** Toàn bộ `studio/` hiện khóa chặt phục vụ kênh YouTube **`Folded Systems`** (`channel_id: UCzLFJDQ5Dj5JI7cGbm5NWwQ`) — chuyên đề **Urban Planning & "How the World Works" (Miniature Systems)**.  
> **Rào chắn An toàn (`Channel Guard` & `Niche Purity`):**
> - **TUYỆT ĐỐI CẤM** chạm kênh cá nhân `UCwkuMguQsV0_FhpDhSBhiIw`.
> - **`exports/ep01-carcassonne/`** (tập pilot Lịch sử Trung Cổ) **CHỈ LƯU NỘI BỘ LOCAL** — tuyệt đối không upload lên `Folded Systems`.
> - **Triết lý kho lưu trữ (`Zero-Bloat Repo`):** Git chỉ giữ engine (`skills/papercraft/`), asset packs (`studio/packs/`), scripts (`studio/scripts/`), templates (`studio/templates/`), kế hoạch/lịch (`FOLDED_SYSTEMS_MASTER_PLAN.md`, `schedule.json`, `ROADMAP_2_PILLARS.md`). Toàn bộ file render tạm (`studio/episodes/<ep-id>/`) và thành phẩm (`exports/<ep-id>/`) bị `.gitignore` loại trừ.

---

## 1. Tài liệu Chiến lược & Cấu trúc Hệ thống

- **Kế hoạch Tăng trưởng & Playbook Tier-1:** [`FOLDED_SYSTEMS_MASTER_PLAN.md`](./FOLDED_SYSTEMS_MASTER_PLAN.md) *(Niche Purity, khung giờ EST/EDT ↔ `+07:00`, Retention/CTR `0–30s` hook, `8m30s–10m30s` mid-roll, Shorts funnel, Friday Community polls)*.
- **Lộ trình 24 Tập (4 Series × 6 Tập):** [`ROADMAP_2_PILLARS.md`](./ROADMAP_2_PILLARS.md).
- **Lịch Xuất bản Máy đọc được (`Single Source of Truth`):** [`schedule.json`](./schedule.json).
- **Hồ sơ Thương hiệu Kênh:** [`branding/folded-systems/channel-profile.json`](../branding/folded-systems/channel-profile.json).

### Quy ước Thủ công & Chống Rập Khuôn (*Anti-Cookie-Cutter Rule*)
- **Tái sử dụng thông minh (65–80%):** Import cấu kiện chuẩn từ [`studio/packs/systems-pack.js`](./packs/systems-pack.js) (`buildAqueductArch`, `buildCanalLockGate`, `buildPolderWindmill`, `buildWaterwheelMill`, `buildBridgeCrossing`, `buildUrbanBlock`, `buildGantryCrane`, `buildMiniVehicle3D`, `buildFlowArrows3D`, `buildEngineer3D`). *(Lưu ý: `studio/packs/medieval-pack.js` chỉ lưu giữ như pack di sản tham khảo cho tập local `ep01-carcassonne`.)*
- **Độc bản 100% ở mỗi tập:** Mỗi tập tự viết mới hoàn toàn `scene.js`:
  1. Bảng màu riêng (`PALETTE`) & mặt nền in thủy mặc riêng (`H.printGround`) đúng địa hình hệ thống đó.
  2. Tối thiểu **3 Hero Mechanics độc bản** mô phỏng cơ chế vận hành cốt lõi.
  3. Quỹ đạo camera (`polarCameraPos` / `glideSchedule`) & 5 mood ánh sáng (`H.mixMood`: `day`, `golden`, `rainDusk`, `night`, `sunrise`) bám sát `narration/timing.json`.
  4. Tuân thủ `skills/papercraft/SKILL.md`: giấy `dead matte`, bóng đổ có màu theo thế giới, `cardClips(group).length === 0`, **ẩn/xóa phần tử `#hint` khi có `?chapter=` hoặc `?test`** để `capture.py` chạy WebCodecs GPU tốc độ cao (không bị fallback về PNG chậm).

---

## 2. Cấu trúc Thư mục `studio/`

```text
d:\papercraft\
├── branding/folded-systems/          # Avatar, banner & channel-profile.json của Folded Systems
├── exports/                          # [gitignored] Thành phẩm cuối cùng lưu local theo <ep-id>/
│   └── ep01-carcassonne/             # [LOCAL-ONLY] Pilot lịch sử cũ — KHÔNG upload lên Folded Systems
├── skills/papercraft/                # Core Papercraft Engine (paperkit-2d/3d, music, sound, capture.py, measure.py)
├── tools/                            # Tự động hóa Chrome CDP & YouTube Studio (channel guard + bilingual UI)
└── studio/
    ├── README.md                     # Tài liệu quy trình tổng thể (file này)
    ├── FOLDED_SYSTEMS_MASTER_PLAN.md # Chiến lược tăng trưởng Tier-1, múi giờ EST/EDT & playbook Retention/CTR
    ├── ROADMAP_2_PILLARS.md          # Lộ trình 24 tập thuần Niche #4 (Series 1–4)
    ├── schedule.json                 # Lịch xuất bản máy đọc được (channel guard, UTC/NY/VN timestamps, status)
    ├── .gitignore                    # Chặn episodes/, frames/, narration/, output/, *.mp4, *.wav...
    ├── packs/
    │   ├── systems-pack.js           # Asset Pack chủ lực Niche #4 (10+ builders + SYSTEMS_PALETTE)
    │   └── medieval-pack.js          # [Legacy/Reference] Pack lịch sử cho pilot local-only ep01-carcassonne
    ├── scripts/
    │   ├── build_narration.py        # Tạo WAV 48kHz, timing.json & .srt từ script.json
    │   ├── assemble_episode.py       # Chụp stills + measure.py, render song song (--workers 2) 16:9 & 9:16 + mix -16 LUFS
    │   ├── archive_and_clean.py      # Copy thành phẩm sang exports/<ep-id>/, verify từng byte, xóa tạm
    │   └── run_schedule_queue.py     # Validate schedule.json, xem status & chạy hàng đợi upload YouTube theo lịch
    ├── templates/
    │   └── episode-template/         # Mẫu khởi tạo sạch cho mọi tập mới (index.html, score-template.js, script-template.json)
    └── episodes/                     # [gitignored] Thư mục làm việc tạm cho tập đang sản xuất
```

---

## 3. Quy trình CLI End-to-End cho Tập Mới (`studio/episodes/<ep-id>/`)

> **Lưu ý Windows PowerShell 5.1:** Không dùng `&&` hay `||` (dùng `;` hoặc chạy từng lệnh từ `d:\papercraft`).

### Bước 1 — Khởi tạo Thư mục Tập từ Template
Ví dụ với tập mở màn `s1e01-roman-aqueduct`:

```powershell
New-Item -ItemType Directory -Force studio/episodes/s1e01-roman-aqueduct | Out-Null
Copy-Item studio/templates/episode-template/index.html studio/episodes/s1e01-roman-aqueduct/index.html
Copy-Item studio/templates/episode-template/score-template.js studio/episodes/s1e01-roman-aqueduct/score.js
Copy-Item studio/templates/episode-template/script-template.json studio/episodes/s1e01-roman-aqueduct/script.json
```

*Importmap trong `index.html` đã trỏ sẵn:*
- `"three"` → `https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js`
- `"papercraft/"` → `../../../skills/papercraft/assets/`
- `"studio-packs/"` → `../../packs/`

### Bước 2 — Viết `script.json`, `score.js`, `scene.js` & Sinh Voice (`build_narration.py`)
1. Cập nhật `script.json`: `series: "Folded Systems"`, `episode: "<ep-id>"`, `pillar: "pillar-4-systems"`, 8 chương (`ch01`–`ch08` đạt tổng **8m30s–10m30s**, có câu dẫn nối `next_episode_id` ở cuối `ch08`), và 2 Shorts (`short01` ~40s từ `ch03`, `short02` ~40s từ `ch07`, kèm `output_filename`). Kiểm tra JSON hợp lệ:
   ```powershell
   python -m json.tool studio/episodes/s1e01-roman-aqueduct/script.json > $null
   ```
2. Trong `score.js` / `scene.js`: gọi `getChapterScore(chapterId, durationSec, 'auto')` để tự động phối **D Lydian** (mạch kỹ thuật) và **D Dorian** (`ch04`/`ch05`/`ch06` cao trào & khủng hoảng).
3. Viết `scene.js` 100% độc bản (đọc `./narration/timing.json`, ẩn `#hint` khi có `?chapter=` hoặc `?test`, dựng `H.printGround`, import `systems-pack.js` + 3 Hero Mechanics, kiểm `cardClips(node).length === 0`, gắn `H.setMusicRenderer(...)`).
4. Tạo file thoại `narration/*.wav`, `narration/timing.json` và phụ đề `output/<ep-id>.srt`:
   ```powershell
   python studio/scripts/build_narration.py --episode-dir studio/episodes/s1e01-roman-aqueduct
   ```

### Bước 3 — Kiểm thử Nhanh (`?test`, `--stills-only` & `measure.py`)
1. Chụp kiểm tra vật liệu, ánh sáng và va chạm giấy (`?test`):
   ```powershell
   python skills/papercraft/scripts/capture.py . test --page studio/episodes/s1e01-roman-aqueduct/index.html --out studio/episodes/s1e01-roman-aqueduct/frames --size 1600x900
   ```
2. Chụp toàn bộ ảnh tĩnh 8 chương + thumbnail `1920x1080` + safe zone `9:16` và đo chỉ số bằng `measure.py`:
   ```powershell
   python studio/scripts/assemble_episode.py --episode-dir studio/episodes/s1e01-roman-aqueduct --stills-only --workers 2
   ```
3. Mở xem các ảnh trong `frames/` (`test.png`, `ch01_still.png`..`ch08_still.png`, `thumbnail.png`, `short01_safe.png`, `short02_safe.png`) để duyệt bố cục trước khi render full video.

### Bước 4 — Render Song Song 16:9 Master & 9:16 Shorts (`--workers 2`)
Render WebCodecs GPU 24fps song song mặc định **2 luồng (`--workers 2`)**, hòa âm 3 lớp sidechain ducking chuẩn `-16 LUFS`, ghép crossfade 16:9 và xuất 2 Shorts 9:16:

```powershell
python studio/scripts/assemble_episode.py --episode-dir studio/episodes/s1e01-roman-aqueduct --workers 2 --shorts
```

- *Tăng tốc phần cứng mặc định (`dGPU + NVENC`):* `capture.py` và `assemble_episode.py` tự động ưu tiên GPU rời (`--gpu auto` → `high`) và mã hóa phần cứng `h264_nvenc` (`--encoder auto`) cho cả capture lẫn ghép master xfade. Dùng `--encoder nvenc|libx264|auto` hoặc `--gpu high|low|auto` để ép/debug khi cần.
- *Nếu VRAM GPU thấp hoặc một chương lỗi dở:* chạy lại an toàn với `--workers 1 --skip-existing` (hoặc lọc `--chapters ch03`).
- Soạn `studio/episodes/<ep-id>/youtube-package.md` đúng chuẩn parser của `tools/upload_youtube.py` (3 Title `< 65` ký tự, Description có Chapters chuẩn xác từ `timing.json`, Tags `< 500` ký tự, Thumbnail guide, 2 Shorts có `Related Video` trỏ về Title #1 của video chính, `Not Made for Kids`).

### Bước 5 — Lưu trữ Thành phẩm & Dọn dẹp Repo (`archive_and_clean.py`)
```powershell
python studio/scripts/archive_and_clean.py --episode-dir studio/episodes/s1e01-roman-aqueduct --dry-run
python studio/scripts/archive_and_clean.py --episode-dir studio/episodes/s1e01-roman-aqueduct
```

Kết quả lưu tại `d:\papercraft\exports\<ep-id>\` (`<ep-id>-1080p.mp4`, 2 file `short*.mp4`, `thumbnail-16x9.png`, `<ep-id>.srt`, `youtube-package.md`), đồng thời xóa sạch thư mục tạm `studio/episodes/<ep-id>/`.

### Bước 6 — Kiểm định & Lên lịch Tự động lên `Folded Systems` (`run_schedule_queue.py`)
```powershell
# Kiểm tra toán học toàn bộ schedule.json (channel guard, nhịp W1-W3 / W4+, múi giờ NY <-> +07:00, chuỗi next_episode_id)
python studio/scripts/run_schedule_queue.py validate --schedule studio/schedule.json

# Xem bảng trạng thái 4 Series / 24 tập và tập kế tiếp cần xử lý
python studio/scripts/run_schedule_queue.py status --schedule studio/schedule.json

# Xác thực auth Chrome profile 'life' trước khi upload
python tools/browser_session.py check-auth --targets youtube google

# Dry-run kiểm tra gói exports/<ep-id>/youtube-package.md & channel guard
python studio/scripts/run_schedule_queue.py schedule-episode --ep s1e01-roman-aqueduct --dry-run

# Upload tuần tự Main -> Short01 -> Short02 (kèm playlist Series & schedule-at từ schedule.json) và cập nhật nguyên tử schedule.json
python studio/scripts/run_schedule_queue.py schedule-episode --ep s1e01-roman-aqueduct
```

---

## 4. Checklist Trước Khi Commit Lên Git
- [ ] `git status` **chỉ** chứa code/tài liệu tái sử dụng (`studio/packs/*`, `studio/scripts/*`, `studio/templates/*`, `studio/*.md`, `studio/schedule.json`, `tools/*`, `tests/*`), **tuyệt đối không** có `exports/`, `studio/episodes/`, `.mp4`, `.wav`, hoặc `.png` render tạm.
- [ ] `python studio/scripts/run_schedule_queue.py validate --schedule studio/schedule.json` PASS (`exit 0`).
- [ ] `node tests/unit.mjs` và bộ test Python (`tests/test_browser_upload.py`, `tests/test_channel_update.py`, `tests/test_schedule_queue.py`) đạt 100% PASS.
- [ ] Mọi builder đóng góp vào `studio/packs/systems-pack.js` đều đã kiểm `cardClips(grp).length === 0` và `node --check`.
