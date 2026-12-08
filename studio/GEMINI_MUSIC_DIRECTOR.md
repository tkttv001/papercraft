# Gemini Music Director — Kiến trúc Âm nhạc AI (Lyria 3.5) cho Folded Systems

Tài liệu hướng dẫn thiết kế, lập kế hoạch, tạo nhạc nền tự động qua Gemini Web (`Tạo nhạc` / Lyria 3.5) và chuẩn hóa bed audio bằng FFmpeg cho toàn bộ các tập phim **Folded Systems** (`studio/scripts/build_music.py` ↔ `tools/gemini_music.py` ↔ `studio/scripts/assemble_episode.py`).

---

## 1. Triết lý Âm học: Voiceover Background Bed vs. Bài hát Độc lập

Nhạc nền phục vụ thuyết minh tài liệu (`Voiceover Underscore`) phải tuân thủ những nguyên tắc âm học hoàn toàn khác với nhạc trailer hay bài hát độc lập:

- **Khoảng thở tần số giọng đọc (`250 Hz – 4 kHz`, vùng lõi `300 Hz – 3.5 kHz`)**: Giọng đọc tài liệu nằm gọn ở dải trung. Nhạc nền **bắt buộc** giữ dải trung thoáng sạch (tránh kèn đồng gắt, sáo chói hoặc guitar điện dày đặc), nhường chỗ cho giọng kể, trong khi giữ nền trầm ấm (`60–200 Hz`) và độ thoáng cao nhẹ (`5–12 kHz`).
- **Tối đa 1–2 nhạc cụ chủ đạo (Zero Clutter)**: Tuyệt đối không nhồi 5–10 nhạc cụ cùng lúc. Mỗi tập chỉ chọn **1–2 nhạc cụ chủ đạo đối thoại** (hoặc **Solo Centerpiece** cho khúc nội tâm/kết thúc) trên nền đệm dây trầm nhẹ.
- **0–5s Opening Hook ngay phách 1**: 5 giây đầu quyết định tỷ lệ giữ chân người xem. Track phải vào motif đặc trưng ngay phách 1 (`beat 1`) theo đúng thể loại rồi hạ êm thành nền kể chuyện — **cấm** fade-in lờ đờ 10 giây hay mở đầu im lặng.
- **Hồ cung cảm xúc đa chương (Anti-Monotony)**: Nhịp độ và màu sắc phải chuyển biến rõ rệt theo câu chuyện (`64–76 BPM` trầm lắng ở phần mở/giải thích/kết → `82–96 BPM` dâng cao trào ở khủng hoảng và bùng nổ).
- **Phối âm 3 lớp ở `-16 LUFS`**: `capture.py` trộn **Paper Foley** dưới **Gemini Music Bed** (kém đỉnh nhạc `18 dB`), sau đó `assemble_episode.py` dùng `sidechaincompress` nén nhạc + Foley dưới **Voiceover** và chuẩn hóa tổng thể đạt `-16 LUFS`.

---

## 2. Ngữ pháp Prompt 6 Lớp (6-Layer Prompt Grammar)

Mọi prompt sinh bởi `studio/scripts/build_music.py` đều viết bằng **tiếng Anh thuần âm học**, giữ độ dài tối ưu **~320–450 ký tự** (ngưỡng Fail-Fast tối thiểu `>= 30` ký tự; giữ gọn `< 520` ký tự sau tiền tố để Lyria 3.5 không bị cắt xén nội dung):

1. **Lớp 1 — Tempo & Tính chất Underscore**: Nhịp BPM cụ thể và bản sắc thời đại/khu vực (ví dụ: `72 BPM Classical Mediterranean antiquity underscore.`).
2. **Lớp 2 — Immediate Beat-1 Opening Hook (0–5s)**: Motif bắt tai ngay phách 1 gắn liền nhạc cụ chủ đạo và kỹ thuật mở đầu đặc thù theo thể loại.
3. **Lớp 3 — Transition Cue**: Cách nhả nhịp mượt xuống nền kể chuyện thoáng giọng đọc.
4. **Lớp 4 — Dynamic Arc & Nhạc cụ Chủ đạo (1–2 nhạc cụ)**: Mô tả đường cong cảm xúc theo vai trò hồi (`opening_hook`, `curious_explainer`, `rising_conflict`, `dramatic_climax`, `reflective_outro`).
5. **Lớp 5 — Tầng đệm & Không gian Âm học (`Atmosphere Space`)**: Đệm trầm tối giản (`warm sustained low string pads`, `sub-bass pulse`) trong không gian phù hợp bối cảnh tập phim.
6. **Lớp 6 — Hậu tố Khoét Dải Trung Bắt buộc (Mandatory Suffix)**:
   ```text
   scooped mid-frequencies for crystal-clear vocal headroom, pure instrumental score, no vocals.
   ```

