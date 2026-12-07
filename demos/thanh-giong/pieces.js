// Các mảnh cắt giấy, hoạ tiết in nhiều lớp (collage), công trình Việt cổ và mô hình 3D không cắt xuyên cho phim Thánh Gióng.
import * as THREE from 'three';
import * as P2 from 'papercraft/lib/paperkit-2d.js';
import {
  makeCard, crossCard, boxFold, prismFold, platform, layeredCard, fanCard,
} from 'papercraft/lib/paperkit-3d.js';

// Bảng màu tự rút ra cho truyền thuyết Thánh Gióng:
// Giấy điệp nền ấm, sơn mài son, gốm đất nung, rơm vàng, tre xanh & tre đằng ngà, sắt rèn, mực nâu gỗ.
export const PALETTE = {
  stock: '#f5ecd9',
  ground: '#dfd3b4',
  washA: '#c6ba92',
  washB: '#d5c69e',
  path: '#efe2c2',
  paddy: '#cfc18a',
  pond: '#548e86',
  pondDeep: '#396b68',
  foam: '#f5ebd3',
  ash: '#afa28c',

  lacquer: '#c43c28',
  terracotta: '#c46236',
  thatch: '#d8b468',
  thatchDark: '#b68941',
  earthen: '#dac49b',
  wood: '#7a4b2a',
  woodDark: '#522f18',

  bamboo: '#5c7d4b',
  bambooDark: '#435e37',
  ivoryBamboo: '#deb24a',
  ivoryLeaf: '#899848',
  banyan: '#4e6f41',
  pine: '#415a3f',
  banana: '#6d8a48',
  lotus: '#d4736c',
  marigold: '#e2a339',

  iron: '#546578',
  ironDark: '#3b4756',
  ironLight: '#8292a3',
  armorGold: '#e8b84a',
  anDark: '#743232',
  anArmor: '#8e5a46',
  stone: '#9c9281',
  stoneDark: '#736a5b',

  skin: '#f0d3ae',
  silkCream: '#f0e2c3',
  ember: '#ffbe52',
  flame: '#e45c2a',
  ink: '#322014',
};

const D = P2.draw2;
const { shade, mix, rgba, shape, fillLeaf, fillLimb, scallopTiles, drawnPiece, fromDrawing, roughen } = P2;

// ---- Hàm trợ giúp dựng mô hình 3D nhiều lớp không cắt xuyên ----------------------------------------------------
const extOf = ([pts]) => pts.reduce(
  (e, [x, y]) => ({ x0: Math.min(e.x0, x), x1: Math.max(e.x1, x), y0: Math.min(e.y0, y), y1: Math.max(e.y1, y) }),
  { x0: Infinity, x1: -Infinity, y0: Infinity, y1: -Infinity },
);

const bandCut = (pts, lo, hi, k = 1) => [[lo, 1], [hi, -1]].reduce((poly, [v, s]) => {
  const out = [];
  const ok = (p) => s * (p[k] - v) >= 0;
  poly.forEach((a, i) => {
    const b = poly[(i + 1) % poly.length];
    if (ok(a)) out.push(a);
    if (ok(a) !== ok(b)) {
      const t = (v - a[k]) / (b[k] - a[k]);
      out.push(k ? [a[0] + (b[0] - a[0]) * t, v] : [v, a[1] + (b[1] - a[1]) * t]);
    }
  });
  return out;
}, pts);

const plainBack = (col) => (P) => {
  P.gradient(shade(col, 0.08), shade(col, -0.1), 0.5);
  P.felt(0.7);
  P.innerShade(shade(col, -0.5), { alpha: 0.25, blurPx: 8 });
};

// ---- 1. Cây cối, Tre, Bụi chuối, Đá rêu, Mây, Núi Sóc Sơn ------------------------------------------------------

/** Bụi tre xanh / tre đằng ngà Việt Nam: thân đốt uốn cong vươn từ gốc liền khối + tán lá tre nhiều lớp. */
export function makeBambooSpec(seed = 1, { ivory = false, height = 8.4 } = {}) {
  const r = P2.rng(seed);
  const w = height * 0.62;
  const stalkCol = ivory ? PALETTE.ivoryBamboo : PALETTE.bamboo;
  const nodeCol = ivory ? '#9d6a22' : '#354b2c';
  const leafA = ivory ? '#c89b36' : PALETTE.bamboo;
  const leafB = ivory ? PALETTE.ivoryLeaf : PALETTE.bambooDark;
  const accentLeaf = ivory ? '#f2cf6c' : '#96a95b';

  const culms = [
    { x0: -w * 0.14, cx: -w * 0.26, x1: -w * 0.30, h: height * 0.84, w0: w * 0.075 },
    { x0: -w * 0.04, cx: -w * 0.08, x1: -w * 0.07, h: height * 0.96, w0: w * 0.082 },
    { x0: w * 0.05, cx: w * 0.10, x1: w * 0.12, h: height * 0.91, w0: w * 0.080 },
    { x0: w * 0.14, cx: w * 0.25, x1: w * 0.31, h: height * 0.78, w0: w * 0.072 },
  ].map((c, idx) => ({
    ...c,
    x1: c.x1 + (r() - 0.5) * w * 0.06,
    h: c.h * (0.94 + r() * 0.08) + (idx === 1 ? 0.2 : 0),
  }));

  const [pts, paint] = drawnPiece((g, ink) => {
    const lr = P2.rng(seed + 41);
    // Tán lá nền phía sau thân tre để tạo khối rậm rạp, không để khoảng hở trắng giữa các đốt tre
    g.fillStyle = ink(ivory ? '#9e7d34' : '#405832');
    D.poly(g, [
      [-w * 0.25, height * 0.05], [w * 0.25, height * 0.05],
      [w * 0.38, height * 0.78], [0, height * 0.94], [-w * 0.38, height * 0.78],
    ]);
    // Chân mô đất liên kết mọi thân tre thành một đường cắt bền
    g.fillStyle = ink(ivory ? '#7b7843' : '#586e3b');
    D.rect(g, -w * 0.30, 0, w * 0.60, height * 0.12, w * 0.06);
    // Các thân tre đốt
    for (const c of culms) {
      g.fillStyle = ink(stalkCol);
      fillLimb(g, c.x0, height * 0.04, c.cx, c.h * 0.52, c.x1, c.h * 0.90, c.w0, c.w0 * 0.55);
    }
    // Tán lá tre ở ngọn & tầng giữa, chạm vào thân
    for (const c of culms) {
      for (let k = 0; k < 5; k++) {
        const yy = c.h * (0.64 + (k / 4) * 0.30);
        const xx = c.x0 + (c.x1 - c.x0) * ((yy - height * 0.04) / (c.h * 0.86));
        const sd = k % 2 ? 1 : -1;
        g.fillStyle = ink(k % 3 === 0 ? leafA : leafB);
        fillLeaf(g, xx - sd * w * 0.02, yy, w * (0.28 + lr() * 0.06), Math.PI / 2 - sd * (0.72 + lr() * 0.28), 0.24);
        fillLeaf(g, xx, yy - height * 0.02, w * 0.24, Math.PI / 2 - sd * 1.15, 0.22);
      }
      g.fillStyle = ink(accentLeaf);
      fillLeaf(g, c.x1, c.h * 0.86, w * 0.22, Math.PI / 2 + (lr() - 0.5) * 0.4, 0.25);
    }
    // Đường đốt tre & gân lá in phẳng
    g.fillStyle = ink(nodeCol, 'print');
    for (const c of culms) {
      for (let s = 0.16; s <= 0.82; s += 0.14) {
        const px = (1 - s) * (1 - s) * c.x0 + 2 * (1 - s) * s * c.cx + s * s * c.x1;
        const py = (1 - s) * (1 - s) * (height * 0.04) + 2 * (1 - s) * s * (c.h * 0.52) + s * s * (c.h * 0.90);
        D.rect(g, px - c.w0 * 0.52, py - height * 0.008, c.w0 * 1.04, height * 0.016, 0.01);
      }
    }
  }, { w: w + 1.8, h: height + 1.0, res: 52, name: ivory ? 'tre-dang-nga' : 'tre-xanh' });

  return [pts, (P) => {
    paint(P);
    P.felt(0.85);
  }];
}

/** Cây đa cổ thụ đầu làng (thân đại thụ + rễ phụ rủ nối gốc + tán lá dày với quả đa đỏ son). */
export function makeBanyanSpec(seed = 11, { height = 9.2 } = {}) {
  const r = P2.rng(seed);
  const w = height * 0.95;
  const crownPts = shape.radial(r, { cx: 0, cy: height * 0.64, rx: w * 0.48, ry: height * 0.34, lobes: 9, depth: 0.16, wobble: 0.04, stalk: { w: w * 0.26, base: 0 } });
  const pts = roughen(crownPts, r).map(([x, y]) => [x, y < 0.04 ? 0 : y]);

  const paint = (P) => {
    const { box, r: pr } = P;
    const cx = (box.x0 + box.x1) / 2;
    const cy = box.y0 + box.h * 0.64;
    const rx = box.w * 0.46;
    const ry = box.h * 0.32;
    P.gradient(shade(PALETTE.banyan, 0.12), shade(PALETTE.banyan, -0.14), 0.55);
    P.felt(0.95);

    // Thân đa, cành tỏa & rễ phụ rủ chạm gốc
    P.layer((g) => {
      const T = box.w * 0.18;
      fillLimb(g, cx, box.y0 - 0.05, cx - T * 0.1, box.y0 + box.h * 0.25, cx, box.y0 + box.h * 0.48, T, T * 0.65);
      // Rễ phụ buông xuống tạo dáng cây đa Việt Nam
      for (const rxOff of [-T * 0.95, T * 0.92]) {
        fillLimb(g, cx + rxOff * 0.85, box.y0, cx + rxOff * 1.1, box.y0 + box.h * 0.26, cx + rxOff * 0.45, box.y0 + box.h * 0.52, T * 0.20, T * 0.14);
      }
      for (let i = 0; i < 6; i++) {
        const u = i / 5 - 0.5;
        const a = u * 2.1;
        const ex = cx + Math.sin(a) * rx * 0.72;
        const ey = box.y0 + box.h * 0.48 + Math.cos(a) * ry * 0.68;
        fillLimb(g, cx, box.y0 + box.h * 0.46, cx + (ex - cx) * 0.4, ey - ry * 0.1, ex, ey, T * 0.34, T * 0.12);
      }
    }, PALETTE.wood, { lip: 0.8, depth: 0.9 });

    // Cụm lá đa to xếp lớp + chùm quả đa đỏ son tương phản
    const Lb = box.w * 0.14;
    P.layer((g) => {
      const cols = ['#688c52', '#4c6d3e', '#8aa358'];
      for (let i = 0; i < 22; i++) {
        const ang = pr() * Math.PI * 2;
        const rad = Math.sqrt(pr()) * 0.84;
        const lx = cx + Math.cos(ang) * rx * rad;
        const ly = cy + Math.sin(ang) * ry * rad;
        if (Math.abs(lx - cx) < box.w * 0.09 && ly < box.y0 + box.h * 0.46) continue;
        g.fillStyle = cols[i % cols.length];
        fillLeaf(g, lx, ly, Lb * (0.85 + pr() * 0.3), ang + (pr() - 0.5) * 0.9, 0.34);
      }
    }, '#688c52', { lip: 0.7, depth: 0.8 });

    P.layer((g) => {
      for (let i = 0; i < 9; i++) {
        const ang = pr() * Math.PI * 2;
        const rad = 0.25 + pr() * 0.58;
        const bx = cx + Math.cos(ang) * rx * rad;
        const by = cy + Math.sin(ang) * ry * rad;
        D.ell(g, bx, by, Lb * 0.16, Lb * 0.16);
      }
    }, PALETTE.lacquer, { lip: 0.7, depth: 0.65 });

    P.innerShade(shade(PALETTE.banyan, -0.6), { alpha: 0.32, blurPx: 12 });
  };
  return [pts, paint];
}

