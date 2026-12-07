# Folded Systems Studio — Lộ trình 24 Tập Thuần Ngách (100% Niche #4: Miniature Systems)

> **Quyết định định hướng (Pivot 100%):** Toàn bộ kênh YouTube **`Folded Systems`** (`channel_id: UCzLFJDQ5Dj5JI7cGbm5NWwQ`) khóa chặt về **100% Niche #4 — Urban Planning & "How the World Works" (Miniature Systems)** trên nền tảng [`studio/packs/systems-pack.js`](./packs/systems-pack.js).  
> - **Legacy Pilot (Local-Only):** Tập `exports/ep01-carcassonne/` (*Pillar #1 Medieval Siege*) được giữ **lưu trữ nội bộ trên máy local — TUYỆT ĐỐI KHÔNG upload lên `Folded Systems`** để bảo toàn độ thuần thuật toán (`Niche Purity`).  
> - **Chiến lược tăng trưởng & khung giờ Tier-1:** Xem [`FOLDED_SYSTEMS_MASTER_PLAN.md`](./FOLDED_SYSTEMS_MASTER_PLAN.md).  
> - **Dữ liệu lịch xuất bản máy đọc được:** [`schedule.json`](./schedule.json) (kiểm chứng & chạy tự động bằng [`scripts/run_schedule_queue.py`](./scripts/run_schedule_queue.py); render song song với `assemble_episode.py --workers 2`).

---

## Quy tắc Thủ công & Chống Trùng lặp (*Anti-Cookie-Cutter*)

1. **Tái sử dụng thông minh (65–80%):** Import cấu kiện từ [`studio/packs/systems-pack.js`](./packs/systems-pack.js) (`buildAqueductArch`, `buildCanalLockGate`, `buildPolderWindmill`, `buildWaterwheelMill`, `buildBridgeCrossing`, `buildUrbanBlock`, `buildGantryCrane`, `buildMiniVehicle3D`, `buildFlowArrows3D`, `buildEngineer3D`). *(Riêng `s4e01` có thể tham khảo thêm prop xưởng/cối xay từ `medieval-pack.js` nếu cần.)*
2. **Độc bản 100% mỗi tập:** Mỗi tập tự viết `scene.js` riêng với mặt đất in thủy mặc riêng (`H.printGround`), **3 Hero Mechanics** riêng biệt (`cardClips(node).length === 0`), 5 mood ánh sáng (`day`, `golden`, `rainDusk`, `night`, `sunrise`), nhạc `score.js` mode `'auto'` (`D Lydian` + `D Dorian` cao trào), và câu dẫn `next_episode_id` ở cuối `ch08`.
3. **Nhịp xuất bản:**
   - **Phase 1 — Warm-up (`W1–W3`):** 4 video dài + 8 Shorts (né hoàn toàn `Dec 24–25`).
   - **Phase 2 — Scale (`W4–W13`):** Cố định 2 video dài/tuần (`Tue 23:00 +07:00` = `11:00 EST`, `Sat 22:00 +07:00` = `10:00 EST`) + 4 Shorts/tuần (`23:30 +07:00` = `11:30 EST`).

---

## Series 1: Hydraulic Wonders (`W1–W4`, Episodes 01–06)

| Ep # | ID (`schedule.json`) | Tuần & Lịch Main (`VN +07:00` \| `NY EST`) | Tiêu đề SEO (`< 66 chars`) | 3 Hero Mechanics (`scene.js`) | `Next Ep` |
|---|---|---|---|---|---|
| **01** | `s1e01-roman-aqueduct` | **W1** — Thu `2026-12-10 23:00` \| `11:00 EST` | *How Roman Aqueducts Moved Millions of Liters Without a Single Pump* | 1) Cầu máng Pont du Gard 3 tầng vòm đá vôi & dải nước `specus`<br>2) Bể chia `Castellum Divisorium` 3 cửa van & 3 tuyến ống chì<br>3) Thước thủy chuẩn `Chorobates` & đài phun nước Nîmes | `s1e02-panama-canal` |
| **02** | `s1e02-panama-canal` | **W2** — Tue `2026-12-15 23:00` \| `11:00 EST` | *How the Panama Canal Lifts Massive Ships Over a Mountain Range* | 1) Chuỗi 3 buồng âu tàu nâng hạ bằng trọng lực hồ Gatun<br>2) Cặp đầu máy kéo điện `mule` leo dốc dọc thành âu<br>3) Đập tràn & mặt cắt cân bằng thủy tĩnh Thái Bình Dương – Đại Tây Dương | `s1e03-dutch-polders` |
| **03** | `s1e03-dutch-polders` | **W2** — Sat `2026-12-19 22:00` \| `10:00 EST` | *How the Dutch Built a Country Below Sea Level* | 1) Bậc thang `boezem` 3 cấp với cối xay polder & trục vít Archimedes<br>2) Mặt cắt đê biển lõi sét kèm cống triều & vách ngăn vỡ đê<br>3) Lưới mương thoát nước polder dưới mực nước biển | `s1e04-venice-lagoon` |
| **04** | `s1e04-venice-lagoon` | **W3** — Sat `2026-12-26 22:00` \| `10:00 EST` *(né Dec 24–25)* | *Why Venice Doesn't Sink — Inside the Lagoon's Hidden Engineering* | 1) Mặt cắt bùn đầm phá lộ cọc gỗ sồi/trăn hóa đá cắm xuống tầng sét<br>2) Giếng lọc nước mưa qua cát dưới quảng trường `campo`<br>3) Cửa van đáy biển `MOSE` & xưởng đóng tàu dây chuyền `Arsenale` | `s1e05-persian-qanat` |
| **05** | `s1e05-persian-qanat` | **W4** — Tue `2026-12-29 23:00` \| `11:00 EST` | *The 3,000-Year-Old Underground Water Grid Under a Desert* | 1) Mặt cắt chân núi sa mạc lộ giếng mẹ chạm tầng chứa nước<br>2) Đường hầm dốc trọng lực kèm giếng thông gió tránh bốc hơi<br>3) Đồng hồ nước `fenjaan` & đập đá chia nước về vườn ốc đảo | `s1e06-angkor-hydraulic` |
| **06** | `s1e06-angkor-hydraulic` | **W4** — Sat `2027-01-02 22:00` \| `10:00 EST` | *How Angkor's Hydraulic Grid Fed 750,000 People Year-Round* | 1) Hồ chứa chữ nhật khổng lồ `baray` tích nước lũ gió mùa<br>2) Đập tràn đá ong & kênh tia điều tiết lũ – hạn theo mùa<br>3) Mạng thấm bão hòa nền cát chống lún tháp đền đá sa thạch | `s2e01-tokyo-rail-hub` |

