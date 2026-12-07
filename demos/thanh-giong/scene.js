/*
BRIEF      Truyền thuyết Thánh Gióng (Phù Đổng Thiên Vương) — phim pop-up papercraft 3D dài 30 giây (4 hồi liền mạch:
           Làng Phù Đổng -> Lò rèn Ngựa Sắt -> Rừng tre đằng ngà phá giặc Ân -> Núi Sóc Sơn cởi giáp bay về trời).
           Không bầu trời/chân trời, không HTML HUD/chữ nổi, không khối địa hình đặc, không copy countryside.js.
SUBJECT    Kỳ tích hóa thân và chiến đấu của Thánh Gióng trong thế giới giấy thủ công Đông Hồ – Việt cổ; điểm nhìn tập trung
           vào nhân vật Gióng, Ngựa Sắt phun lửa, bụi tre đằng ngà vàng óng và dãy núi Sóc Sơn 5 tầng.
STOCK      Cardstock dày mờ tông giấy điệp ấm (#f5ecd9), độ dày 0.08 (nhân vật 0.05), sợi giấy mịn P.felt(0.8-1.0).
PALETTE    #dfd3b4 (nền giấy điệp), #c6ba92 (loang rêu đất), #efe2c2 (đường làng), #548e86 (ao sen), #b83a28 (sơn son),
           #c46236 (đất nung), #d8b468 (mái rơm), #5c7d4b (tre xanh), #deb24a (tre đằng ngà), #44505e (sắt rèn),
           #e0ad42 (vàng đồng), #322014 (mực nâu gỗ), #935728 (bóng ngày), #5e427c (bóng chiều lửa).
LIGHT      day (#ffdfb5 3.0, -0.78/0.96/0.55, fill #f0dcc4 0.78, leak #935728) -> golden (#ffc98a 3.3, leak #874b30) ->
           dusk (#ffaa7c 3.1, fill #6c5f9e 1.25, leak #5e427c, lamp 6.5) -> sunrise (#ffd59c 3.35, leak #8f542c).
LENS       fov 26, pitch 40.5-48.5 deg, focusBand 0.35-0.40, ramp 0.28, maxBlur 15-17 px@1080, bụi tre/đá mờ ở mép dưới.
FORMAT     1920x1080 (16:9), 30 fps, 30.0 s (900 frames), H.264 BT.709 + AAC 48 kHz (-16 LUFS).
GROUND     Tấm giấy điệp 162x128 đơn vị (x -78..84, z -76..52) in đường làng uốn khúc, ruộng lúa, ao sen, sân than lò rèn,
           bãi chiến trận cát sỏi và sân đá bậc thang Sóc Sơn.
LAYOUT     4 khu vực kết nối mượt trên một bản đồ: Làng Phù Đổng (-28, 12), Lò rèn (-24, -24), Chiến trận (10..44, 14..-2),
           Núi Sóc Sơn (28, -32); mật độ cụm 4-7 mảnh khác loại, hành lang nhìn thấp trước chủ thể.
MOTION     Hồi I mở từ phẳng theo thứ tự gần-xa (0.08..1.25 s); Hồi II-IV dựng sẵn; hoạt cảnh thuần hàm t + H.cue/H.fold;
           camera 4 cú máy đã kiểm checkContinuity() với cuts [7.5, 15.0, 22.5].
LIFE       Lá tre rơi, tàn lửa lò rèn (motes), bướm vàng quanh ao sen, khói bếp & khói hương (puffs), đàn hạc giấy (flock),
           vịt bơi (float), pháo giấy & tia lửa (bursts), bóng mây trôi (cloudShadows).
TYPES      crossCard (tre, đa, thông, chuối), boxFold (nhà tranh, lò rèn), platform (cổng làng vòm, lễ đài Sóc Sơn),
           prismFold (lều chiến Ân), fanCard (quân Ân), layeredCard/stack (núi Sóc Sơn 5 tầng, mây Đông Hồ), T-card 3D (nhân vật, ngựa).
SOUND      Nhạc ngũ cung 96 BPM (score.js) + foley giấy FLAP_PRESETS.warm (-18 dB dưới đỉnh nhạc).
BANNED     Không có chữ HUD, không lộ mép giấy/trời, không thẻ xuyên cắt (cardClips=0), không cây/nhà châu Âu, không scale-pop.
QA         test, key, 7 ảnh tĩnh các hồi (s1-rise, s1-grow, s2-forge, s3-bamboo, s3-charge, s4-ascend, s4-finale), MP4 1080p.
*/

import * as P2 from 'papercraft/lib/paperkit-2d.js';
import { cardClips, fanCard } from 'papercraft/lib/paperkit-3d.js';
import { polarCameraPos, checkContinuity, smootherstep } from 'papercraft/lib/paper-motion.js';
import { createLife } from 'papercraft/lib/paper-life.js';
import { renderScoreOffline } from 'papercraft/lib/paper-music.js';
import { createHarness, MOODS } from 'papercraft/templates/popup-3d/harness.js';
import { SCORE } from './score.js';
import {
  PALETTE,
  makeBambooSpec,
  makeBanyanSpec,
  makePineSocSonSpec,
  makeBananaSpec,
  makeMoundFoliageSpec,
  makeMossRockSpec,
  buildSocSonMountainStack,
  buildDongHoCloud,
  buildVietThatchHouse,
  buildVillageGate,
  buildRoyalForge,
  buildAnCampTent,
  buildSocSonDais,
  makeAnWarriorSpec,
  props,
  buildVillager3D,
  buildGiantGiong3D,
  buildIronHorse3D,
  buildEnvoy3D,
  buildArmorRelic3D,
} from './pieces.js';

const { THREE } = window.__pcTmp || {}; // unused guard; H.THREE is used everywhere
void THREE;

const CUSTOM_MOODS = {
  ...MOODS,
  golden: {
    key: '#ffc98a', ki: 3.3, dir: [-0.84, 0.54, 0.50],
    fill: '#b4bad6', fi: 0.78,
    sky: '#ffe6c4', skyG: '#867468', si: 0.40,
    leak: '#874b30', glow: 0.72, lamp: 2.2,
    post: {
      exposure: 0.87, tint: [1.02, 0.99, 0.98], saturation: 0.98,
      haze: '#e2b580', hazeStart: 32, hazeEnd: 92, hazeAmount: 0.30,
    },
  },
  dusk: {
    key: '#ffaa7c', ki: 3.2, dir: [-0.85, 0.48, 0.50],
    fill: '#8b7cb8', fi: 1.4,
    sky: '#b5a4d6', skyG: '#6d5c8c', si: 1.1,
    leak: '#745494', glow: 1.15, lamp: 5.4,
    post: {
      exposure: 0.97, tint: [1.02, 0.98, 1.0], saturation: 0.95,
      haze: '#b07a88', hazeStart: 26, hazeEnd: 88, hazeAmount: 0.30,
      vignette: 0.03, vignetteColor: '#1b142c', shadowTint: '#231e44',
    },
  },
  sunrise: {
    key: '#ffd59c', ki: 3.35, dir: [-0.80, 0.68, 0.54],
    fill: '#e8d0c4', fi: 0.84,
    sky: '#fff0d2', skyG: '#a89274', si: 0.46,
    leak: '#8f542c', glow: 0.45, lamp: 1.0,
    post: {
      exposure: 0.86, tint: [1.03, 0.99, 0.97], saturation: 0.98,
      haze: '#e5c694', hazeStart: 34, hazeEnd: 98, hazeAmount: 0.28,
      vignette: 0.04, vignetteColor: '#2a170b', shadowTint: '#3a200c',
    },
  },
};

const H = createHarness({
  bounds: { x0: -78, x1: 84, z0: -76, z1: 52 },
  ground: PALETTE.ground,
  stock: PALETTE.stock,
  autoOpen: false,
  roam: true,
  crossTurn: 40,
  view: { pitch: 48, dist: 45, target: [-29, 1.5, 13], fov: 26 },
  testView: { dist: 34, target: [0, 2.0, -4] },
  light: {
    key: '#ffdfb5', keyIntensity: 3.0, keyDir: [-0.78, 0.96, 0.55],
    fill: '#f0dcc4', fillIntensity: 0.78,
    sky: '#fff2dc', ground: '#b09876', skyIntensity: 0.40,
    leak: '#935728', softness: 0.26, maxPenumbra: 1.3,
    distance: 110, shadowExtent: 54, mapSize: 4096,
  },
  lens: {
    focusBand: 0.36, ramp: 0.28, maxBlur: 16,
    greenDesat: 0.25, exposure: 0.82, contrast: 1.16, saturation: 0.96,
    haze: '#d9c79e', hazeStart: 36, hazeEnd: 96, hazeAmount: 0.28,
    aoTint: '#5a3214', shadowTint: '#3a200c',
  },
  moods: CUSTOM_MOODS,
});

const { flags, paper, THREE: T3 } = H;

// ---- Đường dẫn chủ đạo nối các vùng cảnh -------------------------------------------------------------------------
const villageRoad = P2.pathLine([
  [-48, 22], [-39, 17.5], [-33, 15], [-28, 12], [-22, 6.5], [-23, -8], [-24, -19],
], { step: 0.5 });