/** Thông cổ thụ núi Sóc Sơn: từng tầng tán tròn kiểu tranh dân gian Đông Hồ. */
export function makePineSocSonSpec(seed = 21, { height = 8.8 } = {}) {
  const r = P2.rng(seed);
  const w = height * 0.62;
  const [pts, paint] = drawnPiece((g, ink) => {
    g.fillStyle = ink(PALETTE.woodDark);
    D.rect(g, -w * 0.11, 0, w * 0.22, height * 0.45, 0.04);
    const tiers = [
      { y: height * 0.32, rx: w * 0.44, ry: height * 0.16, c: '#385238' },
      { y: height * 0.52, rx: w * 0.38, ry: height * 0.15, c: '#476544' },
      { y: height * 0.71, rx: w * 0.30, ry: height * 0.14, c: '#54734d' },
      { y: height * 0.87, rx: w * 0.21, ry: height * 0.12, c: '#658559' },
    ];
    for (const t of tiers) {
      g.fillStyle = ink(t.c);
      D.ell(g, 0, t.y, t.rx, t.ry);
      D.ell(g, -t.rx * 0.42, t.y - t.ry * 0.18, t.rx * 0.52, t.ry * 0.68);
      D.ell(g, t.rx * 0.42, t.y - t.ry * 0.18, t.rx * 0.52, t.ry * 0.68);
    }
    // Nhánh lá kim xếp rẻ quạt in mặt trước
    const pr = P2.rng(seed + 7);
    g.fillStyle = ink('#8da56d', 'print');
    for (const t of tiers) {
      for (let k = -2; k <= 2; k++) {
        fillLeaf(g, k * t.rx * 0.28, t.y - t.ry * 0.2, t.ry * (0.7 + pr() * 0.2), Math.PI / 2 - k * 0.32, 0.22);
      }
    }
  }, { w: w + 0.5, h: height + 0.4, res: 54, name: 'thong-soc-son' });

  return [pts, (P) => {
    paint(P);
    P.felt(0.85);
  }];
}

/** Bụi chuối làng quê với tàu lá bản rộng & buồng hoa chuối đỏ tía. */
export function makeBananaSpec(seed = 31, { height = 4.6 } = {}) {
  const w = height * 0.95;
  const [pts, paint] = drawnPiece((g, ink) => {
    g.fillStyle = ink('#556b38');
    D.rect(g, -w * 0.12, 0, w * 0.24, height * 0.42, 0.05);
    const leaves = [
      { a: Math.PI * 0.68, L: height * 0.78, c: '#5c7c41' },
      { a: Math.PI * 0.32, L: height * 0.78, c: '#5c7c41' },
      { a: Math.PI * 0.56, L: height * 0.86, c: '#74944e' },
      { a: Math.PI * 0.44, L: height * 0.86, c: '#74944e' },
      { a: Math.PI * 0.50, L: height * 0.92, c: '#8aa85d' },
    ];
    for (const lf of leaves) {
      g.fillStyle = ink(lf.c);
      fillLeaf(g, 0, height * 0.16, lf.L, lf.a, 0.27);
    }
    // Bắp chuối đỏ son buông bên thân
    g.fillStyle = ink('#9e3336');
    D.ell(g, w * 0.12, height * 0.28, w * 0.08, height * 0.13, 0.2);
    g.fillStyle = ink('#3b5128', 'print');
    D.rect(g, -w * 0.02, height * 0.18, w * 0.04, height * 0.62, 0.01);
  }, { w: w + 0.6, h: height + 0.4, res: 54, name: 'bui-chuoi' });

  return [pts, (P) => {
    paint(P);
    P.felt(0.85);
  }];
}

/** Khóm cỏ hoa đồng nội / khóm sen bờ ao. */
export function makeMoundFoliageSpec(seed = 41, { w = 4.4, h = 2.2, lotus = false, goldFlowers = false } = {}) {
  const r = P2.rng(seed);
  const pts = roughen(shape.mound(r, { w, h, lobes: 7, depth: 0.18 }), r).map(([x, y]) => [x, y < 0.03 ? 0 : y]);
  const baseCol = lotus ? '#4e7954' : '#6f874a';
  const innerCol = lotus ? '#6e9768' : '#96a95b';

  const paint = (P) => {
    const { box, r: pr, U } = P;
    const cx = (box.x0 + box.x1) / 2;
    P.gradient(shade(baseCol, 0.12), shade(baseCol, -0.14), 0.45);
    P.felt(0.95);
    P.layer(
      shape.mound(pr, { w: box.w * 0.72, h: box.h * 0.68, lobes: 5, depth: 0.14 }).map(([x, y]) => [x + cx, y + box.y0]),
      innerCol,
      { rim: 0.8, lip: 0.8 },
    );
    // Quạt lá cỏ ở chân khóm
    P.layer((g) => {
      for (let i = 0; i < 6; i++) {
        const u = (i + 0.5) / 6 - 0.5;
        fillLeaf(g, cx + u * box.w * 0.7, box.y0 - box.h * 0.03, box.h * (0.34 + pr() * 0.12), Math.PI / 2 - u * 1.1, 0.22);
      }
    }, shade(baseCol, -0.22), { lip: 0.6, depth: 0.72 });

    // Hoa sen hồng hoặc hoa cúc vàng
    if (lotus || goldFlowers) {
      const fCol = lotus ? PALETTE.lotus : PALETTE.marigold;
      const cCol = lotus ? '#f2cf6c' : PALETTE.lacquer;
      P.layer((g) => {
        for (let i = 0; i < 4; i++) {
          const fx = cx + (i - 1.5) * box.w * 0.20 + (pr() - 0.5) * U * 0.08;
          const fy = box.y0 + box.h * (0.48 + pr() * 0.28);
          const rad = U * (0.14 + pr() * 0.04);
          for (let k = 0; k < 5; k++) {
            const a = k / 5 * Math.PI * 2 + 0.2;
            D.ell(g, fx + Math.cos(a) * rad * 0.5, fy + Math.sin(a) * rad * 0.5, rad * 0.45, rad * 0.36, a);
          }
        }
      }, fCol, { lip: 0.6, depth: 0.7 });
      P.draw((g) => {
        g.fillStyle = cCol;
        for (let i = 0; i < 4; i++) {
          const fx = cx + (i - 1.5) * box.w * 0.20;
          const fy = box.y0 + box.h * 0.6;
          D.ell(g, fx, fy, U * 0.05, U * 0.05);
        }
      });
    }
    P.innerShade(shade(baseCol, -0.58), { alpha: 0.3, blurPx: 8 });
  };
  return [pts, paint];
}

/** Tảng đá rêu cổ (hai mảng sáng/tối + mũ rêu xanh). */
export function makeMossRockSpec(seed = 51, { w = 4.2, h = 2.4, moss = true } = {}) {
  const r = P2.rng(seed);
  const pts = roughen(shape.mound(r, { w, h, lobes: 4, depth: 0.12 }), r).map(([x, y]) => [x, y < 0.03 ? 0 : y]);
  const paint = (P) => {
    const { box, r: pr } = P;
    const c = PALETTE.stone;
    P.gradient(shade(c, 0.14), shade(c, -0.06), 0.55);
    P.felt(1.0);
    const xCut = box.x0 + box.w * (0.44 + pr() * 0.1);
    P.layer([[xCut, box.y1 + 0.5], [box.x1 + 0.5, box.y1 + 0.5], [box.x1 + 0.5, box.y0 - 0.5], [xCut + box.w * 0.15, box.y0 - 0.5]],
      shade(c, -0.24), { lip: 0.5, shadow: 0.6 });
    P.marks('dot', { color: shade(c, -0.45), alpha: 0.45, size: 0.03, density: 0.5 });
    P.marks('dot', { color: '#efe4ca', alpha: 0.4, size: 0.025, density: 0.3 });
    if (moss) {
      P.layer(
        shape.mound(pr, { w: box.w * 0.58, h: box.h * 0.26, lobes: 5, depth: 0.24 }).map(([x, y]) => [x + box.x0 + box.w * 0.40, box.y1 - box.h * 0.22 + y]),
        '#758a4b',
        { rim: 0.7, lip: 0.6 },
      );
    }
    P.innerShade(shade(c, -0.6), { alpha: 0.34, blurPx: 8 });
  };
  return [pts, paint];
}

/** Dãy núi Sóc Sơn nhiều tầng (5 lớp buồm núi trùng điệp, không để lộ chân trời). */
export function buildSocSonMountainStack(H, cx, cz) {
  const tones = ['#506c64', '#5c7a6b', '#6d8a74', '#829c7d', '#98ac84'];
  const layers = [];
  for (let k = 0; k < 5; k++) {
    const r = P2.rng(800 + k * 17);
    const w = 64 - k * 4.8;
    const h = 16.8 - k * 2.1;
    const pts = roughen(shape.hill(r, { w, h, bumps: 3 + (k % 2) }), r).map(([x, y]) => [x, y < 0.05 ? 0 : y]);
    const col = tones[k];
    const paint = (P) => {
      const { box, pts: ppts, U } = P;
      P.gradient(shade(col, 0.14), shade(col, -0.14), 0.15);
      P.felt(0.8);
      // Viền đỉnh núi sáng như sương sớm Sóc Sơn
      P.layer((g) => {
        g.beginPath();
        let started = false;
        for (const [x, y] of ppts) {
          if (y < box.y0 + 1e-4) { started = false; continue; }
          if (!started) { g.moveTo(x, y); started = true; } else g.lineTo(x, y);
        }
        g.lineWidth = U * 0.14;
        g.stroke();
      }, shade(col, 0.30), { rim: 0, lip: 0.7, shadow: 0.6, shade: 0 });
      // Mây giấy cuộn ngang lưng núi in lớp
      P.layer((g) => {
        const cw = box.w * 0.34;
        const ch = box.h * 0.14;
        const mx = (k % 2 ? -1 : 1) * box.w * 0.16;
        const my = box.y0 + box.h * 0.42;
        D.ell(g, mx, my, cw * 0.45, ch);
        D.ell(g, mx - cw * 0.3, my - ch * 0.25, cw * 0.28, ch * 0.75);
        D.ell(g, mx + cw * 0.3, my - ch * 0.2, cw * 0.30, ch * 0.75);
      }, '#efe3c8', { lip: 0.7, depth: 0.7 });
      P.innerShade(shade(col, -0.55), { alpha: 0.3, blurPx: 14 });
    };
    layers.push({ pts, paint, d: k * 2.2, dx: (k % 2 ? -1.4 : 1.4) });
  }
  return H.stack(cx, cz, layers, { yaw: 0, sway: 0.1, res: 0.78 });
}

