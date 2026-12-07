# Folded Systems — Kế hoạch Tổng thể Phát triển Kênh & Lịch Xuất bản 24 Tập

> **Trạng thái chiến lược:** Khóa toàn bộ kho sản xuất `studio/` và lộ trình xuất bản về **100% Niche #4: Urban Planning & "How the World Works" (Miniature Systems)** cho kênh YouTube **`Folded Systems`** (`channel_id: UCzLFJDQ5Dj5JI7cGbm5NWwQ`).  
> **Nguồn chân lý máy đọc được:** [`studio/schedule.json`](./schedule.json) | **Lộ trình chi tiết 4 Series:** [`studio/ROADMAP_2_PILLARS.md`](./ROADMAP_2_PILLARS.md) | **Cấu hình thương hiệu:** [`branding/folded-systems/channel-profile.json`](../branding/folded-systems/channel-profile.json)

---

## 1. Độ Thuần Ngách (`Niche Purity`), Bảo vệ Kênh (`Channel Guard`) & Tài sản Cách ly

1. **Kênh Mục tiêu Duy nhất (`Target Channel`):**
   - Tên kênh: **`Folded Systems`** (`UCzLFJDQ5Dj5JI7cGbm5NWwQ`), định vị `Education` / `English (United States)` / thị trường `United States` (`not_for_kids: true`).
   - Toàn bộ metadata, từ khóa (`urban planning`, `how the world works`, `miniature systems`, `civil engineering`, `infrastructure explained`, `city design`), tiêu đề, mô tả và Shorts funnel phải phục vụ tệp khán giả tò mò kỹ thuật – hạ tầng (tương đồng nhóm khán giả *Practical Engineering*, *Real Engineering*, *Neo*, *Vox*).
2. **Rào chắn Kênh Cá nhân (`FORBIDDEN Channel Guard`):**
   - **TUYỆT ĐỐI CẤM** chạm, tải lên hoặc chỉnh sửa kênh cá nhân **`UCwkuMguQsV0_FhpDhSBhiIw`**.
   - Mọi lệnh qua `tools/upload_youtube.py`, `tools/update_youtube_channel.py` và `studio/scripts/run_schedule_queue.py` đều kiểm tra `forbidden_ids` và ném `ChannelGuardError` ngay lập tức nếu phiên trình duyệt đang đứng sai kênh.
3. **Cách ly Tuyệt đối `exports/ep01-carcassonne/` (`Local-Only Archive`):**
   - Tập thử nghiệm `ep01-carcassonne` (*Medieval Fortress Town / Siege of Carcassonne*) sử dụng `medieval-pack.js` thuộc ngách Lịch sử Trung Cổ (`Pillar #1`).
   - Để giữ **100% `Niche Purity`** cho thuật toán YouTube trong giai đoạn khởi động kênh `Folded Systems`, **`exports/ep01-carcassonne/` chỉ lưu trữ nội bộ trên máy local — TUYỆT ĐỐI KHÔNG upload lên `Folded Systems`**.
   - Không trộn các tập lịch sử thuần túy không có hệ thống kỹ thuật/hạ tầng vào 24 tập đầu tiên của `Folded Systems`.
4. **Chuẩn Sa bàn Giấy 3D (`Papercraft Aesthetic & Audio Signature`):**
   - 100% tập dùng `studio/packs/systems-pack.js` (65–80% cấu kiện chuẩn + tối thiểu 3 `Hero Mechanics` độc bản trong `scene.js`), chất liệu giấy `dead matte`, bóng đổ có màu theo môi trường, `cardClips(node).length === 0`, tắt/ẩn `#hint` khi có `?chapter=` hoặc `?test` để render WebCodecs GPU tốc độ cao.
   - Âm nhạc (`score.js` mode `'auto'`): dùng **`D Lydian`** (mạch lạc, sáng tỏ, nhịp cơ khí chuyển động) làm nền chủ đạo và chuyển **`D Dorian`** ở `ch04`–`ch06` khi mô tả tải cực đại, bão/hạn hán và giải pháp kỹ thuật ban đêm.
   - Giọng đọc: `en-GB-RyanNeural` (`rate: -4%`, `pitch: -2Hz`), hòa âm 3 lớp (`voice + felt-piano + paper foley`) chuẩn phát thanh `-16 LUFS`.

---

## 2. Chiến lược Phân phối Khán giả Tier-1 (`US / UK / EU`) & Khung giờ Vàng

