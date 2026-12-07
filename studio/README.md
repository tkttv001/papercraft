# Paper Worlds Studio — Quy trình Sản xuất Video Papercraft 3D

> **Triết lý kho lưu trữ (Zero-Bloat Repo):** Git chỉ giữ **engine/kit (`skills/papercraft/`)**, **asset packs tái sử dụng (`studio/packs/`)**, **pipeline scripts (`studio/scripts/`)**, **template tập mẫu (`studio/templates/`)**, và **tài liệu định hướng**. Toàn bộ file nặng của từng tập (`studio/episodes/<ep-id>/` và thành phẩm `exports/<ep-id>/`) được `.gitignore` loại trừ và tự động dọn dẹp sau khi nghiệm thu.

---

## 1. Hai Trụ Cột Nội Dung Kênh (2 Channel Content Pillars)

Kênh sản xuất luân phiên giữa **2 ngách chủ lực** (chi tiết lịch 24 tập tại [ROADMAP_2_PILLARS.md](./ROADMAP_2_PILLARS.md)) để tối ưu cả tệp khán giả **History Documentary** lẫn **Urban Planning / Engineering Explainers**:

| Trụ cột | Tên gọi & Định vị | Asset Pack Nền | Âm nhạc đặc trưng (`score.js`) |
|---|---|---|---|
| **Pillar #1** | **Lịch sử Đời sống, Thành thị & Trận đánh trên Sa bàn Giấy**<br>*(Medieval Daily Life, Sieges, Castles & Historical Turning Points)* | `studio/packs/medieval-pack.js` | **D Dorian** chuyển **D Major** (trầm ấm, cổ kính, hồi hộp rồi khải hoàn) |
| **Pillar #4** | **Quy hoạch Đô thị & "Thế giới vận hành ra sao" — Miniature Systems**<br>*(Urban Planning, Canals, Aqueducts, Polders, Ports & Rail Hubs)* | `studio/packs/systems-pack.js` | **D Lydian** / **D Dorian** (nhịp cơ khí chuyển động, tươi sáng, phân tích dòng chảy) |

### Quy ước tái sử dụng & chống rập khuôn (*Anti-Cookie-Cutter Rule*)
- **Tái sử dụng thông minh (65–80%):** Import các cấu kiện chuẩn từ `studio-packs/medieval-pack.js` hoặc `studio-packs/systems-pack.js` (nhà cửa, tháp, cối xay, kênh đào, cầu, nhân vật 3D, mũi tên dòng chảy 3D).
- **Không bao giờ rập khuôn (*Never Cookie-Cutter!*):** Mỗi tập **BẮT BUỘC** tự viết `scene.js` riêng hoàn toàn:
  1. Thiết kế **bảng màu riêng (`PALETTE`)** và **mặt nền in thủy mặc riêng (`H.printGround`)** theo địa lý tập đó (sông uốn, độ cao, đá núi, kênh cảng, đường ray, ruộng bậc thang...).
  2. Xây tối thiểu **2–3 Hero Mechanics độc bản** cho tập đó (cửa âu tàu nâng hạ nước, máy bắn đá, van thủy triều, toa tàu đổi ghi, cần trục container...).
  3. Đạo diễn **quỹ đạo camera (`glideSchedule`, `polarCameraPos`)** và **chuyển ánh sáng (`H.mixMood`)** bám sát từng beat trong `narration/timing.json`.
  4. Tuân thủ `skills/papercraft/SKILL.md`: giấy `dead matte`, bóng đổ có màu theo thế giới (`colored shadows`), `cardClips(group).length === 0`, không đặt HTML HUD/text đè lên canvas khi quay video.

---

## 2. Cấu trúc Thư mục `studio/`