/** Mây ngũ sắc Đông Hồ (nằm phẳng quanh Sóc Sơn rồi bung mở khi Thánh Gióng bay về trời). */
export function buildDongHoCloud(paper, seed = 90, { w = 7.5, h = 3.2, gold = true } = {}) {
  const r = P2.rng(seed);
  const backPts = shape.cloud(r, { w, h, puffs: 5 });
  const frontPts = shape.cloud(r, { w: w * 0.76, h: h * 0.68, puffs: 4 });
  const paintCloud = (base, acc) => (P) => {
    const { box } = P;
    P.gradient(shade(base, 0.10), shade(base, -0.08), 0.55);
    P.felt(0.75);
    P.layer((g) => {
      g.fillStyle = acc;
      D.ell(g, -box.w * 0.18, box.y0 + box.h * 0.36, box.w * 0.18, box.h * 0.16);
      D.ell(g, box.w * 0.16, box.y0 + box.h * 0.42, box.w * 0.15, box.h * 0.14);
    }, acc, { lip: 0.7, depth: 0.75 });
    P.innerShade(shade(base, -0.4), { alpha: 0.25, blurPx: 10 });
  };
  return layeredCard([
    { pts: backPts, paint: paintCloud(gold ? '#f3dfac' : '#f4e7d0', gold ? '#d89b38' : '#d6786b') },
    { pts: frontPts, paint: paintCloud('#faf1dc', gold ? '#e6b24c' : '#d4736c'), z: 0.32 },
  ], { paper, thickness: 0.08, edgeWidth: 0.07, pxPerUnit: 36, seed });
}

// ---- 2. Kiến trúc & Đạo cụ Việt Nam (Nhà tranh, Cổng làng, Lò rèn, Lều Giặc Ân, Nong cơm, Rào tre, Đuốc) ---------

function paintThatchRoof(P) {
  const { box } = P;
  P.gradient(shade(PALETTE.thatch, 0.12), shade(PALETTE.thatchDark, -0.10), 0.45);
  P.felt(0.85);
  scallopTiles(P, { x0: box.x0, x1: box.x1, y0: box.y0, y1: box.y1 }, { color: PALETTE.thatch, rows: 5 });
  // Đòn nóc tre trên mái rơm
  P.layer((g) => g.fillRect(box.x0 - 0.1, box.y1 - box.h * 0.10, box.w + 0.2, box.h * 0.12), PALETTE.wood, { lip: 0.7 });
}

function paintEarthenWall({ door = false, windows = 1, glow = true, forgeHearth = false } = {}) {
  return (P) => {
    const { box, U } = P;
    const cx = (box.x0 + box.x1) / 2;
    const baseCol = forgeHearth ? '#c8a982' : PALETTE.earthen;
    P.gradient(shade(baseCol, 0.08), shade(baseCol, -0.10), 0.5);
    P.felt(0.9);
    // Chân tường đắp đất / đá ong tối màu
    P.layer((g) => g.fillRect(box.x0 - 0.1, box.y0 - 0.1, box.w + 0.2, box.h * 0.16 + 0.1),
      forgeHearth ? PALETTE.stoneDark : '#8b6845', { lip: 0.7 });
    // Cột gỗ hiên hai bên
    P.layer((g) => {
      g.fillRect(box.x0 + box.w * 0.06, box.y0, box.w * 0.08, box.h * 0.88);
      g.fillRect(box.x1 - box.w * 0.14, box.y0, box.w * 0.08, box.h * 0.88);
    }, PALETTE.wood, { lip: 0.6, depth: 0.7 });

    if (forgeHearth) {
      // Cửa lò rèn vòm đá + lửa than hồng phát sáng
      const hw = box.w * 0.40;
      const hh = box.h * 0.54;
      P.layer((g) => {
        g.beginPath();
        g.moveTo(cx - hw * 0.55, box.y0);
        g.lineTo(cx - hw * 0.55, box.y0 + hh * 0.65);
        g.arc(cx, box.y0 + hh * 0.65, hw * 0.55, Math.PI, 0, true);
        g.lineTo(cx + hw * 0.55, box.y0);
        g.closePath();
        g.fill();
      }, PALETTE.stoneDark, { lip: 0.8, depth: 0.8 });
      P.draw((g) => {
        const gr = g.createRadialGradient(cx, box.y0 + hh * 0.35, 0, cx, box.y0 + hh * 0.35, hw * 0.48);
        gr.addColorStop(0, '#fff4bd');
        gr.addColorStop(0.55, PALETTE.ember);
        gr.addColorStop(1, PALETTE.flame);
        g.fillStyle = gr;
        g.beginPath();
        g.arc(cx, box.y0 + hh * 0.42, hw * 0.36, 0, Math.PI * 2);
        g.fill();
      });
      P.glow((gc) => {
        gc.beginPath();
        gc.arc(cx, box.y0 + hh * 0.42, hw * 0.34, 0, Math.PI * 2);
        gc.fill();
      });
    } else {
      if (door) {
        const dw = box.w * 0.24;
        const dh = box.h * 0.54;
        const dx = cx - box.w * 0.14;
        P.layer((g) => g.fillRect(dx - dw / 2, box.y0, dw, dh), PALETTE.woodDark, { lip: 0.7, depth: 0.75 });
        P.draw((g) => {
          g.strokeStyle = rgba('#d8b468', 0.65);
          g.lineWidth = U * 0.015;
          for (let k = 1; k <= 3; k++) {
            g.beginPath();
            g.moveTo(dx - dw * 0.4, box.y0 + dh * (k / 4));
            g.lineTo(dx + dw * 0.4, box.y0 + dh * (k / 4));
            g.stroke();
          }
        });
      }
      for (let i = 0; i < windows; i++) {
        const wx = door ? cx + box.w * 0.20 : cx + (i - (windows - 1) / 2) * box.w * 0.38;
        const wy = box.y0 + box.h * 0.46;
        const ww = box.w * 0.20;
        const wh = box.h * 0.26;
        P.layer((g) => g.fillRect(wx - ww * 0.6, wy - wh * 0.15, ww * 1.2, wh * 1.3), PALETTE.wood, { lip: 0.7, depth: 0.7 });
        P.draw((g) => {
          g.fillStyle = glow ? PALETTE.ember : '#b98948';
          g.fillRect(wx - ww / 2, wy, ww, wh);
          g.fillStyle = PALETTE.woodDark;
          g.fillRect(wx - ww * 0.04, wy, ww * 0.08, wh);
        });
        if (glow) P.glow((gc) => gc.fillRect(wx - ww / 2, wy, ww, wh));
      }
    }
    P.innerShade(shade(baseCol, -0.5), { alpha: 0.26, blurPx: 10 });
  };
}

/** Nhà tranh Việt cổ (boxFold) kèm ống khói bếp trên nóc mái. */
export function buildVietThatchHouse({ w = 5.4, d = 4.2, wallH = 3.2, roofH = 2.4, paper, seed = 61, print = {} } = {}) {
  const g = boxFold({
    w, d, wallH, roofH, overhang: 0.35, paper, seed, print,
    paints: {
      front: paintEarthenWall({ door: true, windows: 1, glow: true }),
      gable: paintEarthenWall({ door: false, windows: 1, glow: true }),
      roof: paintThatchRoof,
    },
  });
  const ch = makeCard(shape.rect(0.65, 1.3), {
    paper, seed: seed + 19, back: 'kraft', folds: ['bottom'],
    pxPerUnit: print.pxPerUnit ?? 48, effects: print.effects ?? 1,
    paint: (P) => {
      P.gradient('#a45a3a', '#7c3f26', 0.5);
      P.marks('brick', { color: '#4c2214', alpha: 0.45, size: 0.12 });
    },
  });
  ch.position.set(w * 0.22, -roofH * 0.14, 0);
  g.userData.ridge.add(ch);
  g.userData.chimneyTop = { object: ch, offset: [0, 1.35, 0] };
  return g;
}