---

## Series 2: Global Arteries (`W5–W7`, Episodes 07–12)

| Ep # | ID (`schedule.json`) | Tuần & Lịch Main (`VN +07:00` \| `NY EST`) | Tiêu đề SEO (`< 65 chars`) | 3 Hero Mechanics (`scene.js`) | `Next Ep` |
|---|---|---|---|---|---|
| **07** | `s2e01-tokyo-rail-hub` | **W5** — Tue `2027-01-05 23:00` \| `11:00 EST` | *How Tokyo's Rail Hub Moves 3.5 Million People Without Colliding* | 1) Cầu vượt đường sắt 3 tầng tách luồng Shinkansen – nội đô – metro<br>2) Giãn cách tàu động 90 giây & bộ ghi chuyển ray đồng bộ<br>3) Cầu đi bộ sảnh chờ đa tầng & mũi tên dòng khách phân màu | `s2e02-rotterdam-port` |
| **08** | `s2e02-rotterdam-port` | **W5** — Sat `2027-01-09 22:00` \| `10:00 EST` | *How an Automated Mega-Port Moves 10,000 Containers by Dawn* | 1) Dàn cẩu bờ `gantry crane` (`trolley + hoist`) bốc xếp đồng bộ<br>2) Đội xe tự hành `AGV` phân luồng container ra tàu hỏa, xe tải & sà lan<br>3) Bãi xếp tự động & tường bến nước sâu vận hành 24/7 | `s2e03-harbor-tidal-barrier` |
| **09** | `s2e03-harbor-tidal-barrier` | **W6** — Tue `2027-01-12 23:00` \| `11:00 EST` | *How Giant Storm Surge Barriers Save Whole Cities from Flooding* | 1) Cặp cánh cổng nổi khổng lồ kiểu `Maeslant` xoay khép luồng cảng<br>2) Cầu cất đối trọng `bascule` nâng hạ phối hợp tàu qua âu<br>3) Van dằn nước đánh chìm cổng & cảm biến triều cường tự động | `s2e04-alpine-base-tunnel` |
| **10** | `s2e04-alpine-base-tunnel` | **W6** — Sat `2027-01-16 22:00` \| `10:00 EST` | *How Engineers Carve High-Speed Rail Tunnels Under the Alps* | 1) Mặt cắt núi Alps so sánh tuyến xoắn đỉnh núi vs hầm phẳng `57 km`<br>2) Khiên đào `TBM` hai ống song song kèm hầm nối cứu nạn<br>3) Giếng thông gió giảm áp suất piston & vòng tránh tàu cao tốc | `s2e05-london-underground` |
| **11** | `s2e05-london-underground` | **W7** — Tue `2027-01-19 23:00` \| `11:00 EST` | *How the London Underground Keeps 5 Million Daily Riders Moving* | 1) Hầm đào lấp gạch Victoria vs ống gang khoan sâu trong tầng sét<br>2) Đường ray dốc gù tại ga tận dụng trọng lực tăng tốc & hãm phanh<br>3) Giếng thang cuốn xuyên sông Thames & vòng tín hiệu khối động | `s2e06-hub-spoke-airport` |
| **12** | `s2e06-hub-spoke-airport` | **W7** — Sat `2027-01-23 22:00` \| `10:00 EST` | *How Mega-Airports Turn 1,000 Planes Around Every Single Day* | 1) Đường băng song song gom sóng hạ/cất cánh theo nhịp 90 phút<br>2) Hệ băng chuyền phân loại hành lý khay nghiêng dưới nhà ga<br>3) Vũ điệu quay đầu `45 phút` tại sân đỗ: nhiên liệu, đẩy lùi & đường lăn | `s3e01-barcelona-superblocks` |