Mốc lập lịch bắt đầu từ **Thứ Ba `2026-12-08` (`+07:00`, `Asia/Ho_Chi_Minh`)**, lấy **`America/New_York`** làm múi giờ neo chính (`timezone_primary`) để đón đỉnh lưu lượng **buổi sáng/giờ nghỉ trưa Bắc Mỹ (`US East & West`)** đồng thời chạm **khung giờ vàng sau giờ làm/học tại UK & Tây Âu (`GMT/CET`)**.

### 2.1. Giai đoạn Giờ Mùa Đông (`Winter Standard Time`: `2026-12-08` .. `2027-03-13`, `EST = UTC-5`)

Toàn bộ **24 tập của Series 1–4** (`2026-12-10` đến `2027-03-06`, Shorts kết thúc `2027-03-08`) nằm trọn trong khung Giờ Mùa Đông:

| Loại Video | Ngày trong tuần | Giờ Mỹ Đông (`EST`) | Giờ Mỹ Tây (`PST`) | Giờ Anh (`GMT`) | Giờ Tây Âu (`CET`) | Giờ Việt Nam (`+07:00`) | `UTC` |
|---|---|---|---|---|---|---|---|
| **Weekday Main** (16:9) | Thứ Ba / Thứ Năm | `11:00 EST` | `08:00 PST` | `16:00 GMT` | `17:00 CET` | **`23:00 +07:00`** *(cùng ngày)* | `16:00Z` |
| **Weekend Main** (16:9) | Thứ Bảy | `10:00 EST` | `07:00 PST` | `15:00 GMT` | `16:00 CET` | **`22:00 +07:00`** *(cùng ngày)* | `15:00Z` |
| **Shorts Funnel** (9:16) | `+24.5h`..`+72.5h` | `11:30 EST` | `08:30 PST` | `16:30 GMT` | `17:30 CET` | **`23:30 +07:00`** *(cùng ngày)* | `16:30Z` |

> **Quy tắc Offset Shorts (`24h–96h` sau Main):**
> - Với Main **Thứ Ba `23:00 +07:00`**: `short01` đăng **Thứ Tư `23:30 +07:00`** (`+24.5h`), `short02` đăng **Thứ Năm `23:30 +07:00`** (`+48.5h`).
> - Với Main **Thứ Bảy `22:00 +07:00`**: `short01` đăng **Chủ Nhật `23:30 +07:00`** (`+25.5h`), `short02` đăng **Thứ Hai `23:30 +07:00`** (`+49.5h`).
> - Với tập mở màn **`s1e01` (Thứ Năm `23:00 +07:00`)**: `short01` đăng **Thứ Sáu `23:30 +07:00`** (`+24.5h`), `short02` đăng **Chủ Nhật `23:30 +07:00`** (`+72.5h`).

### 2.2. Chuyển đổi Giờ Mùa Hè Bắc Mỹ (`DST Transition` từ `2027-03-14T07:00:00Z`, `EDT = UTC-4`)

Từ **`2027-03-14 02:00 EST -> 03:00 EDT` (`2027-03-14T07:00:00Z`)**, mọi lịch xuất bản cho **Season 2 / Series 5+** giữ nguyên đồng hồ địa phương Bắc Mỹ nhưng **giờ Việt Nam (`+07:00`) tự động lùi sớm 1 tiếng**:

| Loại Video (từ `2027-03-14`) | Giờ Mỹ Đông (`EDT`) | Giờ Mỹ Tây (`PDT`) | Giờ Việt Nam (`+07:00`) | `UTC` |
|---|---|---|---|---|
| **Weekday Main** (16:9) | `11:00 EDT` | `08:00 PDT` | **`22:00 +07:00`** | `15:00Z` |
| **Weekend Main** (16:9) | `10:00 EDT` | `07:00 PDT` | **`21:00 +07:00`** | `14:00Z` |
| **Shorts Funnel** (9:16) | `11:30 EDT` | `08:30 PDT` | **`22:30 +07:00`** | `15:30Z` |

*(Ghi chú đồng bộ Anh/EU: Trong 2 tuần `2027-03-14`..`2027-03-27`, UK/EU chưa đổi giờ hè nên `11:00 EDT` tương ứng `15:00 GMT / 16:00 CET`; từ Chủ Nhật `2027-03-28`, UK/EU chuyển sang `BST/CEST`, khớp lại `16:00 BST / 17:00 CEST`.)*

---

## 3. Nhịp Xuất bản (`Cadence Rules`) & Lịch Phát hành Đầy đủ 24 Tập

### 3.1. Phase 1 — Khởi động Warm-up (3 Tuần đầu: `W1–W3` = 4 Video Dài + 8 Shorts)