/** Cổng làng Phù Đổng (platform có vòm cửa thông đường + mái ngói đỏ hai tầng + hoành phi). */
export function buildVillageGate({ paper, seed = 71, print = {} } = {}) {
  const w = 6.2;
  const d = 2.4;
  const h = 3.8;
  const archW = 2.9;
  const archH = 2.8;
  const archPts = (ww, hh) => {
    const p = [[-ww / 2, 0], [-archW / 2, 0], [-archW / 2, archH * 0.65]];
    for (let i = 0; i <= 12; i++) {
      const a = Math.PI - (i / 12) * Math.PI;
      p.push([Math.cos(a) * (archW / 2), archH * 0.65 + Math.sin(a) * (archH * 0.35)]);
    }
    p.push([archW / 2, 0], [ww / 2, 0], [ww / 2, hh], [-ww / 2, hh]);
    return p;
  };
  const paintGateWall = (P) => {
    const { box } = P;
    P.gradient('#dcd0b4', '#b8ab8e', 0.5);
    P.felt(0.95);
    P.marks('brick', { color: '#7a684e', alpha: 0.38, size: 0.08 });
    // Trụ sơn son hai bên vòm cổng
    P.layer((g) => {
      g.fillRect(box.x0 + box.w * 0.07, box.y0, box.w * 0.12, box.h * 0.88);
      g.fillRect(box.x1 - box.w * 0.19, box.y0, box.w * 0.12, box.h * 0.88);
    }, PALETTE.lacquer, { lip: 0.7, depth: 0.8 });
    // Hoành phi sơn son thếp vàng phía trên vòm cổng
    const cx = (box.x0 + box.x1) / 2;
    P.layer((g) => g.fillRect(cx - box.w * 0.24, box.y1 - box.h * 0.21, box.w * 0.48, box.h * 0.15),
      PALETTE.lacquer, { lip: 0.8, depth: 0.75 });
    P.draw((g) => {
      g.strokeStyle = PALETTE.armorGold;
      g.lineWidth = box.h * 0.025;
      g.strokeRect(cx - box.w * 0.22, box.y1 - box.h * 0.19, box.w * 0.44, box.h * 0.11);
      // Họa tiết chữ cổ trang trí diegetic
      g.fillStyle = PALETTE.armorGold;
      D.rect(g, cx - box.w * 0.12, box.y1 - box.h * 0.15, box.w * 0.09, box.h * 0.03);
      D.rect(g, cx + box.w * 0.03, box.y1 - box.h * 0.15, box.w * 0.09, box.h * 0.03);
    });
    P.innerShade('#523a22', { alpha: 0.25, blurPx: 10 });
  };

  const gate = platform({
    w, d, h, paper, seed, print,
    facePts: archPts(w, h),
    supportPts: archPts(w * 0.92, h).map(([x, y]) => [x, y - h]),
    paints: {
      face: paintGateWall,
      deck: (P) => { P.fill('#a84d34'); P.felt(0.8); },
      support: paintGateWall,
    },
  });

  // Mái ngói mũi hài đặt lên trên đỉnh cổng (theo nhịp đóng mở qua userData.deck)
  const roofCap = boxFold({
    w: w + 0.6, d: d + 0.5, wallH: 0.7, roofH: 2.0, overhang: 0.45, paper, seed: seed + 9, print,
    paints: {
      front: (P) => { P.fill(PALETTE.lacquer); P.felt(0.8); },
      gable: (P) => { P.fill(PALETTE.lacquer); P.felt(0.8); },
      roof: (P) => {
        P.gradient('#c85038', '#8c3220', 0.45);
        P.felt(0.9);
        scallopTiles(P, P.box, { color: PALETTE.lacquer, rows: 5 });
        P.layer((g) => g.fillRect(P.box.x0 - 0.1, P.box.y1 - P.box.h * 0.1, P.box.w + 0.2, P.box.h * 0.12), PALETTE.armorGold, { lip: 0.7 });
      },
    },
  });
  roofCap.position.set(0, 0.02, -d / 2);
  gate.userData.deck.add(roofCap);
  const baseFollow = gate.userData.follow;
  gate.userData.follow = (p) => {
    baseFollow(p);
    roofCap.userData.follow(p);
  };
  gate.userData.follow(1);
  return gate;
}

/** Đình Lò Rèn Hoàng Gia (boxFold với miệng lò rực lửa P.glow & ống khói đá). */
export function buildRoyalForge({ w = 6.2, d = 4.6, wallH = 3.6, roofH = 2.6, paper, seed = 81, print = {} } = {}) {
  const paintForgeRoof = (P) => {
    P.gradient('#a44830', '#702a1a', 0.45);
    P.felt(0.9);
    scallopTiles(P, P.box, { color: '#a8442c', rows: 5 });
    P.layer((g) => g.fillRect(P.box.x0 - 0.1, P.box.y1 - P.box.h * 0.10, P.box.w + 0.2, P.box.h * 0.12), PALETTE.stoneDark, { lip: 0.7 });
  };
  const g = boxFold({
    w, d, wallH, roofH, overhang: 0.4, paper, seed, print,
    paints: {
      front: paintEarthenWall({ forgeHearth: true }),
      gable: paintEarthenWall({ door: false, windows: 1, glow: true }),
      roof: paintForgeRoof,
    },
  });
  const chimney = makeCard(shape.rect(0.9, 1.8), {
    paper, seed: seed + 17, back: 'kraft', folds: ['bottom'],
    pxPerUnit: print.pxPerUnit ?? 48, effects: print.effects ?? 1,
    paint: (P) => {
      P.gradient(PALETTE.stone, PALETTE.stoneDark, 0.5);
      P.marks('brick', { color: PALETTE.ink, alpha: 0.45, size: 0.12 });
    },
  });
  chimney.position.set(-w * 0.22, -roofH * 0.12, 0);
  g.userData.ridge.add(chimney);
  g.userData.chimneyTop = { object: chimney, offset: [0, 1.85, 0] };
  return g;
}

/** Lều chiến Giặc Ân (prismFold lục giác mái chóp đỏ sẫm - sắt). */
export function buildAnCampTent({ r = 2.1, h = 2.2, roofH = 1.9, paper, seed = 91, print = {} } = {}) {
  const fp = shape.ngon(6, r);
  return prismFold(fp, {
    h, roof: 'pyramid', roofH, center: true, paper, seed, print,
    paints: {
      wall: (P) => {
        P.gradient('#785242', '#52352a', 0.5);
        P.felt(0.9);
        P.marks('stripe', { color: PALETTE.lacquer, alpha: 0.35, size: 0.14 });
        P.innerShade(PALETTE.ink, { alpha: 0.3, blurPx: 8 });
      },
      roof: (P) => {
        P.gradient('#7a3228', '#4f1e18', 0.5);
        P.felt(0.9);
        P.layer((g) => g.fillRect(P.box.x0 - 0.1, P.box.y0 - 0.1, P.box.w + 0.2, P.box.h * 0.18), PALETTE.iron, { lip: 0.6 });
        P.innerShade(PALETTE.ink, { alpha: 0.3, blurPx: 8 });
      },
    },
  });
}

/** Lễ đài đá Sóc Sơn (platform đá chạm hoa văn bậc thang). */
export function buildSocSonDais({ w = 8.4, d = 5.6, h = 1.1, paper, seed = 101, print = {} } = {}) {
  const paintStone = (P) => {
    P.gradient('#bab19c', '#918772', 0.5);
    P.felt(0.95);
    P.marks('brick', { color: '#5b5243', alpha: 0.42, size: 0.08 });
    P.layer((g) => g.fillRect(P.box.x0 - 0.1, P.box.y1 - P.box.h * 0.18, P.box.w + 0.2, P.box.h * 0.2), '#d5cab0', { lip: 0.8 });
    P.innerShade('#4a4133', { alpha: 0.3, blurPx: 10 });
  };
  return platform({
    w, d, h, paper, seed, print,
    paints: { face: paintStone, deck: paintStone, support: paintStone },
  });
}

/** Cụm binh lính Giặc Ân + khiên gỗ (fanCard để tạo đội hình 3D dày dặn, gập phẳng hàng loạt khi Gióng xông pha). */
export function makeAnWarriorSpec(seed = 111, { height = 2.9 } = {}) {
  const w = height * 0.78;
  const [pts, paint] = drawnPiece((g, ink) => {
    // Mũ sắt chóp nhọn + thân giáp nâu thẫm + khiên tròn họa tiết mặt thú + giáo ngắn
    g.fillStyle = ink(PALETTE.anDark);
    D.rect(g, -w * 0.18, 0, w * 0.14, height * 0.34, 0.04);
    D.rect(g, w * 0.04, 0, w * 0.14, height * 0.34, 0.04);
    g.fillStyle = ink(PALETTE.anArmor);
    D.rect(g, -w * 0.24, height * 0.26, w * 0.48, height * 0.42, 0.08);
    g.fillStyle = ink('#3b1c18', 'print');
    D.rect(g, -w * 0.24, height * 0.38, w * 0.48, height * 0.06);
    D.rect(g, -w * 0.04, height * 0.28, w * 0.08, height * 0.38);
    g.fillStyle = ink(PALETTE.skin);
    D.ell(g, 0, height * 0.72, w * 0.16, height * 0.11);
    g.fillStyle = ink(PALETTE.iron);
    D.poly(g, [[-w * 0.22, height * 0.76], [w * 0.22, height * 0.76], [0, height * 0.96]]);
    // Giáo dày dựng bên cạnh (chạm vai/giáp)
    g.fillStyle = ink(PALETTE.woodDark);
    D.rect(g, w * 0.20, height * 0.14, w * 0.08, height * 0.78, 0.02);
    g.fillStyle = ink(PALETTE.ironLight);
    D.poly(g, [[w * 0.17, height * 0.86], [w * 0.31, height * 0.86], [w * 0.24, height * 1.00]]);
    // Khiên gỗ phía trước thân
    g.fillStyle = ink('#8d5834');
    D.ell(g, -w * 0.16, height * 0.46, w * 0.24, height * 0.20);
    g.fillStyle = ink(PALETTE.lacquer, 'print');
    D.ell(g, -w * 0.16, height * 0.46, w * 0.12, height * 0.10);
    g.fillStyle = ink(PALETTE.armorGold, 'print');
    D.ell(g, -w * 0.16, height * 0.46, w * 0.05, height * 0.04);
  }, { w: w + 0.5, h: height + 0.35, res: 56, name: 'giac-an' });
  return [pts, (P) => {
    paint(P);
    P.felt(0.85);
    P.innerShade('#2a150e', { alpha: 0.28, blurPx: 8 });
  }];
}

