# Paper Worlds Studio — Lộ trình 24 Tập (Season 1 & Season 2: Alternating 2-Pillar Slate)

**Chiến lược kênh:** Luân phiên chặt chẽ giữa **2 Trụ cột Nội dung** để kết hợp lưu lượng tìm kiếm lịch sử bền vững (**Pillar #1**) và sức hút lan truyền cao của cơ chế trực quan hóa hệ thống (**Pillar #4**):
- **Pillar #1 (Số lẻ `Ep 01, 03, 05, ...`):** *Lịch sử Đời sống, Thành thị & Trận đánh trên Sa bàn Giấy* — Pack nền: [`studio/packs/medieval-pack.js`](./packs/medieval-pack.js) *(65–80% tái sử dụng + 2–3 Hero Mechanics độc bản)*.
- **Pillar #4 (Số chẵn `Ep 02, 04, 06, ...`):** *Quy hoạch Đô thị & "Thế giới vận hành ra sao" — Miniature Systems* — Pack nền: [`studio/packs/systems-pack.js`](./packs/systems-pack.js) *(65–80% tái sử dụng + cơ chế dòng chảy/vận hành riêng)*.

> **Quy tắc chống trùng lặp:** Mỗi tập đều sở hữu `scene.js` viết mới hoàn toàn (địa hình `H.printGround`, ánh sáng `H.mixMood`, âm nhạc `score.js` D Dorian / D Lydian và góc quay riêng) — **không bao giờ** dựng tập mới bằng cách thay màu bản cũ.

---

## Season 1 (Episodes 01 – 12)

| Ep # | Trụ cột & Pack | Tiêu đề Dự kiến (SEO + Hook) | Trạng thái | Tái sử dụng từ Pack | Hero Mechanics & Thiết kế Riêng của Tập (`scene.js`) |
|---|---|---|---|---|---|
| **01** | **Pillar #1** (`medieval-pack.js`) | *How a Medieval Fortress Town Survived a 5-Year Siege — And the Legend of Lady Carcas* **(Carcassonne)** | **Archived locally** (`exports/ep01-carcassonne/`) | 100% baseline `medieval-pack.js` (walls, barbican, keep, bourg, siege camp, villagers) | Cầu nâng hạ (`buildDrawbridge`), máy bắn đá đối trọng (`buildTrebuchet`), chuông tháp lắc (`bellPivot`), hình nộm rơm tuần tra & cú ném lợn qua thành |
| **02** | **Pillar #4** (`systems-pack.js`) | *How Roman Aqueducts Moved Millions of Liters Without a Single Pump* **(Pont du Gard & Nîmes)** | Planned | ~70% (`buildAqueductArch`, `buildUrbanBlock`, `buildFlowArrows3D`, `buildEngineer3D`) | Địa hình thung lũng đá vôi dốc 3 tầng vòm, bể lắng *castellum divisorium* chia 3 đường ống chì & máng dẫn nước chảy liên tục |
| **03** | **Pillar #1** (`medieval-pack.js`) | *The Island Monastery That Never Fell — Mont-Saint-Michel's Tidal Defense* | Planned | ~70% (`buildCurtainWall`, `buildCitadelTower`, `buildMedievalCottage`, `buildVillager3D`) | Thủy triều dâng/rút biến đổi bề mặt cát-biển theo thời gian chương, đường đắp cao ngập nước & tời kéo lương thực dọc vách đá |
| **04** | **Pillar #4** (`systems-pack.js`) | *How the Panama Canal Lifts Massive Ships Over a Mountain Range* **(Gravity Locks)** | Planned | ~75% (`buildCanalLockGate`, `buildGantryCrane`, `buildMiniVehicle3D` barge, `buildFlowArrows3D`) | Chuỗi 3 buồng âu tàu bậc thang thông nhau bằng trọng lực hồ Gatun, đầu máy kéo *mule* hai bên ray & mực nước dâng hạ đồng bộ |
| **05** | **Pillar #1** (`medieval-pack.js`) | *1453: The Walls of Constantinople — And the Giant Bronze Cannon That Broke Them* | Planned | ~65% (`buildCurtainWall`, `buildCitadelTower`, `buildSiegeTent`, `buildSoldier3D`, `buildPalisade`) | 3 lớp tường Theodosian phân bậc + hào nước, dây xích chắn vịnh Golden Horn, thuyền gỗ kéo qua đồi & đại bác Orban giật lùi |
| **06** | **Pillar #4** (`systems-pack.js`) | *How the Dutch Built a Country Below Sea Level* **(Polders, Dikes & Windmills)** | Planned | ~75% (`buildPolderWindmill`, `buildCanalLockGate`, `buildBridgeCrossing`, `buildFlowArrows3D`) | Hệ thống 3 bậc ao chứa (*boezem*) bơm nước giật cấp từ đất trũng ra sông, trục vít Archimedes quay & đê chắn vỡ khẩn cấp |
| **07** | **Pillar #1** (`medieval-pack.js`) | *Inside a Medieval Castle During Winter: How 400 People Heated, Ate, and Survived* | Planned | ~80% (`buildGreatKeepAndBellTower`, `buildArtisanWorkshop`, `buildMedievalCottage`, `buildMarketStall`) | Bảng màu băng tuyết & ánh lửa sưởi đêm, ống khói tỏa nhiệt giữa phòng đại sảnh, kho ướp muối & hào nước đóng băng |
| **08** | **Pillar #4** (`systems-pack.js`) | *Why Venice Doesn't Sink — Inside the Lagoon's Hidden Engineering* | Planned | ~65% (`buildUrbanBlock`, `buildBridgeCrossing`, `buildMiniVehicle3D` barge, `buildFlowArrows3D`) | Mặt cắt cọc gỗ sồi đóng xuống bùn nén không oxy, giếng lọc nước mưa qua cát ven đầm phá & dây chuyền đóng tàu Arsenale |
| **09** | **Pillar #1** (`medieval-pack.js`) | *How Medieval Siege Engineers Actually Took a Stone Castle (Sapping, Rams & Fire)* | Planned | ~80% (`buildTrebuchet`, `buildCurtainWall`, `buildPalisade`, `buildSoldier3D`) | Tháp công thành di động hạ cầu sập, hầm đào khoét móng tường chống cột gỗ đốt cháy (*undermining*) & mái che búa phá thành |
| **10** | **Pillar #4** (`systems-pack.js`) | *The 3,000-Year-Old Underground Water System Built Under a Desert* **(Persian Qanat)** | Planned | ~65% (`buildAqueductArch`, `buildWaterwheelMill`, `buildFlowArrows3D`, `buildEngineer3D`) | Địa hình sa mạc cắt lớp lộ chuỗi giếng mẹ (*mother well*) và kênh ngầm dốc thoải tránh bốc hơi dẫn thẳng ra ốc đảo chia nước |
| **11** | **Pillar #1** (`medieval-pack.js`) | *A Day in a Medieval Market Town: Guilds, Bakers, and the Night Watch* | Planned | ~85% (`buildMarketStall`, `buildArtisanWorkshop`, `buildMedievalCottage`, `buildVillager3D`) | Nhịp đồng hồ ngày-đêm từ chợ sớm đến giờ giới nghiêm, tháp chuông đóng cổng thành, đội tuần đêm cầm đèn lồng đi dọc phố hẹp |
| **12** | **Pillar #4** (`systems-pack.js`) | *Inside Tokyo's Impossible Rail Hub: How 3.5 Million Commuters Never Collide* | Planned | ~70% (`buildUrbanBlock` station, `buildBridgeCrossing` truss, `buildMiniVehicle3D` tram, `buildFlowArrows3D`) | Nút giao đường sắt 3 tầng, ghi chuyển ray tự động, đồng bộ nhịp tàu giãn cách 90 giây & dòng hành khách 3D phân luồng không giao cắt |

---

## Season 2 (Episodes 13 – 24)

| Ep # | Trụ cột & Pack | Tiêu đề Dự kiến (SEO + Hook) | Trạng thái | Tái sử dụng từ Pack | Hero Mechanics & Thiết kế Riêng của Tập (`scene.js`) |
|---|---|---|---|---|---|
| **13** | **Pillar #1** (`medieval-pack.js`) | *How the Knights Hospitaller Built Rhodes — A Harbor Fortress Built to Stop Cannons* | Planned | ~65% (`buildCitadelTower`, `buildCurtainWall`, `buildSiegeTent`, `buildSoldier3D`) | Pháo đài bến cảng hình bán nguyệt, dây xích chặn tàu chiến, tháp pháo dày chống đạn đá & cầu tàu phòng thủ biển |
| **14** | **Pillar #4** (`systems-pack.js`) | *How an Automated Container Port Moves 10,000 Boxes Before Dawn* **(Rotterdam Model)** | Planned | ~75% (`buildGantryCrane`, `buildUrbanBlock` warehouse, `buildMiniVehicle3D` truck/barge, `buildFlowArrows3D`) | Chuỗi cần trục giàn đồng bộ (trolley + hoist), xếp dỡ container nhiều màu theo mã hàng, xe AGV tự hành và luồng chuyển sang sà lan/tàu hỏa |
| **15** | **Pillar #1** (`medieval-pack.js`) | *The Siege of Stirling Castle & the Giant Trebuchet Called "Warwolf"* | Planned | ~80% (`buildGreatKeepAndBellTower`, `buildCurtainWall`, `buildTrebuchet`, `buildSiegeTent`) | Siêu máy bắn đá Warwolf dựng lắp từng khung gỗ lớn qua nhiều chương, đối trọng khổng lồ đánh sập tháp cổng đá vôi |
| **16** | **Pillar #4** (`systems-pack.js`) | *How Medieval Watermills Powered an Entire Industrial Revolution* | Planned | ~75% (`buildWaterwheelMill`, `buildCanalLockGate`, `buildUrbanBlock`, `buildFlowArrows3D`) + `medieval-pack` granary | Đập tràn (*weir*) dâng cột áp vào máng gỗ (*mill race*), trục cam nâng hạ búa rèn, nghiền bột & ép giấy bằng sức nước |
| **17** | **Pillar #1** (`medieval-pack.js`) | *The Bridges of Medieval Florence & Venice: Living Shops Suspended Over Rivers* | Planned | ~70% (`buildMedievalCottage`, `buildMarketStall`, `buildArtisanWorkshop`, `buildVillager3D`) | Cầu đá đa nhịp gánh 2 dãy nhà gỗ treo nhô ra mặt sông, sà lan tiếp tế cập mố cầu & hệ thống tránh lũ của Ponte Vecchio |
| **18** | **Pillar #4** (`systems-pack.js`) | *How Ancient Rome Flushed a City of One Million People* **(Cloaca Maxima & Baths)** | Planned | ~70% (`buildAqueductArch`, `buildUrbanBlock`, `buildCanalLockGate`, `buildFlowArrows3D`) | Hệ thống 2 tầng: nước sạch từ cầu dẫn trên cao đổ xuống đài phun công cộng → rửa trôi cống ngầm vòm đá ra sông Tiber |
| **19** | **Pillar #1** (`medieval-pack.js`) | *How a Medieval Monastery Ran Like a Self-Sustaining City* | Planned | ~75% (`buildCurtainWall`, `buildGranaryMill`, `buildArtisanWorkshop`, `buildGreatKeepAndBellTower`) | Hành lang tu viện khép kín (*cloister*), vườn thảo dược phân ô, xưởng nấu bia, thư phòng chép tay & kênh dẫn nước rửa sân |
| **20** | **Pillar #4** (`systems-pack.js`) | *How London Rebuilt Its Streets & Water Grid After the Great Fire of 1666* | Planned | ~75% (`buildUrbanBlock` rowhouse, `buildWaterwheelMill`, `buildBridgeCrossing`, `buildFlowArrows3D`) | So sánh trước/sau: ngõ gỗ chồng tầng bắt lửa vs phố gạch có tường chống cháy, ống dẫn nước bằng thân cây khoét rỗng & xe bơm tay |
| **21** | **Pillar #1** (`medieval-pack.js`) | *How Gunpowder Ended the Age of Castles — And Gave Birth to the Star Fortress* | Planned | ~75% (`buildCurtainWall`, `buildCitadelTower`, `buildTrebuchet`, `buildSoldier3D`) | Chuyển đổi hình học tường cao mỏng → tường thấp vát nghiêng hình sao (*trace italienne*) triệt tiêu góc chết & hỏa lực chéo |
| **22** | **Pillar #4** (`systems-pack.js`) | *How Angkor Wat's Hydraulic City Fed 750,000 People During Monsoons & Droughts* | Planned | ~70% (`buildCanalLockGate`, `buildBridgeCrossing`, `buildFlowArrows3D`, `buildEngineer3D`) | Mạng lưới hồ chứa *baray* khổng lồ, đập tràn điều tiết lũ mùa mưa gió mùa & kênh tưới phân nhánh giữ mực nước ngầm chống lún |
| **23** | **Pillar #1** (`medieval-pack.js`) | *The Sunken City of Dunwich: How a Medieval Port Was Swallowed by the North Sea* | Planned | ~70% (`buildMedievalCottage`, `buildMarketStall`, `buildGreatKeepAndBellTower`, `buildVillager3D`) | Vách đá trầm tích sạt lở từng lớp theo chu kỳ bão biển qua nhiều thập kỷ, bến cảng gỗ ngập dần & tháp chuông cuối cùng đổ xuống sóng |
| **24** | **Pillar #4** (`systems-pack.js`) | *How a Bascule Drawbridge & Tidal Barrier Protect a Modern Harbor City* | Planned | ~80% (`buildBridgeCrossing` bascule/truss, `buildCanalLockGate`, `buildGantryCrane`, `buildMiniVehicle3D`) | Phối hợp đa hệ: cổng đập dâng triều khổng lồ khép lại khi bão tới, cầu cất đối trọng nâng mở cho tàu hàng lướt qua & đèn tín hiệu giao thông |

---

## Chiến lược Xuất bản & Phễu Subscriber (Publishing Funnel)

1. **Nhịp xuất bản luân phiên (Weekly / Bi-weekly Alternating):**
   - Tuần chẵn phát sóng **Pillar #4 (Systems)** → thu hút tệp tò mò kỹ thuật, quy hoạch đô thị (*"How It Works"*).
   - Tuần lẻ phát sóng **Pillar #1 (History & Sieges)** → giữ chân khán giả kể chuyện lịch sử, kiến trúc cổ & mẹo chiến thuật (*"Forgotten Worlds"*).
   - Điểm chung gắn kết toàn kênh: **một ngôn ngữ sa bàn giấy thủ công 3D thống nhất** (tilt-shift macro, ánh sáng ngày/hoàng hôn/đêm, nhạc felt-piano).
2. **Phễu 2 Shorts / Tập (`9:16` Vertical Funnel):**
   - Mỗi tập luôn render kèm `short01` (giải phẫu cơ chế lõi ở `ch03`) và `short02` (cao trào/bước ngoặt ở `ch07`) từ chính `scene.js` đó qua `--shorts`.
   - Đăng rải 24–48 giờ sau video dài và gắn **Related Video** trỏ thẳng về bản 16:9 chính để chuyển đổi người xem Shorts thành người xem dài hạn (watch-time & mid-roll RPM).