### Ma trận 0–5s Opening Hook theo Thể loại

| Thể loại | Kỹ thuật Mở Phách 1 (`0–5s`) | Chuyển sang Nền (`5s+`) |
|---|---|---|
| **Nhạc điện ảnh** | Crisp staccato low-string burst + resonant downbeat | Easing smoothly into warm sustained low pads |
| **Cổ điển** | Decisive muted piano strike + delicate chamber string ostinato | Opening into a spacious chamber bed |
| **Ambient** | Ethereal reverse swell → deep sub drone + shimmer chime | Dissolving into an expansive transparent cushion |
| **Lo-fi** | Warm vinyl texture drop + mellow electric piano chord | Flowing gently into an understated mellow groove |
| **Acoustic** | Expressive fingerstyle motif + crisp organic attack | Settling into a gentle arpeggio cushion |
| **Điện tử** | Clean analog synth pluck + subtle rising filter pulse | Gliding into a steady non-intrusive pulse |
| **Nhạc dân gian / Tuỳ chỉnh** | Expressive solo traditional phrase + muted frame-drum hit | Settling into warm sustained low string pads |
| **Jazz và Blues** | Walking upright bass riff + soft brushed percussion | Easing into a laid-back understated groove |

### Quy tắc Khử Từ khóa Chính sách (Zero Lyria Policy Refusal)
Tuyệt đối **không** đưa vào prompt:
- Từ bạo lực/chiến tranh: `war`, `battle`, `blood`, `kill`, `murder`, `slaughter`, `execution`, `torture`, `tyrant`, `weapons`, `siege`, `clash`, `combat`.
- Từ gây nghẽn âm học: `thundering war drums`, `pounding war drums`, `blazing brass fanfares`, `furious staccato strings`, `aggressive brass braams`, `chaotic ensemble`, `abrasive distortion`.
- Ký hiệu hợp âm kỹ thuật (`Am - F - C - G`), nhãn cue-sheet (`0-5s:`, `Cue Sheet`), chú thích trong ngoặc hoặc tóm tắt cốt truyện/lời thoại.

---

## 3. Chính xác 17 Thể loại `VALID_GEMINI_MUSIC_GENRES`

Danh sách cố định 17 chuỗi khớp nguyên văn với dropdown của Gemini Music Tool (chú ý chính tả **`"Tuỳ chỉnh"`**):

| # | Chuỗi chuẩn (`genre`) | Phù hợp Voiceover | Khuyến nghị Sử dụng trong Folded Systems |
|---:|---|---|---|
| 1 | `"Ambient"` | ⭐⭐⭐⭐⭐ | Chương kết (`reflective_outro`), công trình ngầm quy mô lớn (`Tokyo Flood Cathedral`), không gian tĩnh. |
| 2 | `"Lo-fi"` | ⭐⭐⭐⭐⭐ | Hệ thống vận hành hiện đại, cảng tự động, chu trình nước đô thị, nhịp giải thích đều. |
| 3 | `"Cổ điển"` | ⭐⭐⭐⭐⭐ | Công trình La Mã, thủy lợi Hà Lan, Venice, London/Paris lịch sử, Bắc Âu thính phòng. |
| 4 | `"Acoustic"` | ⭐⭐⭐⭐⭐ | Quy hoạch đô thị nhân văn (`Barcelona Superblocks`, `Amsterdam Bike Grid`), nhịp mộc ấm. |
| 5 | `"Tuỳ chỉnh"` | ⭐⭐⭐⭐⭐ | Nhạc cụ bản địa đặc thù (`Persian Qanat` với Oud/Ney, `Angkor Hydraulic` với sáo trúc/đàn gảy). |
| 6 | `"Nhạc điện ảnh"` | ⭐⭐⭐⭐ | Cao trào (`dramatic_climax`), khủng hoảng (`rainDusk`), đại công trình (`Panama Canal`, `Alpine Tunnel`, `Bridges`). |
| 7 | `"Điện tử"` | ⭐⭐⭐⭐ | Hệ thống công nghệ chính xác cao (`Tokyo Rail Hub`, `Power Grid Balancing`, analog synth tối giản). |
| 8 | `"Nhạc dân gian"` | ⭐⭐⭐⭐ | Xưởng thủ công tiền công nghiệp hoặc bối cảnh dân gian (khi `script.json` chỉ định riêng). |
| 9 | `"Jazz và Blues"` | ⭐⭐⭐ | Bối cảnh đô thị cổ điển / điều tra nhẹ nhàng nếu cấu hình riêng. |
| 10 | `"Đồng quê"` | ⭐⭐⭐ | Hành trình đồng nội mộc mạc (nếu cấu hình riêng). |
| 11 | `"Latinh"` | ⭐⭐ | Chỉ dùng khi `script.json` chỉ định cho vùng văn hóa Mỹ Latinh tối giản. |
| 12 | `"Afrobeat"` | ⭐⭐ | Chỉ dùng khi `script.json` chỉ định theo bối cảnh địa phương. |
| 13 | `"Reggae"` | ⭐⭐ | Chỉ dùng khi `script.json` chỉ định riêng. |
| 14 | `"Rock"` | ❌ (Cấm auto BGM) | Dải mid dày, gắt — **không bao giờ** tự chọn cho voiceover bed. |
| 15 | `"Pop"` | ❌ (Cấm auto BGM) | Nhịp dày, cạnh tranh giọng đọc — **không** tự chọn cho voiceover bed. |
| 16 | `"Hip Hop và Rap"` | ❌ (Cấm auto BGM) | Tiết tấu nặng dải trung — **không** tự chọn cho voiceover bed. |
| 17 | `"Nhạc K-pop"` | ❌ (Cấm auto BGM) | Quá dày và dồn dập — **không** tự chọn cho voiceover bed. |