/** Đạo cụ làng quê & chiến trường: nong cơm cà, đống rơm, giếng đá, chum, đèn đá/đuốc, cờ, đe rèn, lư hương. */
export const props = {
  riceTray(seed = 120) {
    return drawnPiece((g, ink) => {
      // Đế mây + mẹt tròn xếp cơm nắm & cà pháo trắng
      g.fillStyle = ink(PALETTE.wood);
      D.rect(g, -0.58, 0, 1.16, 0.28, 0.06);
      g.fillStyle = ink('#caa054');
      D.ell(g, 0, 0.42, 0.78, 0.32);
      g.fillStyle = ink('#f6ebd2');
      for (const [cx, cy, rr] of [[-0.3, 0.46, 0.16], [0.02, 0.54, 0.18], [0.32, 0.45, 0.15], [-0.14, 0.38, 0.15], [0.18, 0.37, 0.14]]) {
        D.ell(g, cx, cy, rr, rr * 0.82);
      }
      g.fillStyle = ink('#7e8e44', 'print');
      D.ell(g, -0.1, 0.56, 0.05, 0.03);
      D.ell(g, 0.22, 0.50, 0.05, 0.03);
    }, { w: 1.9, h: 1.1, res: 64, name: 'nong-com' });
  },

  haystack(seed = 121) {
    const r = P2.rng(seed);
    const pts = roughen(shape.mound(r, { w: 3.4, h: 2.7, lobes: 5, depth: 0.10 }), r).map(([x, y]) => [x, y < 0.03 ? 0 : y]);
    const paint = (P) => {
      P.gradient(shade(PALETTE.thatch, 0.14), shade(PALETTE.thatchDark, -0.14), 0.5);
      P.felt(1.0);
      P.marks('hatch', { color: shade(PALETTE.thatchDark, -0.35), alpha: 0.42, size: 0.06, angle: 0.45 });
      P.marks('hatch', { color: '#f3dfac', alpha: 0.38, size: 0.07, angle: -0.4 });
      P.innerShade(shade(PALETTE.thatchDark, -0.55), { alpha: 0.35, blurPx: 8 });
    };
    return [pts, paint];
  },

  stoneWell() {
    return drawnPiece((g, ink) => {
      // Mảng nền tối lòng giếng + ròng rọc gầu múc nước bên dưới mái rơm (không bị hở khoảng trắng)
      g.fillStyle = ink('#564b3b');
      D.rect(g, -0.70, 0.72, 1.40, 1.24, 0.04);
      g.fillStyle = ink(PALETTE.stone);
      D.rect(g, -0.95, 0, 1.9, 0.95, 0.12);
      g.fillStyle = ink(PALETTE.stoneDark, 'print');
      D.rect(g, -0.82, 0.2, 0.65, 0.24, 0.05);
      D.rect(g, 0.12, 0.48, 0.68, 0.24, 0.05);
      D.rect(g, -0.25, 0.52, 0.50, 0.22, 0.04);
      g.fillStyle = ink(PALETTE.wood);
      D.rect(g, -0.78, 0.85, 0.16, 1.15);
      D.rect(g, 0.62, 0.85, 0.16, 1.15);
      D.rect(g, -0.72, 1.66, 1.44, 0.12, 0.03);
      // Dây thừng & gầu gỗ treo giữa giếng
      g.fillStyle = ink('#cbb072', 'print');
      D.rect(g, -0.04, 1.22, 0.08, 0.50);
      g.fillStyle = ink('#8e5630', 'print');
      D.rect(g, -0.18, 0.96, 0.36, 0.28, 0.05);
      g.fillStyle = ink(PALETTE.thatchDark);
      D.poly(g, [[-1.12, 1.88], [0, 2.55], [1.12, 1.88]]);
    }, { w: 2.6, h: 2.8, res: 56, name: 'gieng-da' });
  },

  clayJars() {
    return drawnPiece((g, ink) => {
      g.fillStyle = ink('#8d4f32');
      D.ell(g, -0.25, 0.42, 0.32, 0.42);
      D.rect(g, -0.45, 0, 0.4, 0.2, 0.04);
      g.fillStyle = ink('#a45f3b');
      D.ell(g, 0.28, 0.32, 0.26, 0.32);
      D.rect(g, 0.10, 0, 0.36, 0.18, 0.04);
      g.fillStyle = ink('#5b2e1c', 'print');
      D.rect(g, -0.40, 0.72, 0.30, 0.09, 0.03);
      D.rect(g, 0.15, 0.56, 0.26, 0.07, 0.03);
    }, { w: 1.5, h: 1.1, res: 60, name: 'chum-vai' });
  },

  bambooFence({ w = 5.4, h = 1.9, poles = 6 } = {}) {
    const [pts, paint] = drawnPiece((g, ink) => {
      g.fillStyle = ink('#b88e4a');
      D.rect(g, -w * 0.48, h * 0.24, w * 0.96, h * 0.14, 0.04);
      D.rect(g, -w * 0.48, h * 0.62, w * 0.96, h * 0.14, 0.04);
      g.fillStyle = ink('#cfa75e');
      for (let i = 0; i < poles; i++) {
        const px = -w * 0.42 + (i / (poles - 1)) * w * 0.84;
        D.rect(g, px - 0.12, 0, 0.24, h, 0.08);
      }
    }, { w: w + 0.4, h: h + 0.3, res: 48, name: 'rao-tre' });
    return [pts, (P) => { paint(P); P.felt(0.8); }];
  },

  torchPost(height = 3.6) {
    const [pts, basePaint] = drawnPiece((g, ink) => {
      g.fillStyle = ink(PALETTE.woodDark);
      D.rect(g, -0.14, 0, 0.28, height * 0.76, 0.04);
      g.fillStyle = ink(PALETTE.iron);
      D.poly(g, [[-0.28, height * 0.72], [0.28, height * 0.72], [0.18, height * 0.62], [-0.18, height * 0.62]]);
      g.fillStyle = ink(PALETTE.ember);
      fillLeaf(g, 0, height * 0.68, height * 0.30, Math.PI / 2, 0.36);
    }, { w: 1.0, h: height + 0.3, res: 56, name: 'duoc-lua' });
    const paint = (P) => {
      basePaint(P);
      P.glow((gc) => {
        gc.beginPath();
        gc.arc(0, P.box.y0 + P.box.h * 0.80, P.box.w * 0.28, 0, Math.PI * 2);
        gc.fill();
      });
    };
    return [pts, paint];
  },

  warBanner(color = PALETTE.lacquer, height = 4.6) {
    return drawnPiece((g, ink) => {
      g.fillStyle = ink(PALETTE.wood);
      D.rect(g, -0.10, 0, 0.20, height * 0.96, 0.03);
      g.fillStyle = ink(color);
      D.poly(g, [[0.06, height * 0.92], [1.15, height * 0.78], [0.75, height * 0.62], [1.05, height * 0.48], [0.06, height * 0.42]]);
      g.fillStyle = ink(PALETTE.armorGold, 'print');
      D.ell(g, 0.46, height * 0.68, 0.18, 0.14);
    }, { w: 2.7, h: height + 0.3, res: 54, name: 'co-chien' });
  },

  anvil() {
    return drawnPiece((g, ink) => {
      g.fillStyle = ink(PALETTE.wood);
      D.rect(g, -0.55, 0, 1.1, 0.78, 0.06);
      g.fillStyle = ink(PALETTE.ironDark);
      D.poly(g, [[-0.78, 0.72], [0.78, 0.72], [0.95, 1.15], [-0.62, 1.15]]);
      g.fillStyle = ink(PALETTE.ember, 'print');
      D.ell(g, 0.1, 1.12, 0.22, 0.07);
    }, { w: 2.3, h: 1.5, res: 60, name: 'de-ren' });
  },

  incenseBurner() {
    const [pts, basePaint] = drawnPiece((g, ink) => {
      g.fillStyle = ink('#7e5c2c');
      D.rect(g, -0.55, 0, 1.1, 0.35, 0.05);
      D.ell(g, 0, 0.65, 0.58, 0.38);
      D.rect(g, -0.64, 0.88, 1.28, 0.16, 0.05);
      g.fillStyle = ink(PALETTE.armorGold, 'print');
      D.ell(g, 0, 0.65, 0.22, 0.14);
    }, { w: 1.7, h: 1.35, res: 60, name: 'lu-huong' });
    return [pts, basePaint];
  },

  ivoryBambooPickup(height = 5.2) {
    return drawnPiece((g, ink) => {
      g.fillStyle = ink(PALETTE.ivoryBamboo);
      D.rect(g, -0.14, 0, 0.28, height * 0.88, 0.05);
      g.fillStyle = ink('#9d6a22', 'print');
      for (let y = 0.6; y < height * 0.85; y += 0.75) D.rect(g, -0.15, y, 0.30, 0.06);
      g.fillStyle = ink(PALETTE.ivoryLeaf);
      fillLeaf(g, 0.08, height * 0.76, 1.1, 0.45, 0.26);
      fillLeaf(g, -0.08, height * 0.82, 1.0, Math.PI - 0.45, 0.26);
      fillLeaf(g, 0, height * 0.86, 0.95, Math.PI / 2, 0.26);
    }, { w: 2.4, h: height + 0.4, res: 54, name: 'tre-nga-cam-tay' });
  },
};

// ---- 3. Mô hình nhân vật 3D (T-card & nhiều lớp không cắt xuyên, đã kiểm cardClips) -------------------------------
const T = 0.05;
const GAP = 0.045;
const SIDE = 0.025;
const PROFILE = -Math.PI / 2;

function addCard(parent, piece, paper, seed, { x = 0, y = 0, z = 0, ry = 0, back = 'mirror', name = '', cut = null } = {}) {
  const m = makeCard(piece[0], {
    paint: piece[1], paper, thickness: T, edgeWidth: 0.04, pxPerUnit: 56, seed, back, folds: [], geomPts: cut,
  });
  m.position.set(x, y, z);
  m.rotation.y = ry;
  m.name = name;
  parent.add(m);
  return m;
}

const behindZ = (piece, zFront) => zFront - T / 2 - GAP - extOf(piece).x1;