---

## Series 3: Urban Blueprints (`W8–W10`, Episodes 13–18)

| Ep # | ID (`schedule.json`) | Tuần & Lịch Main (`VN +07:00` \| `NY EST`) | Tiêu đề SEO (`< 65 chars`) | 3 Hero Mechanics (`scene.js`) | `Next Ep` |
|---|---|---|---|---|---|
| **13** | `s3e01-barcelona-superblocks` | **W8** — Tue `2027-01-26 23:00` \| `11:00 EST` | *How Barcelona's Superblocks Reclaimed Streets From Traffic* | 1) Lưới ô bát giác `Cerdà` gộp cụm `3×3` khối nhà thành một `superblock`<br>2) Hình học đường nội khu buộc rẽ vòng để đẩy xe xuyên tâm ra vành đai<br>3) Ngã tư hoàn trả cho cây xanh, làn xe đạp & khoang giao hàng nội bộ | `s3e02-amsterdam-bike-grid` |
| **14** | `s3e02-amsterdam-bike-grid` | **W8** — Sat `2027-01-30 22:00` \| `10:00 EST` | *How Amsterdam Engineered Cities Around Bikes Instead of Cars* | 1) Vòng xuyến bảo vệ kiểu Hà Lan tách xe đạp – bộ hành – tram – ô tô<br>2) Nhịp đèn làn sóng xanh & bãi gửi hàng nghìn xe đạp chìm dưới kênh<br>3) Chốt chặn `modal filter` biến phố cắt ngang thành hành lang yên tĩnh | `s3e03-rome-sewer-grid` |
| **15** | `s3e03-rome-sewer-grid` | **W9** — Tue `2027-02-02 23:00` \| `11:00 EST` | *How Ancient Rome Flushed a City of One Million People* | 1) Hệ cấp–thoát 2 tầng nối đài phun cầu dẫn với dòng xả liên tục<br>2) Cống vòm đá `Cloaca Maxima` tiêu úng thẳng ra sông Tiber<br>3) Cửa van chống nước sông dâng ngược & giếng thăm giữ vận tốc xối | `s3e04-london-1666-rebuild` |
| **16** | `s3e04-london-1666-rebuild` | **W9** — Sat `2027-02-06 22:00` \| `10:00 EST` | *How the Great Fire of 1666 Redesigned London's Streets & Water* | 1) So sánh trước/sau: ngõ gỗ nhô tầng vs phố gạch có tường chống cháy<br>2) Bờ kè mở rộng kèm ống dẫn nước thân cây du khoét rỗng có áp<br>3) Quy chuẩn chiều cao phố & trạm xe bơm nước chữa cháy giáo xứ | `s3e05-paris-haussmann-underground` |
| **17** | `s3e05-paris-haussmann-underground` | **W10** — Tue `2027-02-09 23:00` \| `11:00 EST` | *The Hidden Underground Machine Beneath Haussmann's Paris* | 1) Mặt cắt đại lộ lộ ống nước sạch, cống đi bộ, ống gas & thư khí nén<br>2) Độ dốc thoát nước trọng lực từ hồ Montmartre ra sông Seine<br>3) Đại lộ xuyên tâm nối ga tàu hỏa & hành lang hạ tầng ngầm đồng bộ | `s3e06-tokyo-flood-cathedral` |
| **18** | `s3e06-tokyo-flood-cathedral` | **W10** — Sat `2027-02-13 22:00` \| `10:00 EST` | *Inside Tokyo's Giant Underground Flood-Control Cathedral* | 1) 5 giếng đứng khổng lồ thu nước lũ từ các sông nhỏ ngoại ô Saitama<br>2) Đường hầm gom sâu `6.3 km` dẫn vào đại sảnh cân áp `59 cột bê tông`<br>3) Bốn tuabin bơm `14.000 mã lực` xả `200 tấn/giây` ra sông Edo | `s4e01-medieval-watermill-factory` |