---

## 4. Sonic Soul theo 4 Series & Các Chủ đề Folded Systems

Hàm `resolve_sonic_soul(script_spec, schedule_entry=None)` tự động kết hợp slug tập, `series_id`, `title`, `hero_mechanics` từ `studio/schedule.json` và nội dung chương để ánh xạ đúng bản sắc âm thanh:

| Series / Chủ đề | Tập tiêu biểu | Nhạc cụ Chủ đạo (1–2) | Thể loại Chính → Cao trào → Kết | Dải BPM | Không gian Âm học |
|---|---|---|---|---|---|
| **La Mã & Địa Trung Hải** | `s1e01-roman-aqueduct` | `Solo Cello & Classical Nylon Guitar` | `Cổ điển` → `Nhạc điện ảnh` → `Ambient` | `68 → 92` | Sunlit Mediterranean limestone colonnade |
| **Kênh đào Nhiệt đới** | `s1e02-panama-canal` | `Warm Acoustic Marimba & Solo Cello` | `Nhạc điện ảnh` → `Nhạc điện ảnh` → `Ambient` | `72 → 94` | Humid tropical canal lock chamber |
| **Thủy lợi & Đê biển Hà Lan** | `s1e03-dutch-polders` | `Muted Grand Piano & Chamber Cello` | `Cổ điển` → `Nhạc điện ảnh` → `Ambient` | `66 → 90` | Windswept North Sea coastal dike |
| **Đầm phá Venice** | `s1e04-venice-lagoon` | `Chamber Solo Violin & Acoustic Harp` | `Cổ điển` → `Nhạc điện ảnh` → `Ambient` | `66 → 88` | Shimmering Adriatic stone colonnade |
| **Kênh ngầm Sa mạc Ba Tư** | `s1e05-persian-qanat` | `Persian Oud & Ney Reed Flute` | `Tuỳ chỉnh` → `Tuỳ chỉnh` → `Ambient` | `66 → 86` | Starlit desert oasis courtyard |
| **Thủy lợi Gió mùa Angkor** | `s1e06-angkor-hydraulic` | `Solo Bamboo Flute & Plucked Zither` | `Tuỳ chỉnh` → `Nhạc điện ảnh` → `Ambient` | `66 → 88` | Vast sandstone temple reservoir |
| **Đường sắt & Siêu đô thị Tokyo** | `s2e01-tokyo-rail-hub` | `Minimalist Grand Piano & Clean Analog Synth` | `Điện tử` → `Điện tử` → `Ambient` | `74 → 96` | Crystalline Tokyo transit concourse |
| **Đại sảnh Chống ngập Tokyo** | `s3e06-tokyo-flood-cathedral` | `Minimalist Grand Piano & Deep Solo Cello` | `Ambient` → `Nhạc điện ảnh` → `Ambient` | `64 → 90` | Colossal concrete subterranean hall |
| **Cảng Tự động Rotterdam / Sân bay Atlanta** | `s2e02-rotterdam-port`, `s2e06-atlanta-mega-airport` | `Clean Marimba Mallet & Electric Piano` | `Lo-fi` → `Điện tử` → `Ambient` | `74 → 92` | Vast twilight harbor logistics terminal |
| **Nút giao Cao tốc Liên bang Mỹ** | `s2e03-us-interstate-interchange` | `Warm Electric Piano & Clean Acoustic Guitar` | `Lo-fi` → `Điện tử` → `Ambient` | `74 → 94` | Sunlit elevated American highway overpass |
| **Hầm xuyên núi Alps** | `s2e04-alpine-base-tunnel` | `Solo Cello & Grand Piano` | `Nhạc điện ảnh` → `Nhạc điện ảnh` → `Ambient` | `68 → 92` | Deep granite Alpine mountain bore |
| **Đô thị Nhân văn Châu Âu** | `s3e01-barcelona-superblocks`, `s3e02-amsterdam-bike-grid` | `Fingerpicked Acoustic Guitar & Warm Upright Bass` | `Acoustic` → `Lo-fi` → `Ambient` | `72 → 88` | Sunlit European tree-lined civic plaza |
| **Đô thị Lịch sử London / Paris** | `s2e05-london-underground`, `s3e05-paris-haussmann-underground` | `Muted Grand Piano & Chamber Cello` | `Cổ điển` → `Nhạc điện ảnh` → `Ambient` | `68 → 90` | Vaulted European stone gallery |
| **Đại công trình Đô thị Mỹ (Chicago / Boston)** | `s3e03-chicago-river-reversal`, `s3e04-boston-big-dig` | `Muted Grand Piano & Acoustic Upright Bass` | `Cổ điển` → `Nhạc điện ảnh` → `Ambient` | `70 → 92` | Vaulted brick and steel metropolitan cavern |
| **Đập Thủy điện Hoover Dam** | `s4e01-hoover-dam-hydro` | `Resonant Solo Cello & Warm Acoustic Guitar` | `Nhạc điện ảnh` → `Nhạc điện ảnh` → `Ambient` | `68 → 94` | Vast sunlit desert canyon concrete dam |
| **Máy ẩn & Hạ tầng Hiện đại (Mỹ / Âu)** | `s4e02`–`s4e06` (Lưới điện Mỹ–Âu, Cầu Golden Gate, Sưởi Bắc Âu, Nhà chọc trời, Hệ thống nước NYC) | Chuyên biệt theo từng tập (`Analog Synth & Piano`, `Solo Violin & Piano`, `Nordic Felt Piano & Cello`, `Grand Piano & Deep Cello`, `Marimba & Felt Piano`) | `Điện tử` / `Nhạc điện ảnh` / `Cổ điển` / `Lo-fi` → `Ambient` | `64 → 96` | Riêng từng công trình |