/** Người dân / Cậu bé Gióng / Mẹ Gióng / Thợ rèn (mô hình 3D T-card không cắt xuyên, khớp vai/hông quay quanh trục X). */
export function buildVillager3D(paper, {
  tunic = PALETTE.silkCream,
  pants = PALETTE.woodDark,
  headgear = 'none', // 'bun' | 'scarf' | 'hat' | 'none'
  hammer = false,
  noLegs = false,
  scale = 1.0,
  seed = 300,
} = {}) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);
  const Z = { hat: 0.18, face: 0.09, torso: 0, legs: -0.18 };

  const torsoF = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(tunic);
    D.rect(gg, -0.36, 0, 0.72, 1.24, 0.20);
    gg.fillStyle = ink(PALETTE.armorGold, 'print');
    D.rect(gg, -0.36, 0.50, 0.72, 0.09);
  }, { w: 0.9, h: 1.4, res: 64, name: 'torso' });
  const tx = extOf(torsoF);
  addCard(body, torsoF, paper, seed + 1, { y: 0.76, z: Z.torso, back: plainBack(shade(tunic, -0.08)), name: 'torso' });

  const torsoS = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(tunic, -0.08));
    D.rect(gg, -0.22, 0, 0.44, 1.20, 0.16);
  }, { w: 0.65, h: 1.35, res: 64, name: 'torso side' });
  const torsoSideZ = behindZ(torsoS, Z.torso);
  const torsoBackZ = Z.torso - T / 2 - GAP - 0.30;
  addCard(body, torsoS, paper, seed + 2, {
    y: 0.78, z: torsoSideZ, ry: PROFILE, name: 'torso side',
    cut: bandCut(torsoS[0], torsoBackZ - torsoSideZ, 9, 0),
  });

  const legF = (i) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(pants);
    D.rect(gg, -0.10, 0.14, 0.20, 0.78, 0.05);
    gg.fillStyle = ink('#3b2212');
    D.rect(gg, -0.11, 0, 0.22, 0.18, 0.06);
  }, { w: 0.38, h: 1.05, res: 64, name: `leg ${i}` });
  const legS = (i) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(pants, -0.08));
    D.rect(gg, -0.10, 0.14, 0.20, 0.78, 0.05);
    gg.fillStyle = ink('#3b2212');
    D.rect(gg, -0.10, 0, 0.26, 0.18, 0.06);
  }, { w: 0.48, h: 1.05, res: 64, name: `leg ${i} side` });

  const hipX = extOf(legF(0)).x1 + T / 2 + SIDE;
  const legs = noLegs ? [] : [-hipX, hipX].map((x, i) => {
    const hip = new THREE.Group();
    hip.position.set(x, 0.90, Z.legs);
    body.add(hip);
    const s = legS(i);
    addCard(hip, legF(i), paper, seed + 10 + i, { y: -0.92, name: `leg ${i}` });
    addCard(hip, s, paper, seed + 20 + i, { y: -0.92, z: behindZ(s, 0), ry: PROFILE, name: `leg ${i} side` });
    return hip;
  });

  const face = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.36, 0.34, 0.36);
    gg.fillStyle = ink(PALETTE.ink, 'print');
    D.ell(gg, -0.11, 0.36, 0.04, 0.05);
    D.ell(gg, 0.11, 0.36, 0.04, 0.05);
    D.rect(gg, -0.06, 0.18, 0.12, 0.03, 0.01);
  }, { w: 0.85, h: 0.85, res: 64, name: 'face' });
  addCard(body, face, paper, seed + 3, { y: 1.88, z: Z.face, back: plainBack(PALETTE.woodDark), name: 'face' });

  const headSide = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(PALETTE.skin, -0.05));
    D.ell(gg, 0, 0.36, 0.32, 0.36);
    gg.fillStyle = ink(PALETTE.woodDark);
    D.ell(gg, -0.11, 0.40, 0.22, 0.30);
  }, { w: 0.8, h: 0.85, res: 64, name: 'head side' });
  const headY = 1.88;
  const hatY = 2.40;
  const jacketTop = 0.76 + extOf(torsoF).y1;
  const headSideCut = bandCut(
    bandCut(headSide[0], jacketTop + GAP - headY, hatY - 0.24 - headY),
    extOf(headSide).x1 - 0.18, 9, 0,
  );
  addCard(body, headSide, paper, seed + 4, {
    y: headY, z: behindZ(headSide, Z.face), ry: PROFILE, name: 'head side',
    cut: headSideCut,
  });

  if (headgear !== 'none') {
    const hatPiece = drawnPiece((gg, ink) => {
      if (headgear === 'hat') {
        gg.fillStyle = ink(PALETTE.thatch);
        D.poly(gg, [[-0.54, 0], [0.54, 0], [0, 0.42]]);
        gg.fillStyle = ink(PALETTE.lacquer, 'print');
        D.rect(gg, -0.42, 0.04, 0.84, 0.06);
      } else if (headgear === 'scarf') {
        gg.fillStyle = ink(PALETTE.lacquer);
        D.rect(gg, -0.34, 0, 0.68, 0.26, 0.10);
      } else {
        gg.fillStyle = ink(PALETTE.woodDark);
        D.rect(gg, -0.32, 0, 0.64, 0.20, 0.08);
        D.ell(gg, 0, 0.28, 0.14, 0.13);
      }
    }, { w: 1.25, h: 0.6, res: 64, name: 'hat' });
    addCard(body, hatPiece, paper, seed + 5, { y: hatY, z: Z.hat, name: 'hat' });
    if (headgear === 'hat') {
      addCard(body, hatPiece, paper, seed + 6, { y: hatY, z: behindZ(hatPiece, Z.face), ry: PROFILE, name: 'hat side' });
    }
  }

  const armPiece = (sideCol, nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(sideCol);
    D.rect(gg, -0.09, 0.14, 0.18, 0.62, 0.08);
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.08, 0.09, 0.08);
  }, { w: 0.32, h: 0.90, res: 64, name: nm });
  const armSidePiece = (sideCol, nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(sideCol);
    D.rect(gg, -0.06, 0.14, 0.12, 0.36, 0.05);
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.08, 0.06, 0.07);
  }, { w: 0.24, h: 0.66, res: 64, name: nm });

  const shoulderX = tx.x1 + extOf(armPiece(tunic, 'arm')).x1 + SIDE;
  const arms = [-shoulderX, shoulderX].map((x, i) => {
    const sh = new THREE.Group();
    sh.position.set(x, 1.94, Z.torso);
    body.add(sh);
    const s = armSidePiece(shade(tunic, -0.08), `arm ${i} side`);
    addCard(sh, armPiece(tunic, `arm ${i}`), paper, seed + 30 + i, { y: -0.76, name: `arm ${i}` });
    addCard(sh, s, paper, seed + 40 + i, { y: -0.76, z: behindZ(s, 0), ry: PROFILE, name: `arm ${i} side` });
    return sh;
  });

  if (hammer) {
    const ham = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.wood);
      D.rect(gg, -0.05, 0, 0.10, 0.85, 0.03);
      gg.fillStyle = ink(PALETTE.ironDark);
      D.rect(gg, -0.24, 0.72, 0.48, 0.26, 0.06);
    }, { w: 0.7, h: 1.15, res: 64, name: 'hammer' });
    addCard(arms[1], ham, paper, seed + 50, { x: 0.11, y: -0.74, z: 0.08, ry: PROFILE, name: 'hammer' });
  }

  g.scale.setScalar(scale);
  g.userData.parts = { body, legs, arms };
  return g;
}

/** Tráng sĩ Thánh Gióng vươn vai khổng lồ (Hồi I). */
export function buildGiantGiong3D(paper, { seed = 360 } = {}) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);
  const Z = { hat: 0.22, face: 0.12, torso: 0, legs: -0.20, cape: -0.74 };

  const torsoF = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.lacquer);
    D.rect(gg, -0.52, 0, 1.04, 1.56, 0.24);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.rect(gg, -0.52, 0.56, 1.04, 0.16);
    D.ell(gg, 0, 1.05, 0.22, 0.22);
  }, { w: 1.25, h: 1.75, res: 60, name: 'giant torso' });
  const tx = extOf(torsoF);
  addCard(body, torsoF, paper, seed + 1, { y: 1.15, z: Z.torso, back: plainBack(PALETTE.lacquer), name: 'giant torso' });

  const torsoS = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(PALETTE.lacquer, -0.14));
    D.rect(gg, -0.26, 0, 0.52, 1.50, 0.18);
  }, { w: 0.75, h: 1.65, res: 60, name: 'giant torso side' });
  const tSideZ = behindZ(torsoS, Z.torso);
  const tBackZ = Z.torso - T / 2 - GAP - 0.36;
  addCard(body, torsoS, paper, seed + 2, {
    y: 1.16, z: tSideZ, ry: PROFILE, name: 'giant torso side',
    cut: bandCut(torsoS[0], tBackZ - tSideZ, 9, 0),
  });

  const legF = (i) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink('#4c2c1b');
    D.rect(gg, -0.14, 0.20, 0.28, 1.05, 0.06);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.rect(gg, -0.15, 0, 0.30, 0.24, 0.06);
  }, { w: 0.45, h: 1.38, res: 60, name: `giant leg ${i}` });
  const legS = (i) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink('#3b2013');
    D.rect(gg, -0.14, 0.20, 0.28, 1.05, 0.06);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.rect(gg, -0.12, 0, 0.34, 0.24, 0.06);
  }, { w: 0.56, h: 1.38, res: 60, name: `giant leg ${i} side` });
  const hipX = extOf(legF(0)).x1 + T / 2 + SIDE;
  [-hipX, hipX].forEach((x, i) => {
    const hip = new THREE.Group();
    hip.position.set(x, 1.24, Z.legs);
    body.add(hip);
    const s = legS(i);
    addCard(hip, legF(i), paper, seed + 10 + i, { y: -1.24, name: `giant leg ${i}` });
    addCard(hip, s, paper, seed + 20 + i, { y: -1.24, z: behindZ(s, 0), ry: PROFILE, name: `giant leg ${i} side` });
  });

  const face = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.44, 0.42, 0.44);
    gg.fillStyle = ink(PALETTE.ink, 'print');
    D.rect(gg, -0.24, 0.56, 0.16, 0.05);
    D.rect(gg, 0.08, 0.56, 0.16, 0.05);
    D.ell(gg, -0.14, 0.44, 0.05, 0.06);
    D.ell(gg, 0.14, 0.44, 0.05, 0.06);
  }, { w: 1.05, h: 1.05, res: 60, name: 'giant face' });
  addCard(body, face, paper, seed + 3, { y: 2.66, z: Z.face, back: plainBack(PALETTE.woodDark), name: 'giant face' });

  const crown = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.lacquer);
    D.rect(gg, -0.42, 0, 0.84, 0.30, 0.10);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.poly(gg, [[-0.22, 0.25], [0.22, 0.25], [0, 0.65]]);
  }, { w: 1.05, h: 0.8, res: 60, name: 'giant crown' });
  addCard(body, crown, paper, seed + 4, { y: 3.36, z: Z.hat, name: 'giant crown' });

  const armPiece = (nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.lacquer);
    D.rect(gg, -0.13, 0.20, 0.26, 0.88, 0.10);
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.12, 0.12, 0.12);
  }, { w: 0.42, h: 1.22, res: 60, name: nm });
  const armSidePiece = (nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.lacquer);
    D.rect(gg, -0.08, 0.20, 0.16, 0.52, 0.07);
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.12, 0.09, 0.10);
  }, { w: 0.30, h: 0.90, res: 60, name: nm });
  const shX = tx.x1 + extOf(armPiece('arm')).x1 + SIDE;
  const arms = [-shX, shX].map((x, i) => {
    const sh = new THREE.Group();
    sh.position.set(x, 2.52, Z.torso);
    sh.rotation.z = i === 0 ? -0.35 : 0.35;
    body.add(sh);
    const s = armSidePiece(`giant arm ${i} side`);
    addCard(sh, armPiece(`giant arm ${i}`), paper, seed + 30 + i, { y: -1.04, name: `giant arm ${i}` });
    addCard(sh, s, paper, seed + 40 + i, { y: -1.04, z: behindZ(s, 0), ry: PROFILE, name: `giant arm ${i} side` });
    return sh;
  });

  // Áo choàng son phía sau thân
  const cape = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.lacquer);
    D.poly(gg, [[-0.58, 1.80], [0.58, 1.80], [0.85, 0], [-0.85, 0]]);
    gg.fillStyle = ink(PALETTE.armorGold, 'print');
    D.rect(gg, -0.78, 0.08, 1.56, 0.10);
  }, { w: 1.9, h: 2.0, res: 54, name: 'giant cape' });
  addCard(body, cape, paper, seed + 5, { y: 0.82, z: Z.cape, back: plainBack('#8d281a'), name: 'giant cape' });

  g.userData.parts = { body, arms };
  return g;
}