Mục tiêu: Giữ chất lượng kiểm định tuyệt đối ở 4 tập đầu để huấn luyện thuật toán đúng tệp `Miniature Systems`, đồng thời **tránh hoàn toàn vùng chết Giáng sinh `Dec 24–25`** tại US/UK/EU.

| Tuần | Tập (`id`) | Main (`VN +07:00` \| `NY EST`) | Short 01 (`VN +07:00`) | Short 02 (`VN +07:00`) | Tiêu đề SEO |
|---|---|---|---|---|---|
| **W1** | `s1e01-roman-aqueduct` | **Thu `2026-12-10 23:00`** \| `11:00 EST` | Fri `12-11 23:30` | Sun `12-13 23:30` | *How Roman Aqueducts Moved Millions of Liters Without a Single Pump* |
| **W2** | `s1e02-panama-canal` | **Tue `2026-12-15 23:00`** \| `11:00 EST` | Wed `12-16 23:30` | Thu `12-17 23:30` | *How the Panama Canal Lifts Massive Ships Over a Mountain Range* |
| **W2** | `s1e03-dutch-polders` | **Sat `2026-12-19 22:00`** \| `10:00 EST` | Sun `12-20 23:30` | Mon `12-21 23:30` | *How the Dutch Built a Country Below Sea Level* |
| **W3** | `s1e04-venice-lagoon` | **Sat `2026-12-26 22:00`** \| `10:00 EST` *(né Dec 24–25)* | Sun `12-27 23:30` | Mon `12-28 23:30` | *Why Venice Doesn't Sink — Inside the Lagoon's Hidden Engineering* |

### 3.2. Phase 2 — Scale Ổn định (Từ `W4` trở đi: Cố định 2 Video Dài/Tuần + 4 Shorts/Tuần)

Nhịp cố định: **Thứ Ba `23:00 +07:00`** (`Shorts` Thứ Tư & Thứ Năm `23:30 +07:00`) và **Thứ Bảy `22:00 +07:00`** (`Shorts` Chủ Nhật & Thứ Hai `23:30 +07:00`).

#### `Series 1: Hydraulic Wonders` *(Hoàn thiện trong W4)*
| Tuần | Tập (`id`) | Main (`VN +07:00`) | Short 01 \| Short 02 | Tiêu đề SEO |
|---|---|---|---|---|
| **W4** | `s1e05-persian-qanat` | **Tue `2026-12-29 23:00`** | Wed `12-30 23:30` \| Thu `12-31 23:30` | *The 3,000-Year-Old Underground Water Grid Under a Desert* |
| **W4** | `s1e06-angkor-hydraulic` | **Sat `2027-01-02 22:00`** | Sun `01-03 23:30` \| Mon `01-04 23:30` | *How Angkor's Hydraulic Grid Fed 750,000 People Year-Round* |

#### `Series 2: Global Arteries` *(`W5–W7`)*
| Tuần | Tập (`id`) | Main (`VN +07:00`) | Short 01 \| Short 02 | Tiêu đề SEO |
|---|---|---|---|---|
| **W5** | `s2e01-tokyo-rail-hub` | **Tue `2027-01-05 23:00`** | Wed `01-06 23:30` \| Thu `01-07 23:30` | *How Tokyo's Rail Hub Moves 3.5 Million People Without Colliding* |
| **W5** | `s2e02-rotterdam-port` | **Sat `2027-01-09 22:00`** | Sun `01-10 23:30` \| Mon `01-11 23:30` | *How an Automated Mega-Port Moves 10,000 Containers by Dawn* |
| **W6** | `s2e03-harbor-tidal-barrier` | **Tue `2027-01-12 23:00`** | Wed `01-13 23:30` \| Thu `01-14 23:30` | *How Giant Storm Surge Barriers Save Whole Cities from Flooding* |
| **W6** | `s2e04-alpine-base-tunnel` | **Sat `2027-01-16 22:00`** | Sun `01-17 23:30` \| Mon `01-18 23:30` | *How Engineers Carve High-Speed Rail Tunnels Under the Alps* |
| **W7** | `s2e05-london-underground` | **Tue `2027-01-19 23:00`** | Wed `01-20 23:30` \| Thu `01-21 23:30` | *How the London Underground Keeps 5 Million Daily Riders Moving* |
| **W7** | `s2e06-hub-spoke-airport` | **Sat `2027-01-23 22:00`** | Sun `01-24 23:30` \| Mon `01-25 23:30` | *How Mega-Airports Turn 1,000 Planes Around Every Single Day* |