```text
d:\papercraft\
├── exports/                          # [gitignored] Thành phẩm cuối cùng lưu local theo <ep-id>/
├── skills/papercraft/                # Core Papercraft Engine (paperkit-2d/3d, music, sound, capture.py, measure.py)
└── studio/
    ├── README.md                     # Tài liệu quy trình tổng thể (file này)
    ├── ROADMAP_2_PILLARS.md          # Lộ trình 24 tập Season 1–2 luân phiên Pillar #4 & Pillar #1
    ├── .gitignore                    # Chặn episodes/, frames/, narration/, output/, *.mp4, *.wav...
    ├── packs/
    │   ├── medieval-pack.js          # Asset Pack Pillar #1 (22+ builders + props)
    │   └── systems-pack.js           # Asset Pack Pillar #4 (Canal locks, Aqueduct, Polder, Gantry, FlowArrows...)
    ├── scripts/
    │   ├── build_narration.py        # Tạo WAV 48kHz, timing.json & .srt từ script.json
    │   ├── assemble_episode.py       # Chụp stills + measure.py, render 16:9 & 9:16 + mix 3 lớp (-16 LUFS)
    │   └── archive_and_clean.py      # Copy thành phẩm sang exports/<ep-id>/, verify byte size, xóa tạm
    ├── templates/
    │   └── episode-template/         # Mẫu khởi tạo sạch cho mọi tập mới
    │       ├── index.html            # Importmap: three, papercraft/, studio-packs/
    │       ├── score-template.js     # Bộ sinh nhạc felt-piano D Dorian / D Lydian
    │       └── script-template.json  # Schema chuẩn 8 chương + 2 Shorts (kèm output_filename)
    └── episodes/                     # [gitignored] Thư mục làm việc tạm cho tập đang sản xuất
        └── <ep-id>/                  # Sẽ bị archive_and_clean.py xóa sạch sau khi xuất exports/<ep-id>/
```

---

## 3. Quy trình CLI End-to-End cho Tập Mới (`studio/episodes/<ep-id>/`)

> **Lưu ý Windows PowerShell 5.1:** Chạy tuần tự từng lệnh hoặc phân tách bằng `;` (không dùng `&&` hay `||`). Luôn chạy từ thư mục gốc `d:\papercraft`.

### Bước 1 — Khởi tạo thư mục tập từ Template
Copy template sang `studio/episodes/<ep-id>/` (ví dụ `ep02-roman-aqueduct`):

```powershell
New-Item -ItemType Directory -Force studio/episodes/ep02-roman-aqueduct | Out-Null
Copy-Item studio/templates/episode-template/index.html studio/episodes/ep02-roman-aqueduct/index.html
Copy-Item studio/templates/episode-template/score-template.js studio/episodes/ep02-roman-aqueduct/score.js
Copy-Item studio/templates/episode-template/script-template.json studio/episodes/ep02-roman-aqueduct/script.json
```

*Importmap trong `index.html` đã trỏ sẵn:*
- `"three"` → `https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js`
- `"papercraft/"` → `../../../skills/papercraft/assets/`
- `"studio-packs/"` → `../../packs/`

### Bước 2 — Viết `script.json`, `score.js`, `scene.js` & Sinh Voice (`build_narration.py`)
1. Cập nhật `script.json`: sửa `episode`, `pillar`, `title`, 8 chương (`ch01`–`ch08`), 2 Shorts (`short01`, `short02` kèm `output_filename`). Kiểm tra JSON hợp lệ:
   ```powershell
   python -m json.tool studio/episodes/ep02-roman-aqueduct/script.json > $null
   ```