/** Ngựa Sắt 3D đa lớp (Hồi II lò rèn: có thân kề hai mạn song song, 4 chân khớp xoay ngoài thân, giáp đồng & lửa phun). */
export function buildIronHorse3D(paper, { withRider = false, withFire = false, scale = 1.0, seed = 400 } = {}) {
  const g = new THREE.Group();
  const pivotBody = new THREE.Group(); // khớp chồm / phi quanh trọng tâm thân ngựa
  g.add(pivotBody);

  // Thân ngựa đặt đối xứng hai bên trục X = ±0.17 (khoảng cách 0.34 >> T=0.05) -> quay PROFILE (+x thành +z)
  const flankPiece = drawnPiece((gg, ink) => {
    // Đuôi, mình ngựa, cổ và đầu hướng +x (tức +z trong thế giới)
    gg.fillStyle = ink(PALETTE.ironDark);
    D.poly(gg, [[-1.55, 0.25], [-1.05, 0.92], [-0.90, 0.65], [-1.35, 0.10]]); // đuôi sắt
    gg.fillStyle = ink(PALETTE.iron);
    D.rect(gg, -1.08, 0.22, 2.08, 0.98, 0.38); // thân chính
    D.poly(gg, [[0.48, 0.72], [1.18, 0.62], [1.46, 1.65], [0.82, 1.72]]); // cổ
    D.poly(gg, [[0.86, 1.45], [1.86, 1.18], [1.74, 1.68], [1.16, 1.96], [0.82, 1.76]]); // đầu ngựa
    D.poly(gg, [[0.92, 1.82], [1.06, 2.18], [1.22, 1.82]]); // tai
    // Giáp yên đồng Đông Hồ
    gg.fillStyle = ink(PALETTE.armorGold);
    D.rect(gg, -0.48, 0.78, 0.96, 0.44, 0.14);
    gg.fillStyle = ink(PALETTE.lacquer);
    D.rect(gg, -0.32, 0.94, 0.64, 0.28, 0.08);
    // Mắt rực lửa & đinh tán in phẳng
    gg.fillStyle = ink(PALETTE.ember, 'print');
    D.ell(gg, 1.38, 1.56, 0.07, 0.06);
    gg.fillStyle = ink(PALETTE.ironLight, 'print');
    for (const dx of [-0.75, -0.55, 0.62, 0.80]) D.ell(gg, dx, 0.65, 0.045, 0.045);
  }, { w: 3.7, h: 2.5, res: 56, name: 'horse flank' });

  const FLANK_X = 0.17;
  const FLANK_Y = 0.92;
  addCard(pivotBody, flankPiece, paper, seed + 1, { x: -FLANK_X, y: FLANK_Y, ry: PROFILE, name: 'horse flank L' });
  addCard(pivotBody, flankPiece, paper, seed + 2, { x: FLANK_X, y: FLANK_Y, ry: PROFILE, name: 'horse flank R' });

  // Lớp sống lưng & bờm giữa thân ngựa (x=0, cách hai mạn ±0.17) để góc nhìn 45° từ trên xuống không bị rỗng ruột
  const maneSpine = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.ironDark);
    D.rect(gg, -1.02, 0.36, 1.92, 0.78, 0.28);
    D.poly(gg, [[0.55, 0.85], [1.18, 0.75], [1.40, 1.72], [0.80, 1.80]]);
    gg.fillStyle = ink(PALETTE.lacquer);
    D.rect(gg, -0.42, 0.86, 0.84, 0.36, 0.12);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.poly(gg, [[0.64, 1.62], [1.06, 2.02], [1.22, 1.88], [0.80, 1.44]]);
  }, { w: 3.1, h: 2.3, res: 54, name: 'horse spine' });
  addCard(pivotBody, maneSpine, paper, seed + 9, { x: 0, y: FLANK_Y, ry: PROFILE, name: 'horse spine' });

  // Mặt ức phía trước & khiên trán tách hẳn phía trước cổ/đầu ngựa (z > 1.46 + T/2 + GAP = 1.53)
  const chestFront = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.iron);
    D.rect(gg, -0.26, 0, 0.52, 0.85, 0.16);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.ell(gg, 0, 0.46, 0.16, 0.16);
  }, { w: 0.75, h: 1.05, res: 56, name: 'horse chest' });
  addCard(pivotBody, chestFront, paper, seed + 3, { y: 1.05, z: 1.56, name: 'horse chest' });

  const headFront = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.ironDark);
    D.poly(gg, [[-0.20, 0.60], [0.20, 0.60], [0.14, 0], [-0.14, 0]]);
    gg.fillStyle = ink(PALETTE.armorGold, 'print');
    D.rect(gg, -0.05, 0.15, 0.10, 0.36, 0.03);
  }, { w: 0.6, h: 0.75, res: 56, name: 'horse headfront' });
  addCard(pivotBody, headFront, paper, seed + 4, { y: 2.10, z: 1.96, name: 'horse headfront' });

  // 4 chân sắt trên khớp vai/hông tại x = ±0.29 (tách hẳn ngoài thân tại ±0.17: 0.29 - 0.17 = 0.12 >> T=0.05)
  const legPiece = (nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.iron);
    D.rect(gg, -0.11, 0.18, 0.22, 0.92, 0.07);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.rect(gg, -0.13, 0, 0.26, 0.22, 0.05);
  }, { w: 0.42, h: 1.25, res: 56, name: nm });

  const LEG_X = 0.29;
  const legSpecs = [
    { x: -LEG_X, y: 1.15, z: 0.68, nm: 'hleg FL' },
    { x: LEG_X, y: 1.15, z: 0.68, nm: 'hleg FR' },
    { x: -LEG_X, y: 1.15, z: -0.68, nm: 'hleg BL' },
    { x: LEG_X, y: 1.15, z: -0.68, nm: 'hleg BR' },
  ];
  const horseLegs = legSpecs.map((ls, i) => {
    const pv = new THREE.Group();
    pv.position.set(ls.x, ls.y, ls.z);
    pivotBody.add(pv);
    addCard(pv, legPiece(ls.nm), paper, seed + 10 + i, { y: -1.12, ry: PROFILE, name: ls.nm });
    return pv;
  });

  // Lửa phun từ mõm ngựa (gắn sát đầu ngựa tại z = 1.98, y = 2.08 và phun chếch xuống trước mặt)
  let fireGroup = null;
  if (withFire) {
    fireGroup = new THREE.Group();
    fireGroup.position.set(0, 2.08, 1.98);
    pivotBody.add(fireGroup);
    const makeFlame = (wF, lF, colA, colB, sOff) => {
      const [fPts, baseP] = drawnPiece((gg, ink) => {
        gg.fillStyle = ink(colA);
        fillLeaf(gg, 0, 0, lF, Math.PI / 2, 0.38);
        gg.fillStyle = ink(colB, 'print');
        fillLeaf(gg, 0, lF * 0.10, lF * 0.68, Math.PI / 2, 0.26);
      }, { w: wF + 0.5, h: lF + 0.4, res: 56, name: 'horse fire' });
      const paint = (P) => {
        baseP(P);
        P.glow((gc) => {
          gc.beginPath();
          gc.arc(0, P.box.y0 + P.box.h * 0.45, P.box.w * 0.35, 0, Math.PI * 2);
          gc.fill();
        });
      };
      return makeCard(fPts, { paint, paper, thickness: 0.04, edgeWidth: 0.03, pxPerUnit: 56, seed: seed + sOff, back: 'mirror', folds: ['bottom'] });
    };
    const f1 = makeFlame(1.05, 1.95, PALETTE.flame, PALETTE.ember, 61);
    f1.name = 'horse fire 1';
    f1.rotation.x = Math.PI * 0.44;
    f1.position.set(-0.04, 0, 0.04);
    const f2 = makeFlame(0.82, 1.55, PALETTE.ember, '#fff3b8', 62);
    f2.name = 'horse fire 2';
    f2.rotation.x = Math.PI * 0.44;
    f2.position.set(0.05, 0.14, 0.10);
    fireGroup.add(f1, f2);
    fireGroup.visible = false;
  }

  // Kỵ sĩ Thánh Gióng mặc giáp sắt cưỡi trên lưng ngựa (tách tầng Y & X hoàn toàn để không cắt vào ngựa)
  let riderParts = null;
  if (withRider) {
    const rider = new THREE.Group();
    rider.position.set(0, 2.22, 0.02); // yên ngựa cao tới y=2.14; đặt kỵ sĩ cao hơn để không chạm thân ngựa
    pivotBody.add(rider);

    // Chân người cưỡi kẹp ngoài thân ngựa ở x = ±0.43 (cách chân ngựa ±0.29 và ngoài mép thân giáp ±0.35)
    const rLeg = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.ironDark);
      D.rect(gg, -0.11, 0.12, 0.22, 0.72, 0.06);
      gg.fillStyle = ink(PALETTE.armorGold);
      D.rect(gg, -0.10, 0, 0.28, 0.18, 0.05);
    }, { w: 0.45, h: 0.98, res: 56, name: 'rider leg' });
    [-0.43, 0.43].forEach((rx, i) => {
      addCard(rider, rLeg, paper, seed + 70 + i, { x: rx, y: -0.78, ry: PROFILE, name: `rider leg ${i}` });
    });

    // Thân giáp sắt Thánh Gióng (nửa rộng 0.35 < 0.40 nên không chạm chân ở ±0.43)
    const rTorsoF = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.iron);
      D.rect(gg, -0.35, 0, 0.70, 1.12, 0.16);
      gg.fillStyle = ink(PALETTE.lacquer);
      D.rect(gg, -0.31, 0.12, 0.62, 0.26, 0.06);
      gg.fillStyle = ink(PALETTE.armorGold);
      D.ell(gg, 0, 0.68, 0.19, 0.19);
    }, { w: 0.90, h: 1.28, res: 58, name: 'rider torso' });
    addCard(rider, rTorsoF, paper, seed + 73, { y: 0.04, z: 0.06, back: plainBack(PALETTE.ironDark), name: 'rider torso' });

    const rTorsoS = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.ironDark);
      D.rect(gg, -0.22, 0, 0.44, 1.08, 0.16);
      gg.fillStyle = ink(PALETTE.armorGold, 'print');
      D.rect(gg, -0.18, 0.56, 0.36, 0.10);
    }, { w: 0.65, h: 1.24, res: 58, name: 'rider torso side' });
    const rtSideZ = behindZ(rTorsoS, 0.06);
    addCard(rider, rTorsoS, paper, seed + 74, {
      y: 0.04, z: rtSideZ, ry: PROFILE, name: 'rider torso side',
      cut: bandCut(rTorsoS[0], 0.06 - T / 2 - GAP - 0.32 - rtSideZ, 9, 0),
    });

    // Mặt & mũ sắt có mào đỏ
    const rFace = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.skin);
      D.ell(gg, 0, 0.32, 0.32, 0.34);
      gg.fillStyle = ink(PALETTE.ink, 'print');
      D.ell(gg, -0.10, 0.32, 0.04, 0.05);
      D.ell(gg, 0.10, 0.32, 0.04, 0.05);
    }, { w: 0.85, h: 0.85, res: 58, name: 'rider face' });
    addCard(rider, rFace, paper, seed + 75, { y: 1.22, z: 0.15, back: plainBack(PALETTE.ironDark), name: 'rider face' });

    const rHelmet = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.iron);
      D.poly(gg, [[-0.36, 0], [0.36, 0], [0.28, 0.36], [-0.28, 0.36]]);
      gg.fillStyle = ink(PALETTE.lacquer);
      D.poly(gg, [[-0.12, 0.32], [0.12, 0.32], [0, 0.72]]);
      gg.fillStyle = ink(PALETTE.armorGold, 'print');
      D.rect(gg, -0.34, 0.04, 0.68, 0.08);
    }, { w: 0.95, h: 0.90, res: 58, name: 'rider helmet' });
    addCard(rider, rHelmet, paper, seed + 76, { y: 1.60, z: 0.24, name: 'rider helmet' });
    addCard(rider, rHelmet, paper, seed + 77, { y: 1.60, z: behindZ(rHelmet, 0.15), ry: PROFILE, name: 'rider helmet side' });

    // Áo choàng son phấp phới phía sau lưng kỵ sĩ (tách xa yên ngựa & đuôi ngựa)
    const rCapePivot = new THREE.Group();
    rCapePivot.position.set(0, 1.15, -0.50);
    rider.add(rCapePivot);
    const rCapeUp = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.lacquer);
      D.poly(gg, [[-0.38, 1.15], [0.38, 1.15], [0.56, 0], [-0.56, 0]]);
      gg.fillStyle = ink(PALETTE.armorGold, 'print');
      D.rect(gg, -0.50, 0.08, 1.00, 0.09);
    }, { w: 1.35, h: 1.32, res: 54, name: 'rider cape' });
    const capeMesh = addCard(rCapePivot, rCapeUp, paper, seed + 78, { y: -1.15, back: plainBack('#8e2618'), name: 'rider cape' });
    void capeMesh;
    rCapePivot.rotation.x = 0.25; // xoay quanh khớp vai để vạt dưới bay ra sau (-z), không chạm thân trên

    // Hai tay đặt ngoài thân tại x = ±0.53 (cách chân ±0.43 là 0.10 >> T)
    const rArm = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.iron);
      D.rect(gg, -0.10, 0.14, 0.20, 0.68, 0.08);
      gg.fillStyle = ink(PALETTE.skin);
      D.ell(gg, 0, 0.08, 0.09, 0.08);
    }, { w: 0.36, h: 0.95, res: 56, name: 'rider arm' });

    const leftArm = new THREE.Group();
    leftArm.position.set(0.53, 1.08, 0.06);
    rider.add(leftArm);
    addCard(leftArm, rArm, paper, seed + 79, { y: -0.78, ry: PROFILE, name: 'rider arm L' });

    const rightArm = new THREE.Group();
    rightArm.position.set(-0.53, 1.08, 0.06);
    rider.add(rightArm);
    addCard(rightArm, rArm, paper, seed + 80, { y: -0.78, ry: PROFILE, name: 'rider arm R' });

    // Roi sắt gắn ở mặt ngoài tay phải (x = -0.11)
    const whipPiece = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.ironDark);
      D.rect(gg, -0.06, 0, 0.12, 1.65, 0.03);
      gg.fillStyle = ink(PALETTE.armorGold);
      D.rect(gg, -0.09, 0.12, 0.18, 0.14, 0.04);
    }, { w: 0.35, h: 1.85, res: 56, name: 'iron whip' });
    const whipMesh = addCard(rightArm, whipPiece, paper, seed + 81, { x: -0.11, y: -0.68, z: 0.10, ry: PROFILE, name: 'iron whip' });
    whipMesh.rotation.x = 0.55;

    // Khóm tre đằng ngà cầm tay phải (x = -0.21, ẩn cho đến giây 17.4 rồi vung quét giặc Ân)
    const bambooPiece = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.ivoryBamboo);
      D.rect(gg, -0.09, 0, 0.18, 2.55, 0.04);
      gg.fillStyle = ink('#9d6a22', 'print');
      for (let yy = 0.4; yy < 2.3; yy += 0.52) D.rect(gg, -0.10, yy, 0.20, 0.05);
      gg.fillStyle = ink(PALETTE.ivoryLeaf);
      fillLeaf(gg, 0.06, 2.15, 0.85, 0.45, 0.25);
      fillLeaf(gg, -0.06, 2.22, 0.80, Math.PI - 0.45, 0.25);
      fillLeaf(gg, 0, 2.40, 0.78, Math.PI / 2, 0.26);
    }, { w: 1.75, h: 3.35, res: 52, name: 'bamboo weapon' });
    const bambooMesh = addCard(rightArm, bambooPiece, paper, seed + 82, { x: -0.21, y: -0.68, z: 0.12, ry: PROFILE, name: 'bamboo weapon' });
    bambooMesh.rotation.x = 0.45;
    bambooMesh.visible = false;

    riderParts = { rider, cape: rCapePivot, leftArm, rightArm, whipMesh, bambooMesh };
  }

  g.scale.setScalar(scale);
  g.userData.parts = { pivotBody, horseLegs, fireGroup, riderParts };
  return g;
}