const battleRoad = P2.pathLine([
  [6, 17], [12, 13.2], [20, 9.8], [28, 6], [36, 2.2], [44, -2], [46, -12], [35, -23], [28, -28],
], { step: 0.5 });

const pondAt = { x: -40.5, z: 19.5, rx: 6.4, rz: 3.8 };
const pondPoly = (k = 1) => Array.from({ length: 36 }, (_, i) => {
  const a = (i / 36) * Math.PI * 2;
  const wob = 1 + 0.08 * Math.sin(a * 3 + 0.7) + 0.05 * Math.sin(a * 5);
  return [pondAt.x + Math.cos(a) * pondAt.rx * k * wob, pondAt.z + Math.sin(a) * pondAt.rz * k * wob];
});

// ---- 1. Tấm nền giấy điệp liên tục trên toàn bản đồ --------------------------------------------------------------
H.printGround(({ g, ppu, X, Z, rnd, washes, torn, bandOf, line, drifts, water }) => {
  washes([PALETTE.washA, PALETTE.washB, PALETTE.washA, PALETTE.paddy]);

  // Các ô ruộng lúa làng Phù Đổng & thảm cỏ vùng trận (mép xé giấy + đường luống lúa)
  const paddies = [
    [-46, 3, 13, 8, 0.22],
    [-14, 20, 12, 7.5, -0.25],
    [-10, -2, 11, 7, 0.15],
    [-25.5, 22.0, 12.5, 6.2, -0.10],
    [-36, -15, 11.5, 6.5, 0.18],
    [16, 17.5, 12.5, 6.5, -0.24],
    [35, 12.5, 13.0, 6.8, -0.22],
    [22, 2.5, 12.0, 6.2, 0.20],
    [40, -16, 12.0, 7.0, -0.18],
    [16, -24, 11.5, 6.5, 0.22],
  ];
  for (const [fx, fz, fw, fd, ang] of paddies) {
    const ca = Math.cos(ang), sa = Math.sin(ang);
    const poly = [[-fw / 2, -fd / 2], [fw / 2, -fd / 2], [fw / 2, fd / 2], [-fw / 2, fd / 2]]
      .map(([u, v]) => [fx + u * ca - v * sa, fz + u * sa + v * ca]);
    torn(poly, P2.rgba(PALETTE.paddy, 0.80));
    g.save();
    g.translate(X(fx), Z(fz));
    g.rotate(ang);
    g.strokeStyle = P2.rgba('#7f8b4b', 0.48);
    g.lineWidth = 0.20 * ppu;
    for (let y = -fd / 2 + 0.8; y < fd / 2 - 0.5; y += 0.90) {
      g.beginPath();
      g.moveTo((-fw / 2 + 0.7) * ppu, y * ppu);
      g.lineTo((fw / 2 - 0.7) * ppu, (y + 0.15) * ppu);
      g.stroke();
    }
    g.restore();
  }

  // Sân tro than & đá lát lò rèn Hoàng Gia (-24, -24) + mạch đá & than hồng
  const forgePad = Array.from({ length: 24 }, (_, i) => {
    const a = (i / 24) * Math.PI * 2;
    const rad = 12.2 + 1.2 * Math.sin(a * 4 + 0.4);
    return [-24 + Math.cos(a) * rad, -24 + Math.sin(a) * rad * 0.88];
  });
  torn(forgePad, P2.rgba('#9e8f7b', 0.82), 'rgba(248,238,216,0.5)');
  g.save();
  g.strokeStyle = P2.rgba('#574a3e', 0.36);
  g.lineWidth = 1.6;
  for (let r = 3.2; r <= 11.2; r += 2.2) {
    g.beginPath();
    g.ellipse(X(-24), Z(-24), r * ppu, r * 0.86 * ppu, 0, 0, Math.PI * 2);
    g.stroke();
  }
  g.restore();
  for (let k = 0; k < 48; k++) {
    const cx = -24 + (rnd() - 0.5) * 18;
    const cz = -24 + (rnd() - 0.5) * 14;
    g.fillStyle = k % 4 === 0 ? P2.rgba('#df6d2e', 0.62) : P2.rgba('#5c4e42', 0.52);
    g.beginPath();
    g.arc(X(cx), Z(cz), (0.09 + rnd() * 0.16) * ppu, 0, Math.PI * 2);
    g.fill();
  }

  // Sân gạch lát làng Phù Đổng (-27, 12) trước nhà Gióng
  torn([[-32.5, 8.2], [-21.5, 8.2], [-21.0, 14.8], [-33.0, 14.8]], P2.rgba('#dccba4', 0.78), 'rgba(248,240,224,0.55)');
  g.save();
  g.strokeStyle = P2.rgba('#8a6b48', 0.34);
  g.lineWidth = 1.3;
  for (let vy = 8.8; vy <= 14.4; vy += 1.1) {
    g.beginPath();
    g.moveTo(X(-32.2), Z(vy));
    g.lineTo(X(-21.4), Z(vy));
    g.stroke();
  }
  for (let vx = -31.8; vx <= -21.8; vx += 1.4) {
    g.beginPath();
    g.moveTo(X(vx), Z(8.4));
    g.lineTo(X(vx), Z(14.5));
    g.stroke();
  }
  g.restore();

  // Sân đá lát & bậc thềm lễ đài Sóc Sơn (28, -31)
  const socPad = Array.from({ length: 24 }, (_, i) => {
    const a = (i / 24) * Math.PI * 2;
    const rad = 12.4 + 0.9 * Math.sin(a * 5);
    return [28 + Math.cos(a) * rad, -31 + Math.sin(a) * rad * 0.85];
  });
  torn(socPad, P2.rgba('#c4b79a', 0.84), 'rgba(248,240,224,0.55)');
  g.save();
  g.strokeStyle = P2.rgba('#7f725c', 0.36);
  g.lineWidth = 1.4;
  for (let sy = -38; sy <= -22; sy += 1.4) {
    g.beginPath();
    g.moveTo(X(18), Z(sy));
    g.lineTo(X(38), Z(sy));
    g.stroke();
  }
  for (let sx = 19; sx <= 37; sx += 2.0) {
    g.beginPath();
    g.moveTo(X(sx), Z(-38));
    g.lineTo(X(sx), Z(-22));
    g.stroke();
  }
  g.restore();

  // Ao sen làng Phù Đổng + lá sen & hoa sen in phẳng trên mặt nước
  water(pondPoly(1), {
    colors: [PALETTE.pond, PALETTE.pondDeep],
    rim: '#ede2c5',
    foam: P2.rgba(PALETTE.foam, 0.65),
  });
  for (let k = 0; k < 10; k++) {
    const a = rnd() * Math.PI * 2;
    const rr = 0.28 + rnd() * 0.52;
    const lx = pondAt.x + Math.cos(a) * pondAt.rx * rr;
    const lz = pondAt.z + Math.sin(a) * pondAt.rz * rr;
    const rad = (0.36 + rnd() * 0.20) * ppu;
    g.fillStyle = '#5d8649';
    g.beginPath();
    g.moveTo(X(lx), Z(lz));
    g.arc(X(lx), Z(lz), rad, a, a + 5.5);
    g.closePath();
    g.fill();
    if (k % 3 === 0) {
      g.fillStyle = PALETTE.lotus;
      g.beginPath();
      g.arc(X(lx) + rad * 0.25, Z(lz) - rad * 0.2, rad * 0.34, 0, Math.PI * 2);
      g.fill();
    }
  }

  // Đường làng & đường chiến trận uốn cong (giấy xé sáng + viền cỏ đậm + sỏi lấm tấm)
  for (const road of [villageRoad, battleRoad]) {
    torn(bandOf(road.pts, 1.55), PALETTE.path, 'rgba(255,248,230,0.65)');
    line(road.pts, 0.95, P2.rgba('#faf0d8', 0.45));
    for (const [px, pz] of road.pts) {
      if (rnd() < 0.45) {
        const ox = px + (rnd() - 0.5) * 2.2;
        const oz = pz + (rnd() - 0.5) * 2.2;
        const rDot = (0.06 + rnd() * 0.06) * ppu;
        g.fillStyle = rnd() < 0.6 ? P2.rgba('#bfa87a', 0.55) : P2.rgba('#fff5e0', 0.65);
        g.beginPath();
        g.arc(X(ox), Z(oz), rDot, 0, Math.PI * 2);
        g.fill();
      }
    }
  }

  // Cụm cỏ vẽ & hoa dại tụ thành từng vệt tự nhiên trên mặt giấy
  drifts((x, y) => {
    if (rnd() < 0.78) {
      g.strokeStyle = P2.rgba(rnd() < 0.5 ? '#6d7e4a' : '#8d9b58', 0.7);
      g.lineWidth = 1.5;
      g.beginPath();
      g.moveTo(x, y);
      g.lineTo(x + (rnd() - 0.5) * 3.5, y - 5 - rnd() * 5);
      g.stroke();
    } else {
      g.fillStyle = rnd() < 0.5 ? '#f3e6c8' : PALETTE.marigold;
      for (let q = 0; q < 5; q++) {
        const ang = (q / 5) * Math.PI * 2;
        g.beginPath();
        g.arc(x + Math.cos(ang) * 2.2, y + Math.sin(ang) * 2.2, 1.7, 0, Math.PI * 2);
        g.fill();
      }
    }
  }, { n: 26000 });
}, { ppu: 20, seed: 28 });