#### `Series 3: Urban Blueprints` *(`W8–W10`)*
| Tuần | Tập (`id`) | Main (`VN +07:00`) | Short 01 \| Short 02 | Tiêu đề SEO |
|---|---|---|---|---|
| **W8** | `s3e01-barcelona-superblocks` | **Tue `2027-01-26 23:00`** | Wed `01-27 23:30` \| Thu `01-28 23:30` | *How Barcelona's Superblocks Reclaimed Streets From Traffic* |
| **W8** | `s3e02-amsterdam-bike-grid` | **Sat `2027-01-30 22:00`** | Sun `01-31 23:30` \| Mon `02-01 23:30` | *How Amsterdam Engineered Cities Around Bikes Instead of Cars* |
| **W9** | `s3e03-rome-sewer-grid` | **Tue `2027-02-02 23:00`** | Wed `02-03 23:30` \| Thu `02-04 23:30` | *How Ancient Rome Flushed a City of One Million People* |
| **W9** | `s3e04-london-1666-rebuild` | **Sat `2027-02-06 22:00`** | Sun `02-07 23:30` \| Mon `02-08 23:30` | *How the Great Fire of 1666 Redesigned London's Streets & Water* |
| **W10** | `s3e05-paris-haussmann-underground` | **Tue `2027-02-09 23:00`** | Wed `02-10 23:30` \| Thu `02-11 23:30` | *The Hidden Underground Machine Beneath Haussmann's Paris* |
| **W10** | `s3e06-tokyo-flood-cathedral` | **Sat `2027-02-13 22:00`** | Sun `02-14 23:30` \| Mon `02-15 23:30` | *Inside Tokyo's Giant Underground Flood-Control Cathedral* |

#### `Series 4: Hidden Machines` *(`W11–W13`)*
| Tuần | Tập (`id`) | Main (`VN +07:00`) | Short 01 \| Short 02 | Tiêu đề SEO |
|---|---|---|---|---|
| **W11** | `s4e01-medieval-watermill-factory` | **Tue `2027-02-16 23:00`** | Wed `02-17 23:30` \| Thu `02-18 23:30` | *How Medieval Watermills Powered an Early Industrial Revolution* |
| **W11** | `s4e02-power-grid-balancing` | **Sat `2027-02-20 22:00`** | Sun `02-21 23:30` \| Mon `02-22 23:30` | *How the Power Grid Balances Supply and Demand Every Second* |
| **W12** | `s4e03-suspension-bridge-physics` | **Tue `2027-02-23 23:00`** | Wed `02-24 23:30` \| Thu `02-25 23:30` | *How Suspension Bridges Hold Up Millions of Tons in High Winds* |
| **W12** | `s4e04-district-heating-nordic` | **Sat `2027-02-27 22:00`** | Sun `02-28 23:30` \| Mon `03-01 23:30` | *How Nordic Cities Heat Entire Neighborhoods From One Pipe Grid* |
| **W13** | `s4e05-skyscraper-wind-earthquakes` | **Tue `2027-03-02 23:00`** | Wed `03-03 23:30` \| Thu `03-04 23:30` | *How Supertall Skyscrapers Survive Earthquakes and Typhoon Winds* |
| **W13** | `s4e06-city-water-cycle` | **Sat `2027-03-06 22:00`** | Sun `03-07 23:30` \| Mon `03-08 23:30` | *Where Every Drop Goes — The Hidden Water Loop of a Modern City* |

---

## 4. Playbook Tăng trưởng: `Retention`, `CTR` & Phễu Chuyển đổi

### 4.1. `0–30s Hook` & Nhịp Kịch bản (`8m30s–10m30s` `Mid-roll Target`)
- **30 giây mở đầu (`ch01`):** Không dùng logo intro, không lời chào. Mở thẳng bằng một **con số vật lý gây sốc + nghịch lý kỹ thuật** ngay khi mặt đất sa bàn giấy đang `unfold` (ví dụ: *"Fifty kilometers of limestone gorge, zero pumps, and a slope shallower than a wheelchair ramp..."*).
- **Mục tiêu thời lượng `8m30s–10m30s` (`510s–630s`, ~1.350–1.550 từ):** Vượt gọn ngưỡng `8 phút` để mở khóa `mid-roll ads` (tăng RPM Tier-1 lên ~1.6×–2.2×) nhưng giữ tiết tấu chặt qua 8 chương (`ch01` Hook → `ch02` Ràng buộc địa hình → `ch03` Giải phẫu cơ chế → `ch04` Vận hành tải đỉnh → `ch05` Khủng hoảng/Áp lực → `ch06` Giải pháp thông minh → `ch07` Cao trào bình minh → `ch08` Di sản & Móc nối tập sau).
- **Chuyển cảnh thị giác liên tục:** Mỗi `beat` (`6–12s`) phải có chuyển động góc máy (`polarCameraPos` / `glideSchedule`) hoặc kích hoạt `Hero Mechanic` mới để người xem không rời mắt.