/** Sứ giả nhà Hùng cưỡi ngựa sứ mang cờ triều đình (Hồi I). */
export function buildEnvoy3D(paper, { scale = 1.0, seed = 450 } = {}) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);

  const horseFlank = drawnPiece((gg, ink) => {
    gg.fillStyle = ink('#e8dcc0');
    D.rect(gg, -0.95, 0.18, 1.85, 0.82, 0.32);
    D.poly(gg, [[0.45, 0.60], [1.05, 0.52], [1.28, 1.38], [0.75, 1.44]]);
    D.poly(gg, [[0.78, 1.24], [1.55, 1.04], [1.45, 1.44], [0.96, 1.62]]);
    gg.fillStyle = ink('#c2b18c');
    D.poly(gg, [[-1.30, 0.22], [-0.92, 0.78], [-0.80, 0.56], [-1.14, 0.10]]);
    gg.fillStyle = ink(PALETTE.lacquer);
    D.rect(gg, -0.42, 0.68, 0.84, 0.34, 0.10);
  }, { w: 3.1, h: 2.0, res: 56, name: 'envoy horse' });
  addCard(body, horseFlank, paper, seed + 1, { x: -0.15, y: 0.80, ry: PROFILE, name: 'envoy horse L' });
  addCard(body, horseFlank, paper, seed + 2, { x: 0.15, y: 0.80, ry: PROFILE, name: 'envoy horse R' });

  const legP = drawnPiece((gg, ink) => {
    gg.fillStyle = ink('#ddd0b2');
    D.rect(gg, -0.09, 0.14, 0.18, 0.76, 0.05);
    gg.fillStyle = ink(PALETTE.woodDark);
    D.rect(gg, -0.10, 0, 0.20, 0.16, 0.04);
  }, { w: 0.35, h: 1.05, res: 56, name: 'envoy leg' });
  const hLegs = [
    [-0.26, 0.96, 0.58], [0.26, 0.96, 0.58],
    [-0.26, 0.96, -0.58], [0.26, 0.96, -0.58],
  ].map(([x, y, z], i) => {
    const pv = new THREE.Group();
    pv.position.set(x, y, z);
    body.add(pv);
    addCard(pv, legP, paper, seed + 10 + i, { y: -0.92, ry: PROFILE, name: `envoy leg ${i}` });
    return pv;
  });

  // Sứ giả áo gấm đỏ vàng ngồi trên lưng ngựa (tách cao khỏi lưng ngựa + chân kẹp hai bên ở x = ±0.36)
  const rider = buildVillager3D(paper, { tunic: PALETTE.lacquer, pants: PALETTE.armorGold, headgear: 'hat', noLegs: true, scale: 0.88, seed: seed + 30 });
  rider.position.set(0, 1.24, 0);
  body.add(rider);

  const eLeg = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.armorGold);
    D.rect(gg, -0.09, 0.10, 0.18, 0.58, 0.05);
    gg.fillStyle = ink(PALETTE.woodDark);
    D.rect(gg, -0.09, 0, 0.22, 0.14, 0.04);
  }, { w: 0.36, h: 0.80, res: 56, name: 'envoy rider leg' });
  [-0.36, 0.36].forEach((lx, i) => {
    addCard(body, eLeg, paper, seed + 45 + i, { x: lx, y: 1.22, z: 0.04, ry: PROFILE, name: `envoy rider leg ${i}` });
  });

  // Cờ lệnh nhà Hùng dựng tách hẳn phía sau yên & ngoài cánh tay trái
  const flag = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.wood);
    D.rect(gg, -0.05, 0, 0.10, 2.25, 0.02);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.poly(gg, [[0.03, 2.15], [0.95, 1.92], [0.65, 1.65], [0.92, 1.44], [0.03, 1.36]]);
    gg.fillStyle = ink(PALETTE.lacquer, 'print');
    D.ell(gg, 0.38, 1.76, 0.14, 0.12);
  }, { w: 2.1, h: 2.45, res: 54, name: 'envoy banner' });
  addCard(body, flag, paper, seed + 50, { x: -0.32, y: 1.80, z: -1.05, ry: PROFILE, name: 'envoy banner' });

  g.scale.setScalar(scale);
  g.userData.parts = { body, hLegs, rider };
  return g;
}

/** Bộ giáp sắt & mũ sắt Gióng cởi lại trên đỉnh Sóc Sơn (Hồi IV). */
export function buildArmorRelic3D(paper, { seed = 500 } = {}) {
  const [pts, paint] = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.stoneDark);
    D.rect(gg, -0.75, 0, 1.50, 0.25, 0.06);
    gg.fillStyle = ink(PALETTE.iron);
    D.rect(gg, -0.50, 0.22, 1.00, 1.05, 0.16);
    gg.fillStyle = ink(PALETTE.lacquer);
    D.rect(gg, -0.45, 0.34, 0.90, 0.24, 0.06);
    gg.fillStyle = ink(PALETTE.ironDark);
    D.poly(gg, [[-0.36, 1.24], [0.36, 1.24], [0.26, 1.65], [-0.26, 1.65]]);
    gg.fillStyle = ink(PALETTE.armorGold);
    D.ell(gg, 0, 0.85, 0.18, 0.18);
    D.poly(gg, [[-0.10, 1.62], [0.10, 1.62], [0, 1.96]]);
  }, { w: 1.85, h: 2.15, res: 58, name: 'giap-sat-de-lai' });
  return [pts, (P) => { paint(P); P.felt(0.8); }];
}