2. Tùy chỉnh `score.js`: chọn `'lydian'` (Pillar #4) hoặc `'dorian'` (Pillar #1) trong `getChapterScore(chapterId, durationSec, mode)`.
3. Viết mới hoàn toàn **`scene.js`** (đọc `./narration/timing.json`, dựng mặt đất `H.printGround`, dùng `studio-packs/*.js` + hero mechanics riêng của tập, cài nhánh `?test` kiểm `cardClips(node).length === 0`, gắn `H.setMusicRenderer(...)`).
4. Tạo toàn bộ file thoại `narration/*.wav`, `narration/timing.json`, và phụ đề `output/<ep-id>.srt`:
   ```powershell
   python studio/scripts/build_narration.py --episode-dir studio/episodes/ep02-roman-aqueduct
   ```

### Bước 3 — Kiểm thử Nhanh (`?test`, `--stills-only` & `measure.py`)
1. Chụp kiểm tra chất liệu, ánh sáng và va chạm thẻ giấy ở chế độ `?test`:
   ```powershell
   python skills/papercraft/scripts/capture.py . test --page studio/episodes/ep02-roman-aqueduct/index.html --out studio/episodes/ep02-roman-aqueduct/frames --size 1600x900
   ```
2. Chụp toàn bộ ảnh tĩnh đại diện 8 chương + thumbnail 1920×1080 + khung an toàn `9:16` (`--safe all`) và tự động chạy `measure.py` cho từng chương:
   ```powershell
   python studio/scripts/assemble_episode.py --episode-dir studio/episodes/ep02-roman-aqueduct --stills-only
   ```
3. Mở xem các ảnh trong `studio/episodes/ep02-roman-aqueduct/frames/` (`test.png`, `ch01_still.png`..`ch08_still.png`, `thumbnail.png`, `short01_safe.png`, `short02_safe.png`) để duyệt bố cục, độ mờ tilt-shift và vùng chữ an toàn trước khi render full video. (Nếu cần đo riêng 1 khung: `python skills/papercraft/scripts/measure.py <still.png> --profile storybook`.)

### Bước 4 — Render 16:9 Master & 9:16 Shorts (`assemble_episode.py`)
Chạy render WebCodecs GPU 24fps, hòa âm 3 lớp (nhạc felt-piano + paper foley `-18 dB` dưới nhạc + giọng đọc sidechain ducking chuẩn `-16 LUFS`), ghép crossfade 16:9 và xuất luôn 2 Shorts 9:16:

```powershell
python studio/scripts/assemble_episode.py --episode-dir studio/episodes/ep02-roman-aqueduct --shorts
```

- *Gợi ý tăng tốc khi sửa từng chương:* dùng `--chapters ch03` hoặc `--skip-existing`.
- Viết thêm `studio/episodes/ep02-roman-aqueduct/youtube-package.md` (Title A/B, Description có Chapters chuẩn xác từ `timing.json`, Tags, Thumbnail overlay & Shorts funnel checklist).

### Bước 5 — Lưu trữ Thành phẩm & Dọn dẹp Repo (`archive_and_clean.py`)
Chạy `--dry-run` để kiểm tra danh sách file sẽ xuất trước, sau đó đóng gói sang `exports/<ep-id>/`, xác minh từng byte (fail-fast nếu thiếu hoặc lệch byte), và xóa sạch thư mục tạm `studio/episodes/<ep-id>/`:

```powershell
python studio/scripts/archive_and_clean.py --episode-dir studio/episodes/ep02-roman-aqueduct --dry-run
python studio/scripts/archive_and_clean.py --episode-dir studio/episodes/ep02-roman-aqueduct
```

Kết quả tại `d:\papercraft\exports\ep02-roman-aqueduct\`:
- `<ep-id>-1080p.mp4` (Master 16:9)
- `short01-*.mp4`, `short02-*.mp4` (2 Shorts 9:16)
- `thumbnail-16x9.png`
- `<ep-id>.srt`
- `youtube-package.md`

---

## 4. Checklist Trước Khi Commit Lên Git
- [ ] `git status` **chỉ** chứa code tái sử dụng (`studio/packs/*`, `studio/scripts/*`, `studio/templates/*`, `studio/*.md`), **tuyệt đối không** có `exports/`, `studio/episodes/`, `.mp4`, `.wav`, hoặc `.png` render tạm.
- [ ] `node tests/unit.mjs` đạt 100% PASS nếu chỉnh sửa lõi engine.
- [ ] Mọi builder mới đóng góp vào `studio/packs/*.js` đều đã kiểm `cardClips(grp).length === 0` và `node --check`.