### 4.2. Chiến lược `CTR` (`Title < 65 chars` & `Thumbnail 16:9`)
- **Title Formula:** Dùng cấu trúc **`How [System] [Action/Impossible Feat]`** hoặc **`Why [Place] Doesn't [Failure]`** hoặc **`Inside [Hidden Megastructure]`**, ưu tiên **dưới 65 ký tự** để hiển thị nguyên vẹn trên màn hình điện thoại và `Suggested feed`.
- **Thumbnail Discipline:**
  - Chụp từ `index.html?chapter=thumb` (`1920x1080`) với góc máy ¾ tách khối kiến trúc chính rõ ràng khỏi nền `tilt-shift`.
  - Chữ overlay (nếu thêm ở hậu kỳ) **tối đa 2–4 từ** tương phản cao (`NO PUMPS`, `0.034% SLOPE`, `26M LIFT`), không che khuất cơ chế trung tâm, không lặp lại nguyên văn tiêu đề.

### 4.3. `Sequential End-Screen Teasers` & `Playlist Binge Chain`
- Trong beat cuối của `ch08`, lời thoại **BẮT BUỘC** cài câu dẫn sang `next_episode_id` ghi trong `schedule.json` (ví dụ từ `s1e01-roman-aqueduct` dẫn sang `s1e02-panama-canal`: nước đi lên qua núi thay vì chảy xuống dốc).
- Trên YouTube Studio, 20 giây cuối luôn gắn **2 End-Screen elements**: (1) `Next Episode` tương ứng `next_episode_id`, và (2) `Playlist` của Series hiện tại (`Series 1: Hydraulic Wonders`, v.v.) để tối đa hóa **`Session Watch Time`**.

### 4.4. Phễu `2 Shorts / Tập` với `Related Video` & `Friday Community Polls`
- **2 Shorts (`38–42s`, `9:16`):**
  - `short01` (`source_chapter: ch03`): Giải phẫu một bí mật kỹ thuật đơn lẻ trong 40 giây.
  - `short02` (`source_chapter: ch07`): Khoảnh khắc cao trào/bước ngoặt khi toàn hệ thống khớp nhịp.
  - Cả hai Shorts đều bắt buộc gắn **`Related Video`** trỏ thẳng tới video 16:9 chính của tập (`--related-video <main_title>`) và để trống dải trên/dưới `safe zone` theo `short01_safe.png` / `short02_safe.png`.
- **`Friday Community Polls` (Thứ Sáu hàng tuần `11:30 EST / 23:30 +07:00`):**
  - Đăng **1 Poll + ảnh still `1600x900`** trên Community Tab (ví dụ: *"Which hydraulic failure would break a Roman city fastest?"* hoặc bình chọn chủ đề Series tiếp theo). Mục đích: giữ tần suất chạm khán giả vào ngày trống giữa tập Thứ Ba và Thứ Bảy, kích hoạt lại nhóm subscriber xem video dài.

---

## 5. Quy trình Thực thi CLI & Hàng đợi Tự động

```powershell
# 1. Xác thực phiên Chrome 'life' & kiểm tra channel guard trước mọi thao tác upload
python tools/browser_session.py check-auth --targets youtube google

# 2. Render tập song song 2 worker (Master 16:9 + 2 Shorts 9:16 + Stills QA)
python studio/scripts/assemble_episode.py --episode-dir studio/episodes/s1e01-roman-aqueduct --workers 2 --shorts

# 3. Đóng gói & dọn thư mục tạm về exports/<ep-id>/
python studio/scripts/archive_and_clean.py --episode-dir studio/episodes/s1e01-roman-aqueduct

# 4. Kiểm tra toán học schedule.json & xem tiến độ toàn bộ 24 tập
python studio/scripts/run_schedule_queue.py validate --schedule studio/schedule.json
python studio/scripts/run_schedule_queue.py status --schedule studio/schedule.json

# 5. Dry-run trước khi lên lịch tự động Main + Short01 + Short02 lên Folded Systems
python studio/scripts/run_schedule_queue.py schedule-episode --ep s1e01-roman-aqueduct --dry-run
python studio/scripts/run_schedule_queue.py schedule-episode --ep s1e01-roman-aqueduct
```