### Hồ cung 5 Vai trò Chương (`actRole`)

1. **`opening_hook`** (`ch01`): Mở ngay beat 1, gợi mở quy mô và câu hỏi vật lý (`70–76 BPM`).
2. **`curious_explainer`** (`ch02`, `ch03`): Nhịp sáng rõ, trong trẻo phục vụ giải phẫu cơ chế 3D (`64–76 BPM`).
3. **`rising_conflict`** (`ch04`, `ch05`, `ch06`): Tăng áp lực tải trọng (`golden` → `rainDusk` ở `80–88 BPM`), rồi hạ xuống solo nội tâm/bí ẩn ở `night` (`70–76 BPM`) tạo tương phản trước cao trào.
4. **`dramatic_climax`** (`ch07`): Bùng nổ động năng bình minh (`sunrise`, `86–96 BPM`), sóng dây rộng và điểm nhấn cao trào.
5. **`reflective_outro`** (`ch08`): Lắng đọng di sản bằng `"Ambient"` (`64–70 BPM`) nhường trọn giọng đọc và câu dẫn sang tập kế tiếp.

---

## 5. Hai Chế độ Lập kế hoạch: `per-chapter` vs. `act-4`

| Tiêu chí | `per-chapter` (Mặc định) | `act-4` (Tiết kiệm Quota Lyria) |
|---|---|---|
| **Số lượt sinh Gemini Lyria** | **10 tracks** (`ch01`..`ch08` Standard + `short01`, `short02` Short) | **6 tracks** (`act1_open`..`act4_climax` Standard ~175s + `short01`, `short02` Short) |
| **Ánh xạ chương** | 1-1: mỗi chương có track riêng tối ưu theo mood/tiết tấu | `act1_open` → `ch01, ch02`<br>`act2_anatomy` → `ch03, ch04`<br>`act3_crisis` → `ch05, ch06`<br>`act4_climax` → `ch07, ch08` |
| **Điểm khởi đầu bed WAV** | Mọi clip giữ `0.0s` (`preserve_intro_hook=True`) | Chương đầu mỗi act (`ch01, ch03, ch05, ch07`) giữ `0.0s`; chương sau tiếp nối offset tự nhiên từ track ~175s |
| **Số file bed đầu ra** | Đủ 10 file `music/<clip_id>_bed.wav` | Vẫn xuất đủ 10 file `music/<clip_id>_bed.wav` cho `assemble_episode.py` |
| **Khi nào dùng** | Tập flagship cần độ chuyển biến chính xác từng chương | Sản xuất hàng loạt bảo toàn hạn mức tài khoản Google/Gemini |