// ---- 2. Nhánh ?test: duyệt chất liệu, đường cắt, bóng đổ & kiểm tra cardClips() ---------------------------------
if (flags.TEST) {
  const bSpec = makeBambooSpec(101, { ivory: false, height: 8.2 });
  const iSpec = makeBambooSpec(102, { ivory: true, height: 8.2 });
  const banSpec = makeBanyanSpec(103, { height: 9.0 });
  const t1 = H.popup(bSpec[0], bSpec[1], { x: -6.5, z: -6, cross: true, sway: 0.6 });
  const t2 = H.popup(iSpec[0], iSpec[1], { x: -2.0, z: -8, cross: true, sway: 0.6 });
  const t3 = H.popup(banSpec[0], banSpec[1], { x: 6.5, z: -9, cross: true, sway: 0.4 });
  const houseNode = buildVietThatchHouse({ paper, seed: 104 });
  const h1 = H.popup(null, null, { node: houseNode, height: 5.6, x: 1.8, z: -11, yaw: -0.22 });
  H.glowing(h1.group);

  const horseTest = buildIronHorse3D(paper, { withRider: true, withFire: true, scale: 1.3, seed: 105 });
  horseTest.userData.parts.fireGroup.visible = true;
  const mh = H.popup(null, null, { node: horseTest, height: 4.5, x: 0.2, z: -3.2, yaw: 0.45 });
  H.glowing(mh.group);

  const envoyTest = buildEnvoy3D(paper, { scale: 1.0, seed: 106 });
  const eh = H.popup(null, null, { node: envoyTest, height: 3.4, x: -4.2, z: -2.8, yaw: 0.7 });

  const boyTest = buildVillager3D(paper, { tunic: PALETTE.silkCream, headgear: 'bun', seed: 107 });
  const bh = H.popup(null, null, { node: boyTest, height: 3.0, x: 4.5, z: -3.0, yaw: -0.3 });

  const giantTest = buildGiantGiong3D(paper, { seed: 108 });
  const gh = H.popup(null, null, { node: giantTest, height: 4.4, x: 7.2, z: -3.8, yaw: -0.35 });

  // Kiểm tra cardClips trên tất cả các mô hình nhân vật / ngựa 3D ở nhiều tư thế
  const clipErrors = [];
  for (const [label, grp] of [
    ['mountedGiong', horseTest],
    ['envoy', envoyTest],
    ['boy', boyTest],
    ['giantGiong', giantTest],
  ]) {
    const cs = cardClips(grp);
    if (cs.length) clipErrors.push(`${label}: ${cs.map((c) => `${c.a}/${c.b}(${c.kind})`).join(', ')}`);
  }
  if (clipErrors.length) console.error('CARD CLIPS DETECTED:', clipErrors.join(' | '));

  H.cue(0.1, () => [t1, t2, t3, h1, mh, eh, bh, gh].forEach((h, i) => H.fold(h, true, i * 0.08)));
  H.start();
} else {
  buildFilmWorld();
}