---

## Series 4: Hidden Machines (`W11–W13`, Episodes 19–24)

| Ep # | ID (`schedule.json`) | Tuần & Lịch Main (`VN +07:00` \| `NY EST`) | Tiêu đề SEO (`< 65 chars`) | 3 Hero Mechanics (`scene.js`) | `Next Ep` |
|---|---|---|---|---|---|
| **19** | `s4e01-medieval-watermill-factory` | **W11** — Tue `2027-02-16 23:00` \| `11:00 EST` | *How Medieval Watermills Powered an Early Industrial Revolution* | 1) Đập tràn & máng dẫn có cửa phai tập trung cột áp vào bánh xe nước<br>2) Trục cam & bánh răng lồng đèn biến chuyển động quay thành búa rèn, cưa & nghiền giấy<br>3) Dãy 4 xưởng thủ công nối tiếp cùng chia sẻ một nhánh sông dẫn dòng | `s4e02-power-grid-balancing` |
| **20** | `s4e02-power-grid-balancing` | **W11** — Sat `2027-02-20 22:00` \| `10:00 EST` | *How the Power Grid Balances Supply and Demand Every Second* | 1) Cân bằng tần số `50/60Hz` giữa nhà máy nền, điện gió/mặt trời & cao điểm tối<br>2) Thủy điện tích năng trên núi & trạm pin hấp thụ dư thừa và xả tức thì<br>3) Trạm biến áp nâng–hạ thế & lưới truyền tải ngăn sụp lưới dây chuyền | `s4e03-suspension-bridge-physics` |
| **21** | `s4e03-suspension-bridge-physics` | **W12** — Tue `2027-02-23 23:00` \| `11:00 EST` | *How Suspension Bridges Hold Up Millions of Tons in High Winds* | 1) Đường truyền lực tải trọng mặt cầu kéo cáp parabol neo sâu vào đá gốc<br>2) Dầm hộp khí động học & khe thoát gió triệt tiêu cộng hưởng xoáy `Karman`<br>3) Dây treo đứng & tháp chịu nén uốn dẻo dưới tải nhiệt và giao thông | `s4e04-district-heating-nordic` |
| **22** | `s4e04-district-heating-nordic` | **W12** — Sat `2027-02-27 22:00` \| `10:00 EST` | *How Nordic Cities Heat Entire Neighborhoods From One Pipe Grid* | 1) Nhà máy đồng phát nhiệt–điện cấp mạng ống nước nóng cấp/hồi cách nhiệt<br>2) Tháp tích nhiệt phân tầng khổng lồ gánh đỉnh sưởi sáng mùa đông<br>3) Bộ trao đổi nhiệt dưới lòng phố phân phối thẳng tới từng tòa nhà | `s4e05-skyscraper-wind-earthquakes` |
| **23** | `s4e05-skyscraper-wind-earthquakes` | **W13** — Tue `2027-03-02 23:00` \| `11:00 EST` | *How Supertall Skyscrapers Survive Earthquakes and Typhoon Winds* | 1) Mặt cắt lõi nhà chọc trời lộ con lắc giảm chấn `660 tấn` lắc ngược pha<br>2) Gối cách chấn đàn hồi tách dao động cắt nền đá khỏi thân tháp<br>3) Mặt đứng giật cấp xoắn & tầng thoáng khí xé nhỏ xoáy gió bão | `s4e06-city-water-cycle` |
| **24** | `s4e06-city-water-cycle` | **W13** — Sat `2027-03-06 22:00` \| `10:00 EST` | *Where Every Drop Goes — The Hidden Water Loop of a Modern City* | 1) Hồ đầu nguồn, bể lọc cát/than hoạt tính & đài nước giữ áp lực khu phố<br>2) Mạng ống cấp nước có áp tách biệt hoàn toàn với cống thoát nước thải trọng lực<br>3) Nhà máy sục khí sinh học & khử trùng `UV` trả nước sạch về hạ lưu sông | *(Season 2 — EDT)* |

---

## Ghi chú Bảo trì Tài liệu & Hàng đợi

- Từ **`2027-03-14T07:00:00Z`** (`EDT = UTC-4`), các tập Season 2 / Series 5+ chuyển khung giờ Việt Nam sang **`22:00 +07:00`** (Thứ Ba/Thứ Năm), **`21:00 +07:00`** (Thứ Bảy) và **`22:30 +07:00`** (Shorts) theo quy tắc `cadence_rules` trong [`schedule.json`](./schedule.json).
- Trạng thái thực tế (`planned` → `scheduled` → `published`) và metadata upload (`video_id`, `video_url`, `scheduled_at`) được [`scripts/run_schedule_queue.py`](./scripts/run_schedule_queue.py) cập nhật nguyên tử ngay bên trong [`schedule.json`](./schedule.json).