---

## 6. Tùy biến trong `script.json` & Chuẩn hóa FFmpeg / Checkpoint

### Khối `music` tùy chọn trong `script.json`
```json
"music": {
  "provider": "gemini-lyria",
  "mode": "per-chapter",
  "sonic_soul": "Classical Mediterranean antiquity documentary score",
  "lead_instrument": "Solo Cello and Classical Nylon Guitar",
  "genre": "Cổ điển",
  "tracks": {
    "ch01": {
      "genre": "Cổ điển",
      "prompt": "72 BPM Mediterranean documentary underscore with solo cello beat-one motif, scooped mid-frequencies for crystal-clear vocal headroom, pure instrumental score, no vocals."
    }
  }
}
```
- **Fail-Fast Validation**: `build_music.py` kiểm tra nghiêm ngặt ngay lúc nạp: `genre` bắt buộc thuộc đúng 1 trong 17 `VALID_GEMINI_MUSIC_GENRES` và mọi `prompt` trong `music.tracks` phải có `len(prompt.strip()) >= 30`.

### Chuẩn hóa Bed Audio (`prepare_clip_music_bed`) & Checkpoint SHA-256
1. **Checkpoint Manifest (`<episode-dir>/music/music_manifest.json`)**:
   - Tính `checkpoint_key = sha256(episode + clip_id + prompt + genre + duration_tier)`.
   - Tái sử dụng nguyên vẹn các file raw hợp lệ (`>= 10 KB`, `ffprobe duration > 0`, `RMS >= 1e-4`), chỉ sinh lại những track thiếu, đổi prompt/genre/tier hoặc khi truyền `--force`.
2. **Chuẩn hóa từng clip (`music/<clip_id>_bed.wav`)**:
   - Định dạng chuẩn `48000 Hz`, stereo (`2 ch`), `pcm_s16le`.
   - Bảo toàn `0.0s` intro hook mặc định (`preserve_intro_hook=True`).
   - Nếu nguồn ngắn hơn `target_duration_s` (ví dụ Short ~30s cho video 40s): tự động lặp mượt bằng `acrossfade=d=2.5:c1=tri:c2=tri`.
   - Cắt đúng `target_duration_s`, hạ đuôi mượt `afade=t=out` dài `1.8s`, và lọc EQ khoét nhẹ vùng giọng đọc:
     ```text
     highpass=f=35,equalizer=f=2200:t=q:w=0.9:g=-2.5
     ```
   - Fail-fast tức thì nếu `ffmpeg` lỗi, lệch thời lượng (`> 0.15s`), hoặc audio câm (`RMS < 1e-4`).

---

## 7. Hướng dẫn Sử dụng CLI

> Lưu ý trên Windows PowerShell 5.1: chạy từ `d:\papercraft`, không dùng `&&` hay `||` (dùng `;`).

```powershell
# 1. Xem trước kế hoạch Sonic Soul & Prompt (không mở trình duyệt)
python studio/scripts/build_music.py --episode-dir studio/episodes/s1e01-roman-aqueduct --plan-only
python studio/scripts/build_music.py --episode-dir studio/episodes/s1e01-roman-aqueduct --plan-only --mode act-4 --json

# 2. Sinh nhạc Gemini Lyria song song (3 tab, giãn cách 15s) + tạo toàn bộ *_bed.wav
python studio/scripts/build_music.py --episode-dir studio/episodes/s1e01-roman-aqueduct --mode per-chapter --concurrency 3 --stagger 15 --profile life --port 9225

# 3. Sinh lại một số chương cụ thể hoặc bỏ qua checkpoint cũ
python studio/scripts/build_music.py --episode-dir studio/episodes/s1e01-roman-aqueduct --chapters ch05 ch07 --force

# 4. Lắp ráp video dùng Gemini BGM (chế độ auto tự nhận diện music_manifest.json, hoặc ép --music-source gemini)
python studio/scripts/assemble_episode.py --episode-dir studio/episodes/s1e01-roman-aqueduct --music-source auto --workers 2 --shorts
```