// ---- 3. Thế giới 4 Hồi & Kịch bản phim 30 giây --------------------------------------------------------------------
function buildFilmWorld() {
  const act1Hinges = [];
  const staticHinges = [];
  const clipCheckNodes = [];
  const lifeChimneys = [];
  const lifeFlowers = [];
  const lifeFloaters = [];

  // Tạo sẵn bộ vật liệu dùng lại (H.printed) để tăng tốc độ dựng mà vẫn giữ đa dạng 4-5 biến thể mỗi loại
  const makePool = (n, fn, cross = true, res = 0.82) => Array.from({ length: n }, (_, i) => {
    const spec = fn(i);
    return { pts: spec[0], mats: H.printed(spec[0], spec[1], { cross, res }) };
  });

  const bambooPool = makePool(4, (i) => makeBambooSpec(200 + i * 13, { ivory: false, height: 7.8 + (i % 2) * 0.8 }), true, 0.82);
  const ivoryPool = makePool(2, (i) => makeBambooSpec(240 + i * 11, { ivory: true, height: 8.6 + i * 0.5 }), true, 0.88);
  const banyanPool = makePool(3, (i) => makeBanyanSpec(260 + i * 17, { height: 8.8 + i * 0.5 }), true, 0.82);
  const pinePool = makePool(3, (i) => makePineSocSonSpec(280 + i * 19, { height: 8.6 + i * 0.6 }), true, 0.82);
  const bananaPool = makePool(2, (i) => makeBananaSpec(300 + i * 7, { height: 4.5 + i * 0.4 }), false, 0.85);
  const foliagePool = makePool(4, (i) => makeMoundFoliageSpec(320 + i * 9, { w: 4.4, h: 2.1, lotus: i === 0, goldFlowers: i % 2 === 1 }), false, 0.85);
  const rockPool = makePool(3, (i) => makeMossRockSpec(340 + i * 11, { w: 4.0 + i * 0.3, h: 2.2 + i * 0.2, moss: i !== 2 }), false, 0.85);
  const warriorPool = makePool(3, (i) => makeAnWarriorSpec(360 + i * 13, { height: 2.95 }), false, 0.85);
  const fenceSpec = props.bambooFence({ w: 5.2, h: 1.9, poles: 6 });
  const fenceMats = H.printed(fenceSpec[0], fenceSpec[1], { cross: false, res: 0.82 });
  const haySpec = props.haystack(380);
  const hayMats = H.printed(haySpec[0], haySpec[1], { cross: false, res: 0.82 });

  const rWorld = P2.rng(777);
  const keepOut = [];
  const reserve = (x, z, rad) => keepOut.push([x, z, rad]);
  const isFree = (x, z, m = 0) =>
    villageRoad.dist(x, z) > 2.2 + m &&
    battleRoad.dist(x, z) > 2.2 + m &&
    Math.hypot((x - pondAt.x) / (pondAt.rx + 1.6 + m), (z - pondAt.z) / (pondAt.rz + 1.6 + m)) > 1.0 &&
    keepOut.every(([kx, kz, kr]) => Math.hypot(x - kx, z - kz) > kr + m);

  const reg = (h, isAct1) => {
    (isAct1 ? act1Hinges : staticHinges).push(h);
    return h;
  };

  const placeItem = (item, x, z, { isAct1 = false, cross = false, scale = 1, yaw = null, sway = 0.5, solid = 0 } = {}) => {
    const h = H.popup(item.pts, null, { x, z, cross, scale, yaw, sway, solid, materials: item.mats });
    return reg(h, isAct1);
  };

  const placeCluster = (cx, cz, isAct1, kindOrder, baseScale = 1.0) => {
    const offs = [[-1.6, -1.3], [1.5, -1.1], [-1.3, 1.1], [1.4, 1.3], [0.1, -0.2]];
    kindOrder.forEach((kind, idx) => {
      const [ox, oz] = offs[idx % offs.length];
      const px = cx + ox * baseScale;
      const pz = cz + oz * baseScale;
      if (!isFree(px, pz, 0.2)) return;
      const sc = baseScale * (0.88 + rWorld() * 0.24);
      const yw = (rWorld() - 0.5) * 0.45;
      if (kind === 'bamboo') placeItem(bambooPool[Math.floor(rWorld() * bambooPool.length)], px, pz, { isAct1, cross: true, scale: sc, sway: 0.7 });
      else if (kind === 'banyan') placeItem(banyanPool[Math.floor(rWorld() * banyanPool.length)], px, pz, { isAct1, cross: true, scale: sc, sway: 0.4 });
      else if (kind === 'pine') placeItem(pinePool[Math.floor(rWorld() * pinePool.length)], px, pz, { isAct1, cross: true, scale: sc, sway: 0.35 });
      else if (kind === 'banana') placeItem(bananaPool[Math.floor(rWorld() * bananaPool.length)], px, pz, { isAct1, scale: sc, yaw: yw, sway: 0.65 });
      else if (kind === 'rock') placeItem(rockPool[Math.floor(rWorld() * rockPool.length)], px, pz, { isAct1, scale: sc, yaw: yw, sway: 0 });
      else if (kind === 'hay') placeItem({ pts: haySpec[0], mats: hayMats }, px, pz, { isAct1, scale: sc, yaw: yw, sway: 0.1 });
      else {
        const fIdx = Math.floor(rWorld() * foliagePool.length);
        placeItem(foliagePool[fIdx], px, pz, { isAct1, scale: sc, yaw: yw, sway: 0.55 });
        if (fIdx > 0) lifeFlowers.push([px, pz]);
      }
    });
  };

  // ==== HỒI I: LÀNG PHÙ ĐỔNG (tâm -28, 12) ========================================================================
  // Cổng làng bắc ngang đường tại (-35.5, 16.0) để không đổ bóng che sân nhà Gióng (-27, 11)
  {
    const gateNode = buildVillageGate({ paper, seed: 501, print: H.cardOpts(-35.5, 16.0) });
    const gh = reg(H.popup(null, null, { node: gateNode, height: 6.4, x: -35.5, z: 16.0, yaw: -0.52, level: true }), true);
    H.glowing(gh.group);
    reserve(-35.5, 16.0, 4.4);
  }

  // Nhà tranh của mẹ con Gióng (-27, 6.2) + 2 nhà làng lân cận
  for (const [hx, hz, yaw, w, d, sd] of [
    [-27.0, 6.2, -0.18, 5.6, 4.2, 511],
    [-37.5, 5.0, 0.25, 4.8, 3.8, 512],
    [-16.5, 8.2, -0.45, 5.0, 3.8, 513],
  ]) {
    const house = buildVietThatchHouse({ w, d, wallH: 3.1, roofH: 2.3, paper, seed: sd, print: H.cardOpts(hx, hz) });
    const hh = reg(H.popup(null, null, { node: house, height: 5.4, x: hx, z: hz, yaw }), true);
    H.glowing(hh.group);
    if (house.userData.chimneyTop) lifeChimneys.push(house.userData.chimneyTop);
    H.lamp(hx + Math.sin(yaw) * 2.5, 2.2, hz + Math.cos(yaw) * 2.5, 0.9, 10);
    reserve(hx, hz, 4.2);
  }

  // Cây đa đầu làng (-35, 9.5), Giếng đá (-21.5, 11.5), chum vại, hàng rào tre
  placeItem(banyanPool[0], -35.5, 9.5, { isAct1: true, cross: true, scale: 1.05, sway: 0.35 });
  reserve(-35.5, 9.5, 3.5);
  {
    const [wp, wPaint] = props.stoneWell();
    reg(H.popup(wp, wPaint, { x: -21.5, z: 11.5, yaw: -0.25, scale: 1.15 }), true);
    reserve(-21.5, 11.5, 2.4);
  }
  {
    const [jp, jPaint] = props.clayJars();
    reg(H.popup(jp, jPaint, { x: -23.6, z: 7.4, yaw: 0.2, scale: 1.2 }), true);
    reg(H.popup(jp, jPaint, { x: -30.5, z: 7.8, yaw: -0.3, scale: 1.05 }), true);
  }
  for (const [fx, fz, fy] of [[-23.2, 16.5, -0.35], [-19.0, 14.5, 0.15], [-39.0, 11.5, 0.4]]) {
    placeItem({ pts: fenceSpec[0], mats: fenceMats }, fx, fz, { isAct1: true, yaw: fy, scale: 0.95, sway: 0.2 });
    reserve(fx, fz, 2.5);
  }

  // Vịt bơi trên ao sen Phù Đổng
  const duckSpec = P2.drawnPiece((g, ink) => {
    g.fillStyle = ink('#ede0c4');
    P2.draw2.ell(g, 0, 0.30, 0.42, 0.26);
    P2.draw2.ell(g, 0.36, 0.56, 0.18, 0.18);
    g.fillStyle = ink('#d98834');
    P2.draw2.poly(g, [[0.50, 0.56], [0.72, 0.52], [0.50, 0.46]]);
  }, { w: 1.6, h: 1.0, res: 60, name: 'vit-ao-sen' });
  for (const [dx, dz, sc] of [[-41.2, 19.8, 1.05], [-39.0, 18.6, 0.9]]) {
    const dh = reg(H.popup(duckSpec[0], duckSpec[1], { x: dx, z: dz, scale: sc }), true);
    lifeFloaters.push([dh, 0.45]);
  }

  // Nhân vật Hồi I: Mẹ Gióng, Cậu bé Gióng, Tráng sĩ Gióng vươn vai, Sứ giả, 3 nong cơm cà
  const motherNode = buildVillager3D(paper, { tunic: '#7d5034', pants: PALETTE.woodDark, headgear: 'scarf', scale: 1.0, seed: 531 });
  clipCheckNodes.push(['mother', motherNode]);
  reg(H.popup(null, null, { node: motherNode, height: 2.9, x: -25.2, z: 10.6, yaw: -0.35, sway: 0.15 }), true);

  const boyNode = buildVillager3D(paper, { tunic: PALETTE.silkCream, pants: '#5c422c', headgear: 'bun', scale: 0.78, seed: 532 });
  clipCheckNodes.push(['boyGiong', boyNode]);
  const boyGiongH = reg(H.popup(null, null, { node: boyNode, height: 2.2, x: -28.0, z: 11.2, yaw: 0.20, sway: 0.12 }), true);

  const giantNode = buildGiantGiong3D(paper, { seed: 533 });
  clipCheckNodes.push(['giantGiong', giantNode]);
  const giantGiongH = H.popup(null, null, { node: giantNode, height: 4.4, x: -26.8, z: 10.0, yaw: 0.18, sway: 0.15 });
  giantGiongH.reset(0); // nằm phẳng ẩn sau nong cơm cho tới giây 5.4 s

  const envoyNode = buildEnvoy3D(paper, { scale: 1.05, seed: 534 });
  clipCheckNodes.push(['envoy', envoyNode]);
  const envoyH = reg(H.popup(null, null, { node: envoyNode, height: 3.6, x: -43.5, z: 20.5, yaw: 1.05, sway: 0.1 }), true);

  // 3 nong cơm & cà (nằm phẳng sẵn, bật pop-up lúc t = 4.5..5.1 s)
  const riceTraysH = [
    [-26.2, 12.1, -0.15, 1.05],
    [-27.8, 12.4, 0.25, 0.95],
    [-24.6, 11.9, -0.35, 1.0],
  ].map(([rx, rz, ryaw, rsc], idx) => {
    const [tp, tPaint] = props.riceTray(540 + idx);
    const th = H.popup(tp, tPaint, { x: rx, z: rz, yaw: ryaw, scale: rsc });
    th.reset(0);
    return th;
  });
  reserve(-27, 11.2, 3.4);

  // Cụm cây làng & bụi tiền cảnh thấp + đống rơm làng Phù Đổng
  for (const [cx, cz, kinds, sc] of [
    [-44, 10, ['bamboo', 'banana', 'foliage', 'rock'], 1.05],
    [-42, 24, ['foliage', 'banana', 'rock', 'foliage'], 1.1],
    [-31, 3, ['bamboo', 'banyan', 'foliage', 'rock'], 1.0],
    [-21, 3, ['bamboo', 'banana', 'foliage', 'hay'], 1.0],
    [-14, 15, ['banyan', 'hay', 'foliage', 'bamboo'], 1.0],
    [-31, 20.5, ['foliage', 'hay', 'rock', 'foliage'], 1.12],
    [-23, 19.5, ['foliage', 'hay', 'rock', 'foliage'], 1.10],
    [-17, 18.5, ['foliage', 'hay', 'banana'], 1.08],
    [-29, 24, ['foliage', 'rock', 'hay', 'foliage'], 1.2],
    [-20, 24, ['foliage', 'rock', 'hay'], 1.18],
    [-38, 25, ['foliage', 'banana', 'rock'], 1.2],
    [-49, 16, ['bamboo', 'banyan', 'foliage'], 1.05],
    [-11, 4, ['bamboo', 'foliage', 'rock'], 1.0],
  ]) {
    placeCluster(cx, cz, true, kinds, sc);
  }

  // ==== HỒI II: LÒ RÈN HOÀNG GIA (tâm -24, -24) ====================================================================
  {
    const forgeNode = buildRoyalForge({ paper, seed: 601, print: H.cardOpts(-24, -29.5) });
    const fh = reg(H.popup(null, null, { node: forgeNode, height: 6.2, x: -24, z: -29.5, yaw: 0 }), false);
    H.glowing(fh.group);
    if (forgeNode.userData.chimneyTop) lifeChimneys.push(forgeNode.userData.chimneyTop);
    H.lamp(-24, 3.0, -25.8, 1.3, 14);
    reserve(-24, -29.5, 5.2);
  }

  // Đèn đuốc & cờ chiến quanh sân lò rèn
  for (const [tx, tz] of [[-29.2, -23.5], [-18.8, -23.5], [-28.5, -28.0], [-19.5, -28.0]]) {
    const [tp, tPaint] = props.torchPost(3.7);
    const th = reg(H.popup(tp, tPaint, { x: tx, z: tz, yaw: (rWorld() - 0.5) * 0.3 }), false);
    H.glowing(th.group);
    H.lamp(tx, 3.2, tz + 0.3, 0.85, 11);
    reserve(tx, tz, 1.6);
  }
  for (const [bx, bz, col, by] of [[-31.5, -27, PALETTE.lacquer, 0.2], [-16.5, -27, PALETTE.armorGold, -0.2]]) {
    const [bp, bPaint] = props.warBanner(col, 4.6);
    reg(H.popup(bp, bPaint, { x: bx, z: bz, yaw: by, sway: 0.7 }), false);
    reserve(bx, bz, 1.8);
  }
  for (const [ax, az, ay] of [[-27.4, -24.8, 0.35], [-19.8, -25.0, -0.35]]) {
    const [ap, aPaint] = props.anvil();
    reg(H.popup(ap, aPaint, { x: ax, z: az, yaw: ay, scale: 1.15 }), false);
    reserve(ax, az, 1.6);
  }

  // Hai thợ rèn vung búa nhịp nhàng bên đe sắt
  const smithL = buildVillager3D(paper, { tunic: '#7e482b', pants: '#3b2518', headgear: 'scarf', hammer: true, scale: 1.05, seed: 611 });
  const smithR = buildVillager3D(paper, { tunic: '#6a4028', pants: '#3b2518', headgear: 'scarf', hammer: true, scale: 1.05, seed: 612 });
  clipCheckNodes.push(['smithL', smithL], ['smithR', smithR]);
  reg(H.popup(null, null, { node: smithL, height: 3.0, x: -28.4, z: -24.2, yaw: 1.15, sway: 0.1 }), false);
  reg(H.popup(null, null, { node: smithR, height: 3.0, x: -18.8, z: -24.6, yaw: -1.15, sway: 0.1 }), false);

  // Ngựa Sắt (chưa người cưỡi, bật lên lúc 8.1s) + Ngựa Sắt có Thánh Gióng giáp sắt phun lửa (đổi vào lúc 11.1s)
  const forgeHorseOnly = buildIronHorse3D(paper, { withRider: false, withFire: false, scale: 1.46, seed: 621 });
  clipCheckNodes.push(['forgeHorseOnly', forgeHorseOnly]);
  const forgeHorseH = H.popup(null, null, { node: forgeHorseOnly, height: 4.4, x: -24, z: -24, yaw: 1.05, sway: 0.08 });
  forgeHorseH.reset(0);

  const forgeMounted = buildIronHorse3D(paper, { withRider: true, withFire: true, scale: 1.46, seed: 622 });
  clipCheckNodes.push(['forgeMounted', forgeMounted]);
  const forgeMountedH = H.popup(null, null, { node: forgeMounted, height: 5.4, x: -24, z: -24, yaw: 1.05, sway: 0.08 });
  H.glowing(forgeMountedH.group);
  forgeMountedH.reset(0);
  forgeMountedH.group.visible = false;
  reserve(-24, -24, 4.4);

  // Cụm rìu đe, bó rơm và vò gốm thêm quanh sân rèn & sân làng giảm vùng trống
  {
    const [jp, jPaint] = props.clayJars();
    reg(H.popup(jp, jPaint, { x: -24.5, z: 14.5, yaw: 0.35, scale: 1.1 }), true);
    reg(H.popup(jp, jPaint, { x: -27.2, z: -20.8, yaw: 0.2, scale: 1.15 }), false);
    reg(H.popup(jp, jPaint, { x: -21.0, z: -20.8, yaw: -0.25, scale: 1.1 }), false);
  }
  // Rừng tre, đa & đá rêu bao quanh sân lò rèn + đống rơm/cỏ tiền cảnh thấp gọn
  for (const [cx, cz, kinds, sc] of [
    [-35, -34, ['bamboo', 'banyan', 'rock', 'foliage'], 1.1],
    [-25, -37, ['banyan', 'bamboo', 'rock', 'pine'], 1.15],
    [-14, -35, ['bamboo', 'rock', 'banyan', 'foliage'], 1.1],
    [-37, -23, ['bamboo', 'rock', 'foliage', 'banana'], 1.05],
    [-12, -23, ['bamboo', 'banyan', 'rock', 'foliage'], 1.05],
    [-32, -18, ['foliage', 'rock', 'hay', 'foliage'], 1.1],
    [-16, -18, ['rock', 'foliage', 'hay', 'foliage'], 1.1],
    [-27.5, -19.2, ['rock', 'foliage', 'hay'], 0.95],
    [-20.5, -19.2, ['hay', 'foliage', 'rock'], 0.95],
    [-25, -14, ['rock', 'foliage', 'hay'], 1.1],
    [-31, -13, ['foliage', 'rock', 'hay'], 1.15],
    [-18, -13, ['foliage', 'rock', 'hay'], 1.15],
  ]) {
    placeCluster(cx, cz, false, kinds, sc);
  }

  // ==== HỒI III: RỪNG TRE ĐẰNG NGÀ & CHIẾN TRẬN PHÁ GIẶC ÂN (11,14 -> 43,-2) ========================================
  // 4 cụm Tre Đằng Ngà vàng óng dựng bên rìa BẮC đường tại x=17..23 -> Gióng đứng lộ rõ trước khóm tre lúc 17.4s
  const ivoryRoadClumps = [
    [17.4, 7.6, 1.02],
    [19.5, 6.8, 1.12],
    [21.6, 6.2, 1.08],
    [23.2, 7.4, 0.96],
  ].map(([ix, iz, isc], idx) => {
    const h = placeItem(ivoryPool[idx % ivoryPool.length], ix, iz, { isAct1: false, cross: true, scale: isc, sway: 0.75 });
    reserve(ix, iz, 2.0);
    return h;
  });

  // 4 đợt doanh trại & binh lính Giặc Ân dàn hàng dày đặc trước mũi ngựa Gióng (từ x=25 đến x=43)
  const waves = [
    {
      tFold: 18.7,
      pos: [26.0, 6.8],
      tent: [26.5, 3.8, 0.25],
      warriors: [[24.8, 7.6], [26.0, 8.2], [25.8, 5.8], [27.2, 6.5], [27.8, 7.8]],
      banners: [[27.0, 8.5]],
    },
    {
      tFold: 19.6,
      pos: [30.2, 4.8],
      tent: [31.2, 1.6, -0.15],
      warriors: [[29.2, 6.0], [30.5, 5.4], [29.8, 3.6], [31.5, 4.2], [32.2, 5.5]],
      banners: [[29.2, 3.2], [32.4, 3.5]],
    },
    {
      tFold: 20.6,
      pos: [34.8, 2.5],
      tent: [35.8, -0.5, -0.25],
      warriors: [[33.4, 3.8], [34.6, 2.9], [34.2, 1.2], [35.8, 1.8], [36.4, 3.2], [37.0, 2.0]],
      banners: [[34.2, 4.5], [36.8, 0.6]],
    },
    {
      tFold: 21.6,
      pos: [40.2, -0.2],
      tent: [41.5, -3.6, 0.15],
      warriors: [[38.8, 0.8], [40.2, 0.2], [39.6, -1.6], [41.4, -0.8], [42.2, 0.6], [42.6, -1.8]],
      banners: [[42.4, 1.0], [39.0, -2.2]],
    },
  ];

  const waveHinges = waves.map((wv, wi) => {
    const hs = [];
    if (wv.tent) {
      const [tx, tz, tyaw] = wv.tent;
      const tentNode = buildAnCampTent({ r: 2.1, h: 2.2, roofH: 1.9, paper, seed: 700 + wi, print: H.cardOpts(tx, tz) });
      hs.push(reg(H.popup(null, null, { node: tentNode, height: 4.1, x: tx, z: tz, yaw: tyaw }), false));
      reserve(tx, tz, 3.0);
    }
    wv.warriors.forEach(([wx, wz], j) => {
      const itemF = warriorPool[(wi + j) % warriorPool.length];
      const itemB = warriorPool[(wi + j + 1) % warriorPool.length];
      const yawW = -0.35 + (rWorld() - 0.5) * 0.35;
      hs.push(reg(H.popup(itemF.pts, null, { x: wx, z: wz, yaw: yawW, sway: 0.25, materials: itemF.mats }), false));
      hs.push(reg(H.popup(itemB.pts, null, { x: wx + 0.50, z: wz - 0.34, scale: 0.96, yaw: yawW + 0.12, sway: 0.25, materials: itemB.mats }), false));
      reserve(wx, wz, 1.3);
    });
    wv.banners.forEach(([bx, bz], j) => {
      const [bp, bPaint] = props.warBanner('#3d2323', 4.3);
      hs.push(reg(H.popup(bp, bPaint, { x: bx, z: bz, yaw: -0.2 + j * 0.3, sway: 0.65 }), false));
      reserve(bx, bz, 1.3);
    });
    return { tFold: wv.tFold, pos: wv.pos, hinges: hs };
  });

  // Đuốc lửa doanh trại chiến trận dọc hành lang giao chiến
  for (const [tx, tz] of [[21.5, 11.2], [28.0, 7.8], [34.5, 4.8], [41.0, 1.5]]) {
    const [tp, tPaint] = props.torchPost(3.5);
    const th = reg(H.popup(tp, tPaint, { x: tx, z: tz }), false);
    H.glowing(th.group);
    H.lamp(tx, 3.0, tz + 0.2, 0.9, 13);
    reserve(tx, tz, 1.5);
  }

  // Kỵ sĩ Thánh Gióng xung phong (chỉ hiện trong Hồi III: t in [15.0, 22.5))
  const battleRiderNode = buildIronHorse3D(paper, { withRider: true, withFire: true, scale: 1.45, seed: 760 });
  clipCheckNodes.push(['battleRider', battleRiderNode]);
  const battleRiderH = reg(H.popup(null, null, { node: battleRiderNode, height: 5.0, x: 10, z: 14, yaw: 1.9, sway: 0 }), false);
  H.glowing(battleRiderH.group);

  // Rừng tre xanh & đa phía Bắc đường (hậu cảnh chiến trường) + bụi thấp & đá rêu tiền cảnh (KHÔNG che khuất Thánh Gióng!)
  for (const [cx, cz, kinds, sc] of [
    [10, 7, ['bamboo', 'banyan', 'rock', 'foliage'], 1.05],
    [15, 2, ['bamboo', 'rock', 'foliage', 'banana'], 1.05],
    [22, 0, ['bamboo', 'banyan', 'foliage'], 1.1],
    [30, -4, ['bamboo', 'rock', 'foliage', 'bamboo'], 1.05],
    [39, -9, ['bamboo', 'banyan', 'rock'], 1.1],
    [49, -6, ['bamboo', 'rock', 'foliage'], 1.05],
    [51, 3, ['bamboo', 'banyan', 'rock'], 1.05],
    [16, 17, ['foliage', 'rock', 'hay'], 1.1],
    [25, 14, ['foliage', 'rock', 'foliage'], 1.12],
    [33, 10, ['foliage', 'rock', 'hay'], 1.12],
    [41, 6, ['foliage', 'rock', 'foliage'], 1.12],
    [21, 18.5, ['rock', 'foliage', 'hay'], 1.18],
    [32, 16, ['foliage', 'rock', 'hay'], 1.18],
    [45, 9, ['foliage', 'rock', 'banana'], 1.15],
  ]) {
    placeCluster(cx, cz, false, kinds, sc);
  }

  // ==== HỒI IV: NÚI SÓC SƠN — CỞI GIÁP BAY VỀ TRỜI (tâm 28, -32) ==================================================
  const socMountains = buildSocSonMountainStack(H, 28, -44);
  for (const mh of socMountains) staticHinges.push(mh);
  const socWestMountains = buildSocSonMountainStack(H, -4, -48);
  for (const mh of socWestMountains) staticHinges.push(mh);
  reserve(28, -42, 8.0);

  // Lễ đài đá Sóc Sơn (28, -31) + Lư hương đồng bốc khói + Đuốc đá
  const daisNode = buildSocSonDais({ w: 8.6, d: 5.4, h: 1.1, paper, seed: 801, print: H.cardOpts(28, -31) });
  const daisH = reg(H.popup(null, null, { node: daisNode, height: 1.5, x: 28, z: -31, yaw: 0, level: true }), false);
  void daisH;
  reserve(28, -31, 5.2);

  {
    const [ip, iPaint] = props.incenseBurner();
    const ih = reg(H.popup(ip, iPaint, { parent: daisNode.userData.deck, x: -2.4, z: -1.4, scale: 1.25, order: 2 }), false);
    lifeChimneys.push({ object: ih.group, offset: [0, 1.5, 0] });
  }
  for (const [tx, tz] of [[22.5, -30.5], [33.5, -30.5]]) {
    const [tp, tPaint] = props.torchPost(3.6);
    const th = reg(H.popup(tp, tPaint, { x: tx, z: tz }), false);
    H.glowing(th.group);
    H.lamp(tx, 3.0, tz + 0.3, 0.85, 11);
    reserve(tx, tz, 1.5);
  }

  // Bộ giáp sắt & mũ sắt cởi lại trên lễ đài Sóc Sơn (nằm phẳng cho tới t = 24.0 s)
  const [relicPts, relicPaint] = buildArmorRelic3D(paper, { seed: 815 });
  const armorRelicH = H.popup(relicPts, relicPaint, { parent: daisNode.userData.deck, x: 2.1, z: -1.8, scale: 1.2, yaw: -0.25, order: 3 });
  armorRelicH.reset(0);

  // 6 tầng mây ngũ sắc Đông Hồ quanh núi Sóc Sơn (nằm phẳng sẵn, bung nở lúc t = 24.6 s)
  const cloudPlacements = [
    [19.5, -34.0, 7.6, 3.2, true, 0.15],
    [36.5, -34.5, 7.8, 3.4, false, -0.18],
    [23.0, -37.5, 8.2, 3.5, false, 0.08],
    [33.5, -37.5, 8.0, 3.3, true, -0.1],
    [28.0, -39.5, 9.2, 3.8, true, 0.0],
    [28.0, -29.5, 6.2, 2.4, false, 0.05],
  ];
  const cloudHinges = cloudPlacements.map(([cx, cz, cw, ch, isGold, cyaw], idx) => {
    const cNode = buildDongHoCloud(paper, 820 + idx * 7, { w: cw, h: ch, gold: isGold });
    const h = H.popup(null, null, { node: cNode, height: ch, x: cx, z: cz, yaw: cyaw, sway: 0.45 });
    h.reset(0);
    return h;
  });

  // Kỵ sĩ Thánh Gióng bay về trời ở Hồi IV (từ lễ đài đá y = 1.15 cất cánh lên y = 8.4)
  const skyRiderNode = buildIronHorse3D(paper, { withRider: true, withFire: false, scale: 1.45, seed: 860 });
  clipCheckNodes.push(['skyRider', skyRiderNode]);
  skyRiderNode.userData.parts.riderParts.whipMesh.visible = false;
  skyRiderNode.userData.parts.riderParts.bambooMesh.visible = true;
  const skyRiderH = reg(H.popup(null, null, { node: skyRiderNode, height: 5.0, x: 26.8, z: -31.8, yaw: 0.95, sway: 0 }), false);

  // Cờ lễ vàng & vò hương điểm nhấn quanh sân đá Sóc Sơn
  for (const [bx, bz, by] of [[21.8, -28.0, 0.25], [34.2, -28.0, -0.25]]) {
    const [bp, bPaint] = props.warBanner(PALETTE.armorGold, 3.8);
    reg(H.popup(bp, bPaint, { x: bx, z: bz, yaw: by, sway: 0.5 }), false);
    reserve(bx, bz, 1.4);
  }
  // Rừng thông cổ thụ Sóc Sơn, đá rêu & bụi hoa quanh thung lũng Sóc Sơn
  placeItem(banyanPool[1], 13.5, -35.5, { isAct1: false, cross: true, scale: 1.12, yaw: 0.48, sway: 0.35 });
  for (const [cx, cz, kinds, sc] of [
    [16, -28, ['pine', 'rock', 'foliage', 'pine'], 1.1],
    [40, -28, ['pine', 'banyan', 'rock', 'foliage'], 1.1],
    [11.5, -29, ['pine', 'rock', 'foliage'], 1.12],
    [43, -36, ['pine', 'pine', 'rock'], 1.15],
    [20, -24, ['foliage', 'rock', 'pine'], 1.1],
    [36, -24, ['rock', 'foliage', 'pine'], 1.1],
    [23, -27, ['foliage', 'rock'], 1.0],
    [33, -27, ['foliage', 'rock'], 1.0],
    [25.5, -24.5, ['foliage', 'rock'], 1.0],
    [30.5, -24.5, ['rock', 'foliage'], 1.0],
    [21, -18, ['pine', 'rock', 'foliage'], 1.25], // tiền cảnh dưới mờ cho Hồi IV
    [34, -18, ['foliage', 'rock', 'pine'], 1.25],
    [28, -17, ['foliage', 'rock'], 1.2],
  ]) {
    placeCluster(cx, cz, false, kinds, sc);
  }

  // Kiểm tra cardClips trên toàn bộ các nhân vật 3D (đứng + phi nước đại + giơ tay)
  const clipErrors = [];
  for (const [label, grp] of clipCheckNodes) {
    if (grp.userData.parts?.horseLegs) {
      for (const poseAngle of [0, 0.55, -0.55]) {
        grp.userData.parts.horseLegs.forEach((lg, idx) => {
          lg.rotation.x = idx < 2 ? poseAngle : -poseAngle;
        });
        const cs = cardClips(grp);
        if (cs.length) clipErrors.push(`${label}@${poseAngle}: ${cs.map((c) => `${c.a}/${c.b}(${c.kind})`).join(', ')}`);
      }
      grp.userData.parts.horseLegs.forEach((lg) => { lg.rotation.x = 0; });
    } else {
      const cs = cardClips(grp);
      if (cs.length) clipErrors.push(`${label}: ${cs.map((c) => `${c.a}/${c.b}(${c.kind})`).join(', ')}`);
    }
  }
  if (clipErrors.length) console.error('CARD CLIPS DETECTED:', clipErrors.join(' | '));

  // ---- 4. Hệ thống đời sống (paper-life.js): lá rơi, tàn lửa, bướm, khói, đàn hạc, vịt, pháo giấy -------------
  const life = createLife({ scene: H.scene, camera: H.camera, heroHeight: H.heroHeight, seed: 42, wind: [0.92, 0.38] });
  life.fallers({ count: 56, cut: 'leaf', colors: [PALETTE.bamboo, PALETTE.ivoryBamboo, PALETTE.terracotta, '#b2a660'], size: [0.20, 0.30], land: 8 });
  life.motes({ count: 44, cut: 'disc', colors: [PALETTE.ember, '#ffd584', PALETTE.flame], size: [0.045, 0.08], speed: [0.35, 0.75], height: [0.3, 2.8], rise: 0.45, glow: 1.5, day: 0.15, night: 1.2 });
  life.flock({ size: 5, every: 11, cross: 8, height: 3.1, span: 38, colors: ['#faf2df', '#efe2c2'], day: 1, night: 0.7 });
  life.flyers({ count: 10, colors: ['#f6cf5c', '#f2e4c2', '#e47c54'], anchors: lifeFlowers.slice(0, 8), roam: 1.5, day: 1, night: 0.25 });
  life.puffs({ at: lifeChimneys, perEmitter: 3, life: 4.2, rise: 0.48, size: [0.20, 0.44], colors: ['#f4ead4', '#e8dcc2'], day: 1, night: 0.85 });
  life.cloudShadows({ count: 4, day: 1, night: 0.25 });
  for (const [fh, roam] of lifeFloaters) life.critter(fh.group, { behaviour: 'float', roam });
  const bursts = life.bursts({ capacity: 120, cut: 'confetti', colors: [PALETTE.armorGold, PALETTE.lacquer, PALETTE.ember, '#f8eed6'], size: [0.13, 0.22], glow: 0.9 });

  // ---- 5. Quỹ đạo 4 cú máy Camera & kiểm tra checkContinuity ----------------------------------------------------
  const clamp01 = (x) => Math.max(0, Math.min(1, x));
  const combatPts = [[12.0, 13.5], [16.5, 11.4], [20.5, 9.4], [26.5, 6.6], [33.5, 3.2], [41.2, -0.6]];
  const battlePosAt = (t) => {
    const u = clamp01((t - 15.0) / 7.5);
    const e = 0.85 * u + 0.15 * smootherstep(0.0, 1.0, u);
    const idxF = e * (combatPts.length - 1);
    const i0 = Math.min(combatPts.length - 2, Math.floor(idxF));
    const f = idxF - i0;
    const [x0, z0] = combatPts[i0];
    const [x1, z1] = combatPts[Math.min(combatPts.length - 1, i0 + 1)];
    const x = x0 + (x1 - x0) * f;
    const z = z0 + (z1 - z0) * f;
    const yaw = Math.atan2(x1 - x0, z1 - z0);
    return { x, z, yaw, u };
  };

  const evalCamera = (t) => {
    let tgt, azim, pitchDeg, dist, focus, band = 0.36, ramp = 0.28, maxBlur = 16;
    if (t < 7.5) {
      // Hồi I: Toàn cảnh làng Phù Đổng đang bật mở -> tiến dần vào sân nhà Gióng
      const u = smootherstep(0.2, 7.2, t);
      tgt = [-29.0 + 2.0 * u, 1.4 + 1.0 * u, 13.0 - 2.0 * u];
      azim = -0.32 + 0.50 * u;
      pitchDeg = 48.0 - 5.0 * u;
      dist = 45.0 - 14.5 * u;
      focus = [-27.2, 2.2, 10.6];
      band = 0.36;
    } else if (t < 15.0) {
      // Hồi II: Quỹ đạo orbit anh hùng quanh lò rèn & Ngựa Sắt phun lửa
      const u = smootherstep(7.5, 14.8, t);
      tgt = [-24.0, 2.2 + 0.4 * u, -24.5 - 0.5 * u];
      azim = 0.44 - 0.80 * u;
      pitchDeg = 43.0 - 2.5 * u;
      dist = 35.0 - 7.0 * u;
      focus = [-24.0, 2.5, -24.0];
      band = 0.38;
    } else if (t < 22.5) {
      // Hồi III: Tracking truck nhìn chéo phía trước đội hình Giặc Ân để thấy Gióng xông pha trực diện
      const b = battlePosAt(t);
      const u = smootherstep(15.0, 22.3, t);
      tgt = [b.x + 2.6, 2.1, b.z - 1.2];
      azim = -0.14 + 0.56 * u;
      pitchDeg = 42.5;
      dist = 29.0 + 2.0 * Math.sin(u * Math.PI);
      focus = [b.x + 1.4, 2.3, b.z - 0.6];
      band = 0.38;
    } else {
      // Hồi IV: Crane nâng theo Gióng bay lên trời giữa mây ngũ sắc và núi Sóc Sơn
      const u = smootherstep(22.5, 29.5, t);
      const ascend = smootherstep(24.8, 29.2, t);
      tgt = [28.0, 2.1 + 4.4 * ascend, -31.0 - 3.2 * ascend];
      azim = -0.28 + 0.46 * u;
      pitchDeg = 42.0 + 6.5 * u;
      dist = 30.5 + 12.5 * u;
      focus = [27.5, 2.5 + 5.2 * ascend, -31.5 - 3.6 * ascend];
      band = 0.34;
      ramp = 0.36;
      maxBlur = 17;
    }
    const pos = polarCameraPos({ target: tgt, azim, pitchDeg, dist, time: t, drift: 0.08 });
    return { tgt, focus, pos, yaw: azim, dist, pitchDeg, band, ramp, maxBlur };
  };

  const cont = checkContinuity(evalCamera, { duration: 30, fps: 30, cuts: [7.5, 15.0, 22.5] });
  if (!cont.ok) console.warn('Camera continuity issues:', cont.issues);

  H.setCameraController((t, dt, ctx) => {
    const c = evalCamera(t);
    ctx.target.set(...c.tgt);
    ctx.camera.position.set(...c.pos);
    ctx.camera.lookAt(ctx.target);
    ctx.setFocus(...c.focus);
    ctx.post.o.focusBand = c.band;
    ctx.post.o.ramp = c.ramp;
    ctx.post.o.maxBlur = c.maxBlur;
    ctx.fitShadow(ctx.lights, ctx.target);
  });

  // ---- 6. Ánh sáng biến đổi theo thời gian & Hoạt cảnh thuần hàm thời gian t --------------------------------------
  const updateMoodAt = (t) => {
    if (flags.DIAG === 'key') return;
    if (t < 7.5) {
      H.mixMood('day', 'golden', 0);
      life.setNight(0);
    } else if (t < 9.5) {
      const k = smootherstep(7.5, 9.5, t);
      H.mixMood('day', 'golden', k);
      life.setNight(0.3 * k);
    } else if (t < 14.0) {
      const k = smootherstep(9.5, 13.5, t);
      H.mixMood('golden', 'dusk', k);
      life.setNight(0.3 + 0.45 * k);
    } else if (t < 20.5) {
      H.mixMood('dusk', 'dusk', 0);
      life.setNight(0.75);
    } else if (t < 24.5) {
      const k = smootherstep(20.5, 24.5, t);
      H.mixMood('dusk', 'golden', k);
      life.setNight(0.75 * (1 - k));
    } else {
      const k = smootherstep(24.5, 28.8, t);
      H.mixMood('golden', 'sunrise', k);
      life.setNight(0);
    }
  };

  const animateActors = (t) => {
    // Hồi I: Sứ giả phi ngựa vào cổng làng (-43.5, 20.5) -> (-28.6, 12.6)
    const eU = smootherstep(1.3, 4.1, t);
    const ex = -43.5 + 14.9 * eU;
    const ez = 20.5 - 7.9 * eU;
    envoyH.group.position.x = ex;
    envoyH.group.position.z = ez;
    const eMoving = t >= 1.3 && t <= 4.1 ? 1 : 0;
    const eGal = Math.sin(t * 12) * 0.48 * eMoving;
    envoyNode.userData.parts.hLegs.forEach((lg, idx) => { lg.rotation.x = idx < 2 ? eGal : -eGal; });
    envoyNode.userData.parts.body.position.y = Math.abs(Math.sin(t * 12)) * 0.08 * eMoving;

    // Cậu bé Gióng gập phẳng & ẩn gọn sau 6.0s; Giơ tay hưởng ứng (4.2 - 5.4s) & Tráng sĩ vươn vai (5.4 - 7.5s)
    if (flags.DIAG !== 'key') boyGiongH.group.visible = t < 6.02;
    const boyWave = t >= 4.2 ? Math.sin((t - 4.2) * 9) * 0.45 : 0;
    boyNode.userData.parts.arms[0].rotation.x = -0.35 - Math.abs(boyWave);
    boyNode.userData.parts.arms[1].rotation.x = -0.35 - Math.abs(boyWave);
    const giantCheer = t >= 5.5 ? smootherstep(5.5, 6.2, t) : 0;
    giantNode.userData.parts.arms[0].rotation.x = -0.55 * giantCheer;
    giantNode.userData.parts.arms[1].rotation.x = -0.55 * giantCheer;

    // Hồi II: Hai thợ rèn quai búa nhịp 96 BPM (1.6 Hz)
    const strike = Math.pow(Math.abs(Math.sin(t * Math.PI * 1.6)), 1.8);
    smithL.userData.parts.arms[1].rotation.x = -0.2 - strike * 1.15;
    smithR.userData.parts.arms[1].rotation.x = -0.2 - (1 - strike) * 1.15;

    // Hồi II: Ngựa Sắt chồm lên & phun lửa rực cháy (12.0 - 14.8s)
    const fParts = forgeMounted.userData.parts;
    if (t >= 11.1 && t < 15.0) {
      const rearK = smootherstep(12.0, 12.65, t) * (1 - smootherstep(14.3, 14.9, t));
      fParts.pivotBody.rotation.x = -0.34 * rearK;
      fParts.pivotBody.position.y = 0.25 * rearK;
      const paw = Math.sin(t * 15) * 0.45 * rearK;
      fParts.horseLegs[0].rotation.x = 0.75 * rearK + paw;
      fParts.horseLegs[1].rotation.x = 0.75 * rearK - paw;
      fParts.fireGroup.visible = t >= 12.15 && t <= 14.65;
      if (fParts.fireGroup.visible) {
        fParts.fireGroup.rotation.z = Math.sin(t * 28) * 0.14;
      }
      fParts.riderParts.rightArm.rotation.x = -0.4 - 0.6 * rearK;
    } else {
      fParts.pivotBody.rotation.x = 0;
      fParts.pivotBody.position.y = 0;
      fParts.fireGroup.visible = false;
    }

    // Hồi III: Kỵ sĩ Thánh Gióng phi nước đại & chuyển vũ khí sang Tre Đằng Ngà tại t = 17.4s
    const inAct3 = t >= 15.0 && t < 22.5;
    battleRiderH.group.visible = inAct3;
    if (inAct3) {
      const bp = battlePosAt(t);
      battleRiderH.group.position.x = bp.x;
      battleRiderH.group.position.z = bp.z;
      battleRiderH.group.rotation.y = bp.yaw;
      const bParts = battleRiderNode.userData.parts;
      const gal = Math.sin(t * 15) * 0.62;
      bParts.horseLegs[0].rotation.x = gal;
      bParts.horseLegs[1].rotation.x = gal * 0.85;
      bParts.horseLegs[2].rotation.x = -gal;
      bParts.horseLegs[3].rotation.x = -gal * 0.85;
      bParts.pivotBody.position.y = Math.abs(Math.sin(t * 15)) * 0.14;
      bParts.pivotBody.rotation.x = Math.cos(t * 15) * 0.08;
      bParts.riderParts.cape.rotation.x = 0.35 + Math.sin(t * 12) * 0.22;
      const hasBamboo = t >= 17.4;
      bParts.riderParts.whipMesh.visible = !hasBamboo;
      bParts.riderParts.bambooMesh.visible = hasBamboo;
      bParts.riderParts.rightArm.rotation.x = hasBamboo
        ? -0.65 + Math.sin(t * 11) * 0.72
        : -0.45 + Math.sin(t * 10) * 0.45;
      bParts.fireGroup.visible = Math.sin(t * 6.5) > 0.35;
    }

    // Hồi IV: Thánh Gióng cất cánh từ lễ đài Sóc Sơn bay về trời giữa mây ngũ sắc (22.5 - 30.0s)
    const inAct4 = t >= 22.5;
    skyRiderH.group.visible = inAct4;
    if (inAct4) {
      const asc = smootherstep(25.0, 29.3, t);
      const sParts = skyRiderNode.userData.parts;
      skyRiderH.group.position.x = 26.8 + 1.2 * asc;
      skyRiderH.group.position.y = 1.12 + 7.2 * asc;
      skyRiderH.group.position.z = -31.8 - 4.8 * asc;
      sParts.pivotBody.rotation.x = -0.32 * Math.sin(Math.min(1, asc * 1.4) * Math.PI * 0.5);
      const airGallop = Math.sin(t * 10) * 0.42 * (asc > 0.02 ? 1 : 0);
      sParts.horseLegs[0].rotation.x = 0.4 * asc + airGallop;
      sParts.horseLegs[1].rotation.x = 0.4 * asc - airGallop;
      sParts.horseLegs[2].rotation.x = -0.3 * asc - airGallop;
      sParts.horseLegs[3].rotation.x = -0.3 * asc + airGallop;
      sParts.riderParts.cape.rotation.x = 0.25 + 0.35 * asc + Math.sin(t * 8) * 0.15;
      sParts.riderParts.rightArm.rotation.x = -0.95 * asc;
    }
  };

  // ---- 7. Chuỗi H.cue cho các sự kiện pop-up & hiệu ứng theo nhịp -----------------------------------------------
  // Hồi I mở từ phẳng một lần duy nhất ngay đầu phim (gần camera -> xa dần)
  H.cue(0.08, () => {
    act1Hinges.forEach((h) => {
      const delay = Math.max(0, (26.0 - h.z) * 0.028);
      H.fold(h, true, delay);
    });
  });

  // Nong cơm cà bật lên khi Gióng ăn lớn nhanh
  H.cue(4.45, () => riceTraysH.forEach((th, i) => H.fold(th, true, i * 0.22)));

  // Cậu bé Gióng gập phẳng xuống, nhường chỗ Tráng sĩ Thánh Gióng khổng lồ bật đứng lên + tung pháo giấy vàng
  H.cue(5.35, () => {
    H.fold(boyGiongH, false, 0);
    H.fold(giantGiongH, true, 0.06);
    bursts.spawn([-27.2, 2.4, 10.2], { count: 28, speed: [1.4, 2.6], scale: 1.15 });
  });

  // Hồi II: Ngựa Sắt bật lên tại lò rèn (8.1s), rồi Thánh Gióng mặc giáp cưỡi Ngựa Sắt (11.1s) và phun lửa (12.2s)
  H.cue(8.10, () => {
    H.fold(forgeHorseH, true, 0);
    bursts.spawn([-24, 1.5, -24], { count: 20, colors: [PALETTE.ember, PALETTE.armorGold, PALETTE.flame], speed: [1.1, 2.0] });
  });
  H.cue(11.10, () => {
    forgeHorseH.group.visible = false;
    forgeMountedH.group.visible = true;
    H.fold(forgeMountedH, true, 0);
    bursts.spawn([-24, 2.4, -24], { count: 26, colors: [PALETTE.ember, PALETTE.armorGold, '#fff0ba'], speed: [1.3, 2.4] });
  });
  H.cue(12.25, () => {
    bursts.spawn([-22.8, 3.4, -22.2], { count: 24, colors: [PALETTE.flame, PALETTE.ember, '#fff4bd'], speed: [1.5, 2.8], upBoost: 1.2 });
  });

  // Hồi III: Tre đằng ngà bật ngả khi Gióng nhổ tre (17.4s) & 4 đợt Giặc Ân gập phẳng rạp xuống đất
  H.cue(17.40, () => {
    ivoryRoadClumps.forEach((ih, i) => H.fold(ih, false, i * 0.08));
    bursts.spawn([20.5, 2.5, 9.8], { count: 28, colors: [PALETTE.ivoryBamboo, PALETTE.armorGold, PALETTE.ivoryLeaf], speed: [1.5, 2.7] });
  });
  for (const wv of waveHinges) {
    H.cue(wv.tFold, () => {
      wv.hinges.forEach((wh, i) => H.fold(wh, false, i * 0.05));
      bursts.spawn([wv.pos[0], 1.8, wv.pos[1]], { count: 24, colors: [PALETTE.ember, PALETTE.lacquer, '#d8c298'], speed: [1.4, 2.5] });
    });
  }

  // Hồi IV: Giáp sắt để lại trên lễ đài (24.0s), mây ngũ sắc bung nở (24.6s), Gióng bay về trời (25.1s)
  H.cue(24.00, () => {
    H.fold(armorRelicH, true, 0);
  });
  H.cue(24.65, () => {
    cloudHinges.forEach((ch, i) => H.fold(ch, true, i * 0.09));
    bursts.spawn([28.0, 2.2, -31.0], { count: 32, colors: [PALETTE.armorGold, '#faf0d8', PALETTE.lotus], speed: [1.3, 2.6], upBoost: 1.25 });
  });
  H.cue(25.30, () => {
    bursts.spawn([27.5, 4.6, -33.5], { count: 24, colors: [PALETTE.armorGold, '#fff6dc', PALETTE.ember], speed: [1.2, 2.3], upBoost: 1.3 });
  });

  // ---- 8. Reset tất định & Chạy loop -------------------------------------------------------------------------------
  const resetFilmState = () => {
    // Hồi I bắt đầu nằm phẳng; Hồi II-IV dựng sẵn để chuyển cảnh không bị trống
    act1Hinges.forEach((h) => h.reset(0));
    staticHinges.forEach((h) => h.reset(1));
    ivoryRoadClumps.forEach((h) => h.reset(1));
    riceTraysH.forEach((h) => h.reset(0));
    cloudHinges.forEach((h) => h.reset(0));
    giantGiongH.reset(0);
    armorRelicH.reset(0);

    forgeHorseH.reset(0);
    forgeHorseH.group.visible = true;
    forgeMountedH.reset(0);
    forgeMountedH.group.visible = false;

    battleRiderH.group.visible = false;
    skyRiderH.group.visible = false;

    envoyH.group.position.set(-43.5, 0.02, 20.5);
    updateMoodAt(0);
    animateActors(0);
    life.reset(new T3.Vector3(-29, 1.5, 13));
  };

  H.onRestart(resetFilmState);
  H.onStep((t, dt) => {
    updateMoodAt(t);
    animateActors(t);
    life.update(dt, H.target);
  });

  H.setMusicRenderer((seconds, sampleRate, from) => renderScoreOffline(SCORE, seconds, { sampleRate, from }));
  H.start();
  resetFilmState();
}
