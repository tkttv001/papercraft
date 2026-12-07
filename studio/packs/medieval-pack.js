// Reusable Season 1 Medieval Papercraft Asset Pack (22+ layered-collage 3D builders).
// Designed strictly around SKILL.md laws: matte card thickness, warm cut edges, zero cardClips, no copied example hexes.
import * as THREE from 'three';
import * as P2 from 'papercraft/lib/paperkit-2d.js';
import {
  makeCard, crossCard, boxFold, prismFold, platform, layeredCard, fanCard,
} from 'papercraft/lib/paperkit-3d.js';

export const PALETTE = {
  stock: '#f4efe2',
  ground: '#dfd7c3',
  meadowA: '#c8c4a6',
  meadowB: '#d6cfb4',
  stonePath: '#e8dec5',
  wheatField: '#d7bd79',
  lavenderField: '#b7a6c2',

  water: '#5f858d',
  waterDeep: '#3e626c',
  waterFoam: '#efe7d2',

  limestone: '#c9bfa8',
  limestoneDark: '#a69b84',
  limestoneLight: '#dfd6c2',
  slateRoof: '#5d5472',
  slateRoofLight: '#776c8e',
  terracotta: '#b65b3d',
  terracottaDark: '#8c4028',
  plaster: '#e6dcc4',
  oak: '#5e3d24',
  oakDark: '#3f2816',

  occitanRed: '#a83b32',
  gold: '#d69b3a',
  frankBlue: '#3b4e6b',
  frankCrimson: '#7e332d',
  iron: '#586470',
  ironDark: '#3a434d',
  straw: '#d8b664',
  strawDark: '#b38e3c',

  cypress: '#4b6344',
  cypressDark: '#354830',
  olive: '#687d52',
  oliveLight: '#889968',
  lavender: '#8c6fa3',
  lavenderDark: '#6b5282',

  skin: '#edd0ad',
  ember: '#ffba4c',
  flame: '#e25c28',
  ink: '#2d2219',
  shadowDay: '#8b5b38',
  shadowNight: '#242d5e',
};

const D = P2.draw2;
const { shade, mix, rgba, shape, fillLeaf, fillLimb, scallopTiles, drawnPiece, roughen } = P2;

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
  P.gradient(shade(col, 0.08), shade(col, -0.10), 0.5);
  P.felt(0.75);
  P.innerShade(shade(col, -0.5), { alpha: 0.25, blurPx: 8 });
};

// ===============================================================================================================
// 1. LANDSCAPE & FLORA (6 builders)
// ===============================================================================================================

/** 1. Mediterranean cypress tree (slotted crossCard). */
export function makeCypressSpec(seed = 1, { height = 8.8 } = {}) {
  const r = P2.rng(seed);
  const w = height * 0.34;
  const [pts, paint] = drawnPiece((g, ink) => {
    g.fillStyle = ink(PALETTE.oakDark);
    D.rect(g, -w * 0.22, 0, w * 0.44, height * 0.22, 0.04);
    g.fillStyle = ink(PALETTE.cypressDark);
    D.ell(g, 0, height * 0.50, w * 0.48, height * 0.38);
    g.fillStyle = ink(PALETTE.cypress);
    D.ell(g, -w * 0.08, height * 0.48, w * 0.42, height * 0.34);
    D.ell(g, w * 0.05, height * 0.68, w * 0.32, height * 0.24);
    g.fillStyle = ink(PALETTE.olive);
    for (let i = 0; i < 6; i++) {
      const yy = height * (0.26 + i * 0.11);
      const ww = w * (0.38 - i * 0.04) * (0.9 + r() * 0.2);
      D.ell(g, (i % 2 ? -1 : 1) * w * 0.10, yy, ww, height * 0.09);
    }
    g.fillStyle = ink(PALETTE.oliveLight, 'print');
    for (let i = 0; i < 8; i++) {
      fillLeaf(g, (r() - 0.5) * w * 0.45, height * (0.30 + r() * 0.52), height * 0.10, Math.PI * 0.45 + (r() - 0.5) * 0.6, 0.32);
    }
  }, { w: w + 0.6, h: height + 0.3, res: 54, name: 'cypress' });
  return [pts, (P) => { paint(P); P.felt(0.85); }];
}

/** 2. Occitan olive tree with gnarled trunk and silvery-olive layered foliage (slotted crossCard). */
export function makeOliveTreeSpec(seed = 2, { height = 6.8 } = {}) {
  const r = P2.rng(seed);
  const w = height * 0.88;
  const [pts, paint] = drawnPiece((g, ink) => {
    g.fillStyle = ink(PALETTE.oak);
    fillLimb(g, -w * 0.06, 0, -w * 0.04, height * 0.24, 0, height * 0.48, w * 0.22, w * 0.14);
    fillLimb(g, 0, height * 0.36, -w * 0.12, height * 0.48, -w * 0.22, height * 0.60, w * 0.12, w * 0.07);
    fillLimb(g, 0, height * 0.38, w * 0.14, height * 0.48, w * 0.24, height * 0.58, w * 0.12, w * 0.07);

    g.fillStyle = ink(PALETTE.cypressDark);
    D.ell(g, -w * 0.18, height * 0.62, w * 0.26, height * 0.20);
    D.ell(g, w * 0.18, height * 0.60, w * 0.26, height * 0.19);
    g.fillStyle = ink(PALETTE.olive);
    D.ell(g, 0, height * 0.72, w * 0.34, height * 0.23);
    D.ell(g, -w * 0.22, height * 0.66, w * 0.22, height * 0.17);
    D.ell(g, w * 0.22, height * 0.64, w * 0.22, height * 0.17);
    g.fillStyle = ink(PALETTE.oliveLight);
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) * Math.PI * 2;
      const rx = Math.cos(a) * w * (0.14 + r() * 0.18);
      const ry = height * 0.68 + Math.sin(a) * height * (0.08 + r() * 0.10);
      fillLeaf(g, rx, ry, w * 0.14, a + (r() - 0.5) * 0.5, 0.34);
    }
    g.fillStyle = ink('#b8c39b', 'print');
    for (let i = 0; i < 7; i++) {
      D.ell(g, (r() - 0.5) * w * 0.45, height * (0.58 + r() * 0.22), w * 0.04, w * 0.03);
    }
  }, { w: w + 1.8, h: height + 1.4, res: 54, name: 'olive-tree' });
  return [pts, (P) => { paint(P); P.felt(0.85); }];
}

/** 3. Occitan lavender and rosemary hedge mound (flat facing card or fanCard). */
export function makeLavenderSpec(seed = 3, { w = 3.8, h = 1.85 } = {}) {
  const r = P2.rng(seed);
  const pts = roughen(shape.mound(r, { w, h, lobes: 7, depth: 0.16 }), r).map(([x, y]) => [x, y < 0.03 ? 0 : y]);
  const paint = (P) => {
    const { box } = P;
    P.gradient(shade(PALETTE.olive, 0.10), shade(PALETTE.cypressDark, -0.10), 0.5);
    P.felt(0.9);
    P.layer((g) => {
      for (let i = 0; i < 10; i++) {
        const lx = box.x0 + box.w * (0.12 + (i / 9) * 0.76) + (r() - 0.5) * 0.18;
        const ly = box.y0 + box.h * (0.35 + (i % 3) * 0.14);
        D.ell(g, lx, ly, box.w * 0.09, box.h * 0.24);
      }
    }, PALETTE.lavenderDark, { lip: 0.7, depth: 0.75 });
    P.layer((g) => {
      for (let i = 0; i < 12; i++) {
        const lx = box.x0 + box.w * (0.10 + (i / 11) * 0.80);
        const ly = box.y0 + box.h * (0.48 + (i % 2) * 0.16);
        D.ell(g, lx, ly, box.w * 0.075, box.h * 0.20);
      }
    }, PALETTE.lavender, { lip: 0.8, depth: 0.7 });
    P.draw((g) => {
      g.fillStyle = '#c9b4d8';
      for (let i = 0; i < 12; i++) {
        D.ell(g, box.x0 + box.w * (0.12 + r() * 0.76), box.y0 + box.h * (0.50 + r() * 0.28), box.w * 0.03, box.h * 0.05);
      }
    });
    P.innerShade(PALETTE.cypressDark, { alpha: 0.30, blurPx: 8 });
  };
  return [pts, paint];
}

/** 4. Golden wheat bundle cluster (tied harvest sheaves or field crop). */
export function makeWheatClusterSpec(seed = 4, { w = 3.2, h = 2.1 } = {}) {
  const r = P2.rng(seed);
  const pts = roughen(shape.mound(r, { w, h, lobes: 6, depth: 0.14 }), r).map(([x, y]) => [x, y < 0.03 ? 0 : y]);
  const paint = (P) => {
    const { box } = P;
    P.gradient(shade(PALETTE.straw, 0.12), shade(PALETTE.strawDark, -0.15), 0.5);
    P.felt(0.95);
    P.marks('hatch', { color: PALETTE.oak, alpha: 0.35, size: 0.06, angle: 0.22 });
    P.layer((g) => {
      for (let i = -3; i <= 3; i++) {
        const x = (box.x0 + box.x1) / 2 + i * box.w * 0.11;
        fillLeaf(g, x, box.y0 + box.h * 0.28, box.h * 0.55, Math.PI / 2 - i * 0.09, 0.18);
      }
    }, '#e8cb7a', { lip: 0.7, depth: 0.65 });
    P.layer((g) => g.fillRect(box.x0 + box.w * 0.15, box.y0 + box.h * 0.22, box.w * 0.70, box.h * 0.08),
      PALETTE.occitanRed, { lip: 0.6, depth: 0.6 });
    P.innerShade(PALETTE.oakDark, { alpha: 0.30, blurPx: 8 });
  };
  return [pts, paint];
}

/** 5. Limestone outcrop rock with Mediterranean moss patches. */
export function makeLimestoneRockSpec(seed = 5, { w = 4.0, h = 2.2 } = {}) {
  const r = P2.rng(seed);
  const pts = roughen(shape.mound(r, { w, h, lobes: 4, depth: 0.14 }), r, { amp: 0.035 }).map(([x, y]) => [x, y < 0.03 ? 0 : y]);
  const paint = (P) => {
    const { box } = P;
    P.gradient(PALETTE.limestoneLight, PALETTE.limestoneDark, 0.42);
    P.felt(0.95);
    P.layer([
      [box.x0 + box.w * 0.18, box.y0],
      [box.x0 + box.w * 0.50, box.y0 + box.h * 0.80],
      [box.x0 + box.w * 0.76, box.y0 + box.h * 0.32],
      [box.x0 + box.w * 0.85, box.y0],
    ], shade(PALETTE.limestoneDark, -0.12), { lip: 0.65, depth: 0.8 });
    P.layer(
      shape.mound(P2.rng(seed + 19), { w: box.w * 0.52, h: box.h * 0.24, lobes: 5, depth: 0.2 })
        .map(([x, y]) => [x + box.x0 + box.w * 0.38, box.y1 - box.h * 0.24 + y]),
      PALETTE.olive,
      { rim: 0.6, lip: 0.6 },
    );
    P.innerShade(PALETTE.oakDark, { alpha: 0.32, blurPx: 8 });
  };
  return [pts, paint];
}

/** 6. Layered Occitan valley rolling hills stack (4 stepped sail layers along far border). */
export function buildValleyHillsStack(H, cx, cz, { tones = ['#899684', '#9aa68f', '#aeb598', '#c1c2a5'], seed = 80 } = {}) {
  const layers = [];
  for (let k = 0; k < tones.length; k++) {
    const r = P2.rng(seed + k * 23);
    const w = 82 - k * 5.0;
    const h = 16.5 - k * 2.1;
    const pts = roughen(shape.hill(r, { w, h, bumps: 3 + (k % 2) }), r).map(([x, y]) => [x, y < 0.05 ? 0 : y]);
    const col = tones[k];
    const paint = (P) => {
      const { box, pts: ppts, U } = P;
      P.gradient(shade(col, 0.12), shade(col, -0.12), 0.15);
      P.felt(0.75);
      P.layer((g) => {
        g.beginPath();
        let on = false;
        for (const [x, y] of ppts) {
          if (y < box.y0 + 1e-4) { on = false; continue; }
          if (!on) { g.moveTo(x, y); on = true; } else g.lineTo(x, y);
        }
        g.lineWidth = U * 0.12;
        g.stroke();
      }, shade(col, 0.28), { rim: 0, lip: 0.6, shadow: 0.5, shade: 0 });
      P.marks('hatch', { color: shade(col, -0.25), alpha: 0.22, size: 0.08, angle: 0.12 });
      P.innerShade(shade(col, -0.5), { alpha: 0.26, blurPx: 12 });
    };
    layers.push({ pts, paint, d: k * 2.3, dx: (k % 2 ? -1.5 : 1.5) });
  }
  return H.stack(cx, cz, layers, { yaw: 0, sway: 0.06, res: 0.70 });
}

// ===============================================================================================================
// 2. CIVILIAN TOWN & ECONOMY (4 builders)
// ===============================================================================================================

function paintTimberPlasterWall({ door = true, windows = 2, glow = true, hearth = false, bakery = false } = {}) {
  return (P) => {
    const { box, U } = P;
    const cx = (box.x0 + box.x1) / 2;
    P.gradient(shade(PALETTE.plaster, 0.06), shade(PALETTE.limestone, -0.08), 0.5);
    P.felt(0.92);
    P.marks('hatch', { color: PALETTE.ink, alpha: 0.14, size: 0.12, angle: 0.1 });
    P.layer((g) => g.fillRect(box.x0 - 0.08, box.y0 - 0.05, box.w + 0.16, box.h * 0.23 + 0.05),
      PALETTE.limestoneDark, { lip: 0.7, depth: 0.7 });
    P.draw((g) => {
      g.strokeStyle = rgba(PALETTE.ink, 0.42);
      g.lineWidth = Math.max(1.2, U * 0.025);
      for (let i = 1; i <= 4; i++) {
        const bx = box.x0 + (box.w * i) / 5;
        g.beginPath(); g.moveTo(bx, box.y0); g.lineTo(bx, box.y0 + box.h * 0.22); g.stroke();
      }
      g.beginPath(); g.moveTo(box.x0, box.y0 + box.h * 0.11); g.lineTo(box.x1, box.y0 + box.h * 0.11); g.stroke();
    });
    P.layer((g) => {
      const bw = Math.max(0.08, box.w * 0.07);
      g.fillRect(box.x0 + box.w * 0.06, box.y0 + box.h * 0.20, bw, box.h * 0.74);
      g.fillRect(box.x1 - box.w * 0.06 - bw, box.y0 + box.h * 0.20, bw, box.h * 0.74);
      g.fillRect(box.x0, box.y0 + box.h * 0.52, box.w, bw * 0.95);
      g.fillRect(box.x0, box.y0 + box.h * 0.86, box.w, bw * 0.95);
    }, PALETTE.oakDark, { lip: 0.65, depth: 0.7 });
    P.draw((g) => {
      g.strokeStyle = rgba(PALETTE.ink, 0.52);
      g.lineWidth = Math.max(1.4, U * 0.03);
      g.beginPath();
      g.moveTo(box.x0 + box.w * 0.08, box.y0 + box.h * 0.52);
      g.lineTo(box.x0 + box.w * 0.22, box.y0 + box.h * 0.86);
      g.moveTo(box.x1 - box.w * 0.08, box.y0 + box.h * 0.52);
      g.lineTo(box.x1 - box.w * 0.22, box.y0 + box.h * 0.86);
      g.stroke();
    });

    if (hearth) {
      const hw = box.w * 0.36;
      const hh = box.h * 0.52;
      P.layer((g) => {
        g.beginPath();
        g.moveTo(cx - hw * 0.55, box.y0);
        g.lineTo(cx - hw * 0.55, box.y0 + hh * 0.62);
        g.arc(cx, box.y0 + hh * 0.62, hw * 0.55, Math.PI, 0, true);
        g.lineTo(cx + hw * 0.55, box.y0);
        g.closePath();
        g.fill();
      }, PALETTE.ironDark, { lip: 0.75 });
      P.draw((g) => {
        const gr = g.createRadialGradient(cx, box.y0 + hh * 0.36, 0, cx, box.y0 + hh * 0.36, hw * 0.44);
        gr.addColorStop(0, '#fff2ba');
        gr.addColorStop(0.55, PALETTE.ember);
        gr.addColorStop(1, bakery ? '#cc4d24' : PALETTE.flame);
        g.fillStyle = gr;
        g.beginPath();
        g.arc(cx, box.y0 + hh * 0.40, hw * 0.32, 0, Math.PI * 2);
        g.fill();
      });
      P.glow((gc) => {
        gc.beginPath();
        gc.arc(cx, box.y0 + hh * 0.40, hw * 0.30, 0, Math.PI * 2);
        gc.fill();
      });
    } else {
      if (door) {
        const dw = box.w * 0.22;
        const dh = box.h * 0.46;
        const dx = cx - box.w * 0.16;
        P.layer((g) => {
          g.beginPath();
          g.moveTo(dx - dw / 2, box.y0);
          g.lineTo(dx - dw / 2, box.y0 + dh * 0.72);
          g.arc(dx, box.y0 + dh * 0.72, dw / 2, Math.PI, 0, true);
          g.lineTo(dx + dw / 2, box.y0);
          g.closePath();
          g.fill();
        }, PALETTE.oakDark, { lip: 0.7 });
        P.draw((g) => {
          g.strokeStyle = rgba(PALETTE.gold, 0.55);
          g.lineWidth = U * 0.015;
          g.beginPath();
          g.moveTo(dx - dw * 0.36, box.y0 + dh * 0.42);
          g.lineTo(dx + dw * 0.36, box.y0 + dh * 0.42);
          g.stroke();
        });
      }
      for (let i = 0; i < windows; i++) {
        const wx = door ? cx + box.w * (0.16 + i * 0.18) : cx + (i - (windows - 1) / 2) * box.w * 0.34;
        const wy = box.y0 + box.h * 0.56;
        const ww = box.w * 0.15;
        const wh = box.h * 0.22;
        P.layer((g) => g.fillRect(wx - ww * 0.65, wy - wh * 0.15, ww * 1.3, wh * 1.3), PALETTE.oak, { lip: 0.65 });
        P.draw((g) => {
          g.fillStyle = glow ? PALETTE.ember : '#b98f52';
          g.fillRect(wx - ww / 2, wy, ww, wh);
          g.fillStyle = PALETTE.oakDark;
          g.fillRect(wx - ww * 0.05, wy, ww * 0.10, wh);
          g.fillRect(wx - ww / 2, wy + wh * 0.46, ww, wh * 0.08);
        });
        if (glow) P.glow((gc) => gc.fillRect(wx - ww / 2, wy, ww, wh));
      }
    }
    P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 10 });
  };
}

function paintTerracottaRoof(P) {
  const { box } = P;
  P.gradient(shade(PALETTE.terracotta, 0.10), shade(PALETTE.terracottaDark, -0.16), 0.45);
  P.felt(0.9);
  scallopTiles(P, box, { color: PALETTE.terracotta, rows: 6 });
  P.layer((g) => g.fillRect(box.x0 - 0.1, box.y1 - box.h * 0.11, box.w + 0.2, box.h * 0.13), PALETTE.terracottaDark, { lip: 0.75 });
  P.innerShade(PALETTE.ink, { alpha: 0.32, blurPx: 8 });
}

/** 7. Half-timbered medieval Occitan cottage with terracotta roof & stone chimney (boxFold). */
export function buildMedievalCottage({ w = 4.8, d = 3.8, wallH = 3.0, roofH = 2.1, paper, seed = 61, print = {} } = {}) {
  const g = boxFold({
    w, d, wallH, roofH, overhang: 0.30, paper, seed, print,
    paints: {
      front: paintTimberPlasterWall({ door: true, windows: 1, glow: true }),
      gable: paintTimberPlasterWall({ door: false, windows: 2, glow: true }),
      roof: paintTerracottaRoof,
    },
  });
  const ch = makeCard(shape.rect(0.70, 1.35), {
    paper, seed: seed + 17, back: 'kraft', folds: ['bottom'],
    pxPerUnit: print.pxPerUnit ?? 48, effects: print.effects ?? 1,
    paint: (P) => {
      P.gradient(PALETTE.limestone, PALETTE.limestoneDark, 0.5);
      P.marks('brick', { color: PALETTE.ink, alpha: 0.38, size: 0.13 });
    },
  });
  ch.position.set(w * 0.24, -roofH * 0.14, 0);
  g.userData.ridge.add(ch);
  g.userData.chimneyTop = { object: ch, offset: [0, 1.4, 0] };
  return g;
}

/** 8. Artisan workshop: communal bakery or blacksmith forge with glowing oven/hearth & chimney (boxFold). */
export function buildArtisanWorkshop({ mode = 'bakery', w = 5.4, d = 4.2, wallH = 3.2, roofH = 2.3, paper, seed = 71, print = {} } = {}) {
  const isBakery = mode === 'bakery';
  const g = boxFold({
    w, d, wallH, roofH, overhang: 0.32, paper, seed, print,
    paints: {
      front: paintTimberPlasterWall({ hearth: true, bakery: isBakery }),
      gable: paintTimberPlasterWall({ door: false, windows: 1, glow: true }),
      roof: isBakery ? paintTerracottaRoof : (P) => {
        P.gradient(PALETTE.slateRoofLight, PALETTE.slateRoof, 0.45);
        P.felt(0.9);
        scallopTiles(P, P.box, { color: PALETTE.slateRoof, rows: 6 });
        P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 8 });
      },
    },
  });
  const ch = makeCard(shape.rect(0.92, 1.75), {
    paper, seed: seed + 21, back: 'kraft', folds: ['bottom'],
    pxPerUnit: print.pxPerUnit ?? 48, effects: print.effects ?? 1,
    paint: (P) => {
      P.gradient(PALETTE.limestoneDark, '#766b59', 0.5);
      P.marks('brick', { color: PALETTE.ink, alpha: 0.45, size: 0.12 });
    },
  });
  ch.position.set(-w * 0.22, -roofH * 0.12, 0);
  g.userData.ridge.add(ch);
  g.userData.chimneyTop = { object: ch, offset: [0, 1.80, 0] };

  const sign = makeCard(shape.roundedRect(1.15, 0.65, 0.12), {
    paper, seed: seed + 25, back: 'mirror', folds: [],
    pxPerUnit: print.pxPerUnit ?? 52, effects: print.effects ?? 1,
    paint: (P) => {
      P.fill(PALETTE.oak);
      P.felt(0.8);
      P.draw((gg) => {
        gg.fillStyle = isBakery ? PALETTE.gold : PALETTE.iron;
        if (isBakery) D.ell(gg, 0, 0.32, 0.36, 0.18);
        else D.poly(gg, [[-0.32, 0.20], [0.32, 0.20], [0.42, 0.45], [-0.24, 0.45]]);
      });
    },
  });
  sign.position.set(w * 0.30, wallH * 0.72, 0.16);
  g.userData.parts.front.add(sign);
  return g;
}

/** 9. Medieval Granary & Windmill Tower (prismFold + rotating paper sail cross!). */
export function buildGranaryMill({ r = 2.2, h = 4.4, roofH = 2.2, withSails = true, paper, seed = 81, print = {} } = {}) {
  const fp = shape.ngon(8, r);
  const mill = prismFold(fp, {
    h, roof: 'pyramid', roofH, center: true, paper, seed, print,
    paints: {
      wall: (P) => {
        const { box } = P;
        P.gradient(PALETTE.limestoneLight, PALETTE.limestoneDark, 0.5);
        P.felt(0.95);
        P.marks('brick', { color: PALETTE.ink, alpha: 0.46, size: 0.068 });
        P.layer((g) => g.fillRect(box.x0, box.y0 + box.h * 0.78, box.w, box.h * 0.10), PALETTE.oakDark, { lip: 0.65 });
        P.draw((g) => {
          g.fillStyle = PALETTE.ember;
          g.fillRect(-0.18, box.y0 + box.h * 0.45, 0.36, box.h * 0.20);
        });
        P.glow((gc) => gc.fillRect(-0.18, box.y0 + box.h * 0.45, 0.36, box.h * 0.20));
        P.innerShade(PALETTE.ink, { alpha: 0.30, blurPx: 8 });
      },
      roof: (P) => {
        P.gradient(PALETTE.slateRoofLight, PALETTE.slateRoof, 0.5);
        P.felt(0.9);
        P.marks('scallop', { color: PALETTE.ink, alpha: 0.52, size: 0.08 });
        P.innerShade(PALETTE.ink, { alpha: 0.32, blurPx: 8 });
      },
    },
  });
  let sailsPivot = null;
  if (withSails) {
    sailsPivot = new THREE.Group();
    sailsPivot.position.set(0, h + 0.35, r * 0.98);
    mill.add(sailsPivot);
    const blade = drawnPiece((g, ink) => {
      g.fillStyle = ink(PALETTE.oak);
      D.rect(g, -0.09, 0.1, 0.18, 6.2, 0.03);
      g.fillStyle = ink(PALETTE.stock);
      D.rect(g, 0.06, 3.65, 0.72, 2.45, 0.05);
      D.rect(g, -0.78, 0.30, 0.72, 2.45, 0.05);
      g.fillStyle = ink(PALETTE.oakDark, 'print');
      for (let yy = 3.95; yy <= 5.85; yy += 0.48) D.rect(g, 0.08, yy, 0.68, 0.05);
      for (let yy = 0.55; yy <= 2.45; yy += 0.48) D.rect(g, -0.76, yy, 0.68, 0.05);
    }, { w: 2.0, h: 6.5, res: 48, name: 'mill-sail' });
    const mA = makeCard(blade[0], { paint: blade[1], paper, thickness: 0.06, edgeWidth: 0.04, back: 'mirror', folds: [], pxPerUnit: 48, seed: seed + 31 });
    mA.position.set(0, -3.2, 0);
    const mBWrap = new THREE.Group();
    mBWrap.rotation.z = Math.PI / 2;
    const mB = makeCard(blade[0], { paint: blade[1], paper, thickness: 0.06, edgeWidth: 0.04, back: 'mirror', folds: [], pxPerUnit: 48, seed: seed + 32 });
    mB.position.set(0, -3.2, 0.08);
    mBWrap.add(mB);
    sailsPivot.add(mA, mBWrap);
  }
  mill.userData.sailsPivot = sailsPivot;
  return mill;
}

/** 10. Striped canvas market stall with goods printed on counter (boxFold). */
export function buildMarketStall({ w = 3.2, d = 2.0, h = 2.3, stripeCol = PALETTE.occitanRed, paper, seed = 91, print = {} } = {}) {
  return boxFold({
    w, d, wallH: h * 0.52, roofH: h * 0.46, overhang: 0.35, paper, seed, print,
    paints: {
      front: (P) => {
        const { box } = P;
        P.gradient(PALETTE.oak, PALETTE.oakDark, 0.5);
        P.felt(0.9);
        P.layer((gg) => {
          gg.fillStyle = PALETTE.gold;
          D.ell(gg, box.x0 + box.w * 0.25, box.y1 - 0.10, 0.24, 0.16);
          gg.fillStyle = PALETTE.terracotta;
          D.ell(gg, box.x0 + box.w * 0.52, box.y1 - 0.10, 0.24, 0.16);
          gg.fillStyle = PALETTE.olive;
          D.ell(gg, box.x0 + box.w * 0.78, box.y1 - 0.10, 0.22, 0.15);
        }, PALETTE.gold, { lip: 0.65 });
      },
      gable: (P) => { P.fill(PALETTE.oakDark); P.felt(0.8); },
      roof: (P) => {
        const { box } = P;
        P.fill(PALETTE.stock);
        P.felt(0.85);
        P.layer((gg) => {
          const n = 5;
          const sw = box.w / n;
          for (let i = 0; i < n; i += 2) gg.fillRect(box.x0 + i * sw, box.y0, sw, box.h);
        }, stripeCol, { lip: 0.4, depth: 0.5 });
      },
    },
  });
}

// ===============================================================================================================
// 3. FORTIFICATIONS & SIEGE (8 builders)
// ===============================================================================================================

/** 11. Limestone Curtain Wall segment with battlements (platform with masonry face & wooden hoarding). */
export function buildCurtainWall({ w = 10.0, d = 1.9, h = 5.4, paper, seed = 101, print = {} } = {}) {
  const paintWall = (P) => {
    const { box } = P;
    P.gradient(PALETTE.limestoneLight, PALETTE.limestoneDark, 0.5);
    P.felt(0.95);
    P.marks('brick', { color: PALETTE.ink, alpha: 0.50, size: 0.065 });
    P.layer((g) => g.fillRect(box.x0, box.y1 - box.h * 0.20, box.w, box.h * 0.07), PALETTE.oakDark, { lip: 0.65 });
    const crenels = Math.max(3, Math.round(w / 1.5));
    const cw = box.w / crenels;
    P.layer((g) => {
      for (let i = 0; i < crenels; i++) {
        g.fillRect(box.x0 + i * cw + cw * 0.12, box.y1 - box.h * 0.13, cw * 0.55, box.h * 0.14);
      }
    }, PALETTE.limestone, { lip: 0.75, depth: 0.75 });
    P.draw((g) => {
      g.fillStyle = PALETTE.ink;
      g.fillRect(box.x0, box.y1 - box.h * 0.215, box.w, box.h * 0.02);
      for (let i = 0; i < crenels; i += 2) {
        const ax = box.x0 + (i + 0.5) * cw;
        g.fillRect(ax - 0.07, box.y0 + box.h * 0.40, 0.14, box.h * 0.24);
      }
    });
    P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 10 });
  };

  return platform({
    w, d, h, paper, seed, print,
    paints: {
      face: paintWall,
      deck: (P) => {
        P.fill('#8d816c');
        P.felt(0.92);
        P.marks('brick', { color: PALETTE.ink, alpha: 0.42, size: 0.085 });
      },
      support: paintWall,
    },
  });
}

/** 12. Octagonal/Round Citadel Tower with conical Occitan slate roof & glowing slit windows (prismFold). */
export function buildCitadelTower({ r = 2.6, h = 7.2, roofH = 3.4, sides = 8, paper, seed = 111, print = {} } = {}) {
  const fp = shape.ngon(sides, r);
  return prismFold(fp, {
    h, roof: 'pyramid', roofH, center: true, paper, seed, print,
    paints: {
      wall: (P) => {
        const { box } = P;
        P.gradient(PALETTE.limestoneLight, PALETTE.limestoneDark, 0.48);
        P.felt(0.95);
        P.marks('brick', { color: PALETTE.ink, alpha: 0.50, size: 0.065 });
        P.layer((g) => g.fillRect(box.x0, box.y1 - box.h * 0.14, box.w, box.h * 0.12), PALETTE.limestone, { lip: 0.72 });
        P.layer((g) => g.fillRect(box.x0, box.y1 - box.h * 0.17, box.w, box.h * 0.05), PALETTE.oakDark, { lip: 0.55 });
        const cx = (box.x0 + box.x1) / 2;
        P.draw((g) => {
          g.fillStyle = PALETTE.ink;
          g.fillRect(cx - box.w * 0.09, box.y0 + box.h * 0.50, box.w * 0.18, box.h * 0.20);
          g.fillStyle = PALETTE.ember;
          g.fillRect(cx - box.w * 0.07, box.y0 + box.h * 0.52, box.w * 0.14, box.h * 0.16);
        });
        P.glow((gc) => gc.fillRect(cx - box.w * 0.07, box.y0 + box.h * 0.52, box.w * 0.14, box.h * 0.16));
        P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 8 });
      },
      roof: (P) => {
        P.gradient(PALETTE.slateRoofLight, PALETTE.slateRoof, 0.45);
        P.felt(0.9);
        P.marks('scallop', { color: PALETTE.ink, alpha: 0.54, size: 0.08 });
        P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 8 });
      },
    },
  });
}

/** 13. Barbican Gatehouse with real arched cutout portal & twin flanking turrets (platform + prismFold turrets). */
export function buildBarbicanGatehouse({ paper, seed = 121, print = {} } = {}) {
  const w = 8.4;
  const d = 3.2;
  const h = 5.6;
  const archW = 3.2;
  const archH = 3.4;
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
    const cx = (box.x0 + box.x1) / 2;
    P.gradient(PALETTE.limestoneLight, PALETTE.limestoneDark, 0.5);
    P.felt(0.95);
    P.marks('brick', { color: PALETTE.ink, alpha: 0.50, size: 0.065 });
    P.layer((g) => {
      for (let i = -3; i <= 3; i++) {
        g.fillRect(cx + i * 0.40 - 0.06, archH * 0.80, 0.12, archH * 0.24);
      }
    }, PALETTE.ironDark, { lip: 0.5 });
    P.layer((g) => D.ell(g, cx, box.y1 - box.h * 0.22, 0.68, 0.68), PALETTE.occitanRed, { lip: 0.8 });
    P.draw((g) => {
      g.fillStyle = PALETTE.ink;
      g.fillRect(box.x0, box.y1 - box.h * 0.18, box.w, box.h * 0.025);
      g.fillStyle = PALETTE.gold;
      D.ell(g, cx, box.y1 - box.h * 0.22, 0.28, 0.28);
    });
    P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 10 });
  };

  const gate = platform({
    w, d, h, paper, seed, print,
    facePts: archPts(w, h),
    supportPts: archPts(w * 0.94, h).map(([x, y]) => [x, y - h]),
    paints: {
      face: paintGateWall,
      deck: (P) => { P.fill('#9a8f7b'); P.felt(0.92); P.marks('brick', { color: PALETTE.ink, alpha: 0.42, size: 0.085 }); },
      support: paintGateWall,
    },
  });

  const tL = buildCitadelTower({ r: 1.45, h: 2.6, roofH: 2.2, sides: 8, paper, seed: seed + 5, print });
  tL.position.set(-w * 0.36, 0.02, -d * 0.5);
  const tR = buildCitadelTower({ r: 1.45, h: 2.6, roofH: 2.2, sides: 8, paper, seed: seed + 9, print });
  tR.position.set(w * 0.36, 0.02, -d * 0.5);
  gate.userData.deck.add(tL, tR);
  const baseFollow = gate.userData.follow;
  gate.userData.follow = (p) => {
    baseFollow(p);
    tL.userData.follow(p);
    tR.userData.follow(p);
  };
  gate.userData.follow(1);
  return gate;
}

/** 14. Animated Timber Drawbridge over the water moat (pivots smoothly via setLift(0..1)). */
export function buildDrawbridge({ w = 3.2, len = 5.4, paper, seed = 131, print = {} } = {}) {
  const g = new THREE.Group();
  const base = { paper, thickness: 0.08, edgeWidth: 0.05, back: 'kraft', pxPerUnit: print.pxPerUnit ?? 52, effects: print.effects ?? 1 };

  const deckPivot = new THREE.Group();
  deckPivot.position.set(0, 0.28, 0);
  g.add(deckPivot);

  const plankDeck = makeCard(shape.rect(w, len), {
    ...base, seed, folds: ['bottom'],
    paint: (P) => {
      const { box } = P;
      P.gradient(PALETTE.oak, PALETTE.oakDark, 0.5);
      P.felt(0.9);
      P.marks('stripe', { color: '#2b190d', alpha: 0.45, size: 0.12 });
      P.layer((gg) => {
        gg.fillRect(box.x0 + 0.14, box.y0, 0.22, box.h);
        gg.fillRect(box.x1 - 0.36, box.y0, 0.22, box.h);
      }, PALETTE.iron, { lip: 0.6 });
    },
  });
  plankDeck.rotation.x = Math.PI / 2;
  deckPivot.add(plankDeck);

  for (const sx of [-w * 0.55, w * 0.55]) {
    const post = makeCard(shape.rect(0.45, 3.6), {
      ...base, seed: seed + (sx > 0 ? 3 : 4), folds: ['bottom'], back: 'mirror',
      paint: (P) => { P.fill(PALETTE.oakDark); P.felt(0.8); P.marks('rivet', { color: PALETTE.iron, size: 0.12 }); },
    });
    post.position.set(sx, 0, 0.15);
    g.add(post);
  }

  g.userData.setLift = (u) => {
    const k = Math.max(0, Math.min(1, u));
    deckPivot.rotation.x = -1.38 * k;
  };
  g.userData.setLift(0);
  return g;
}

/** 15. Great Keep & Belfry Bell Tower with physically swinging bronze bell (`bellPivot`)! */
export function buildGreatKeepAndBellTower({ paper, seed = 141, print = {} } = {}) {
  const g = new THREE.Group();
  const lower = prismFold(shape.ngon(6, 3.9), {
    h: 7.2, roof: 'flat', center: true, paper, seed, print,
    paints: {
      wall: (P) => {
        const { box } = P;
        P.gradient(PALETTE.limestoneLight, PALETTE.limestoneDark, 0.45);
        P.felt(0.95);
        P.marks('brick', { color: PALETTE.ink, alpha: 0.36, size: 0.08 });
        P.layer((gg) => gg.fillRect(box.x0, box.y1 - box.h * 0.12, box.w, box.h * 0.12), PALETTE.limestone, { lip: 0.7 });
        const cx = (box.x0 + box.x1) / 2;
        P.draw((gg) => {
          gg.fillStyle = PALETTE.ember;
          gg.fillRect(cx - box.w * 0.08, box.y0 + box.h * 0.45, box.w * 0.16, box.h * 0.22);
        });
        P.glow((gc) => gc.fillRect(cx - box.w * 0.08, box.y0 + box.h * 0.45, box.w * 0.16, box.h * 0.22));
      },
      roof: (P) => { P.fill(PALETTE.limestone); P.felt(0.9); },
    },
  });
  g.add(lower);

  const belfry = platform({
    w: 3.8, d: 3.0, h: 3.4, paper, seed: seed + 11, print,
    facePts: [[-1.9, 0], [-1.05, 0], [-1.05, 2.3], [0, 2.75], [1.05, 2.3], [1.05, 0], [1.9, 0], [1.9, 3.4], [-1.9, 3.4]],
    supportPts: [[-1.7, -3.4], [-0.9, -3.4], [-0.9, -1.1], [0, -0.7], [0.9, -1.1], [0.9, -3.4], [1.7, -3.4], [1.7, 0], [-1.7, 0]],
    paints: {
      face: (P) => { P.gradient(PALETTE.limestoneLight, PALETTE.limestoneDark, 0.5); P.felt(0.9); P.marks('brick', { color: PALETTE.ink, alpha: 0.3, size: 0.1 }); },
      deck: (P) => { P.fill(PALETTE.slateRoof); P.felt(0.8); },
      support: (P) => { P.fill(PALETTE.limestoneDark); P.felt(0.9); },
    },
  });
  belfry.position.set(0, 0.02, 0);
  lower.userData.top.add(belfry);

  const spire = boxFold({
    w: 4.1, d: 3.2, wallH: 0.5, roofH: 3.4, overhang: 0.35, paper, seed: seed + 17, print,
    paints: {
      front: (P) => { P.fill(PALETTE.slateRoof); P.felt(0.85); },
      gable: (P) => { P.fill(PALETTE.slateRoof); P.felt(0.85); },
      roof: (P) => { P.gradient(PALETTE.slateRoofLight, PALETTE.slateRoof, 0.5); P.felt(0.9); scallopTiles(P, P.box, { color: PALETTE.slateRoof, rows: 4 }); },
    },
  });
  spire.position.set(0, 0.02, -1.5);
  belfry.userData.deck.add(spire);

  const bellPivot = new THREE.Group();
  bellPivot.position.set(0, 2.55, -1.5);
  belfry.add(bellPivot);
  const [bellPts, bellPaint] = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.oakDark);
    D.ell(gg, 0, 0.22, 0.18, 0.16);
    gg.fillStyle = ink(PALETTE.gold);
    D.poly(gg, [[-0.72, 0.24], [0.72, 0.24], [0.46, 1.18], [-0.46, 1.18]]);
    D.ell(gg, 0, 1.18, 0.44, 0.24);
  }, { w: 1.9, h: 1.7, res: 58, name: 'great-bell' });
  const bellCard = makeCard(bellPts, {
    paint: bellPaint, paper, thickness: 0.08, edgeWidth: 0.05, back: 'mirror', folds: [], pxPerUnit: 58, seed: seed + 29,
  });
  bellCard.position.set(0, -1.35, 0);
  bellPivot.add(bellCard);

  g.userData.bellPivot = bellPivot;
  g.userData.follow = (p) => {
    lower.userData.follow(p);
    belfry.userData.follow(p);
    spire.userData.follow(p);
  };
  g.userData.follow(1);
  return g;
}

/** 16. Charlemagne's Frankish Siege Tent / Royal Pavilion (prismFold). */
export function buildSiegeTent({ r = 2.4, h = 2.3, roofH = 2.4, royal = false, paper, seed = 151, print = {} } = {}) {
  const fp = shape.ngon(6, r);
  return prismFold(fp, {
    h, roof: 'pyramid', roofH, center: true, paper, seed, print,
    paints: {
      wall: (P) => {
        const { box, U } = P;
        P.fill(PALETTE.stock);
        P.felt(0.88);
        P.layer((gg) => {
          const nw = box.w / 4;
          for (let i = 0; i < 4; i += 2) gg.fillRect(box.x0 + i * nw, box.y0, nw, box.h);
        }, royal ? PALETTE.frankCrimson : PALETTE.frankBlue, { lip: 0.45, depth: 0.55 });
        P.draw((gg) => {
          gg.strokeStyle = rgba(PALETTE.ink, 0.48);
          gg.lineWidth = Math.max(1.2, U * 0.022);
          const nw = box.w / 4;
          for (let i = 1; i < 4; i++) {
            const sx = box.x0 + i * nw;
            gg.beginPath(); gg.moveTo(sx, box.y0); gg.lineTo(sx, box.y1); gg.stroke();
          }
          gg.fillStyle = PALETTE.ink;
          gg.fillRect(box.x0, box.y1 - box.h * 0.06, box.w, box.h * 0.06);
        });
        P.innerShade(PALETTE.ink, { alpha: 0.34, blurPx: 8 });
      },
      roof: (P) => {
        const { box, U } = P;
        P.gradient(royal ? '#8d362c' : '#4a5f82', royal ? '#491914' : '#263249', 0.5);
        P.felt(0.9);
        P.marks('hatch', { color: PALETTE.ink, alpha: 0.22, size: 0.09, angle: 0.25 });
        P.layer((gg) => gg.fillRect(box.x0, box.y0, box.w, box.h * 0.16), PALETTE.gold, { lip: 0.65 });
        P.draw((gg) => {
          gg.strokeStyle = rgba(PALETTE.ink, 0.55);
          gg.lineWidth = Math.max(1.2, U * 0.025);
          gg.beginPath();
          gg.moveTo(box.x0, box.y0 + box.h * 0.16);
          gg.lineTo(box.x1, box.y0 + box.h * 0.16);
          gg.stroke();
          const cx = (box.x0 + box.x1) / 2;
          gg.fillStyle = royal ? PALETTE.gold : PALETTE.ink;
          D.ell(gg, cx, box.y0 + box.h * 0.44, box.w * 0.08, box.h * 0.10);
        });
        P.innerShade(PALETTE.ink, { alpha: 0.36, blurPx: 8 });
      },
    },
  });
}

/** 17. Counterweight Timber Trebuchet with animated throwing arm (`armPivot`). */
export function buildTrebuchet({ paper, seed = 161, print = {} } = {}) {
  const g = new THREE.Group();
  const base = { paper, thickness: 0.08, edgeWidth: 0.05, back: 'mirror', folds: ['bottom'], pxPerUnit: print.pxPerUnit ?? 52, effects: print.effects ?? 1 };
  const frameSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.oakDark);
    D.rect(gg, -1.9, 0, 3.8, 0.36, 0.06);
    gg.fillStyle = ink(PALETTE.oak);
    D.poly(gg, [[-1.4, 0.25], [-0.95, 0.25], [0, 3.1], [-0.35, 3.1]]);
    D.poly(gg, [[1.4, 0.25], [0.95, 0.25], [0, 3.1], [0.35, 3.1]]);
    gg.fillStyle = ink(PALETTE.oakDark);
    D.rect(gg, -0.95, 1.35, 1.9, 0.24, 0.04);
  }, { w: 4.2, h: 3.5, res: 52, name: 'treb-frame' });

  const fL = makeCard(frameSpec[0], { ...base, seed, paint: frameSpec[1] });
  fL.position.z = 0.65;
  const fR = makeCard(frameSpec[0], { ...base, seed: seed + 2, paint: frameSpec[1] });
  fR.position.z = -0.65;
  g.add(fL, fR);

  const armPivot = new THREE.Group();
  armPivot.position.set(0, 2.75, 0);
  g.add(armPivot);
  const armSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.oak);
    D.rect(gg, -2.0, 0.96, 5.0, 0.28, 0.06);
    gg.fillStyle = ink(PALETTE.ironDark);
    D.rect(gg, -1.95, 0.14, 0.96, 0.88, 0.08);
    gg.fillStyle = ink(PALETTE.gold, 'print');
    D.rect(gg, 2.55, 0.98, 0.36, 0.24, 0.04);
  }, { w: 6.4, h: 1.6, res: 52, name: 'treb-arm' });
  const armCard = makeCard(armSpec[0], { ...base, seed: seed + 5, folds: [], paint: armSpec[1] });
  armCard.position.set(0.45, -1.10, 0);
  armPivot.add(armCard);
  armPivot.rotation.z = 0.42;

  g.userData.armPivot = armPivot;
  return g;
}

/** 18. Wooden Siege Palisade Stakes Fence. */
export function buildPalisade({ w = 5.4, h = 2.4, spikes = 7, paper, seed = 171, print = {} } = {}) {
  const [pts, paint] = drawnPiece((g, ink) => {
    g.fillStyle = ink(PALETTE.oakDark);
    D.rect(g, -w * 0.48, h * 0.24, w * 0.96, h * 0.14, 0.04);
    D.rect(g, -w * 0.48, h * 0.58, w * 0.96, h * 0.14, 0.04);
    g.fillStyle = ink(PALETTE.oak);
    for (let i = 0; i < spikes; i++) {
      const px = -w * 0.42 + (i / (spikes - 1)) * w * 0.84;
      D.rect(g, px - 0.14, 0, 0.28, h * 0.78, 0.04);
      D.poly(g, [[px - 0.14, h * 0.76], [px + 0.14, h * 0.76], [px, h]]);
    }
  }, { w: w + 0.4, h: h + 0.3, res: 48, name: 'palisade' });
  if (!paper) return [pts, (P) => { paint(P); P.felt(0.85); }];
  return makeCard(pts, { paint: (P) => { paint(P); P.felt(0.85); }, paper, thickness: 0.08, edgeWidth: 0.05, back: 'mirror', folds: ['bottom'], pxPerUnit: print.pxPerUnit ?? 48, seed });
}

// ===============================================================================================================
// 4. CAST & PROPS — ZERO-CLIP 3D T-CARD CHARACTERS & PROPS
// ===============================================================================================================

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

/** 19. 3D Medieval Villager / Craftsman (baker, blacksmith, merchant, townsperson; zero cardClips). */
export function buildVillager3D(paper, {
  tunic = PALETTE.plaster,
  pants = PALETTE.oakDark,
  headgear = 'cap', // 'cap' | 'wimple' | 'apron' | 'none'
  tool = 'none',    // 'hammer' | 'bread' | 'none'
  scale = 1.0,
  seed = 300,
} = {}) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);
  const Z = { hat: 0.18, face: 0.09, torso: 0, legs: -0.18 };

  const torsoF = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(tunic);
    D.rect(gg, -0.34, 0, 0.68, 1.18, 0.18);
    if (headgear === 'apron') {
      gg.fillStyle = ink(PALETTE.stock, 'print');
      D.rect(gg, -0.24, 0.04, 0.48, 0.85, 0.08);
    }
    gg.fillStyle = ink(PALETTE.oakDark, 'print');
    D.rect(gg, -0.34, 0.44, 0.68, 0.09);
  }, { w: 0.88, h: 1.35, res: 60, name: 'v torso' });
  const tx = extOf(torsoF);
  addCard(body, torsoF, paper, seed + 1, { y: 0.74, z: Z.torso, back: plainBack(shade(tunic, -0.1)), name: 'v torso' });

  const torsoS = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(tunic, -0.08));
    D.rect(gg, -0.20, 0, 0.40, 1.14, 0.14);
  }, { w: 0.60, h: 1.30, res: 60, name: 'v torso side' });
  const tsZ = behindZ(torsoS, Z.torso);
  const tbZ = Z.torso - T / 2 - GAP - 0.28;
  addCard(body, torsoS, paper, seed + 2, {
    y: 0.76, z: tsZ, ry: PROFILE, name: 'v torso side',
    cut: bandCut(torsoS[0], tbZ - tsZ, 9, 0),
  });

  const legF = (i) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(pants);
    D.rect(gg, -0.09, 0.14, 0.18, 0.72, 0.05);
    gg.fillStyle = ink('#2b190d');
    D.rect(gg, -0.10, 0, 0.20, 0.16, 0.05);
  }, { w: 0.36, h: 0.98, res: 60, name: `v leg ${i}` });
  const legS = (i) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(pants, -0.08));
    D.rect(gg, -0.09, 0.14, 0.18, 0.72, 0.05);
    gg.fillStyle = ink('#2b190d');
    D.rect(gg, -0.09, 0, 0.24, 0.16, 0.05);
  }, { w: 0.44, h: 0.98, res: 60, name: `v leg ${i} side` });
  const hipX = extOf(legF(0)).x1 + T / 2 + SIDE;
  const legs = [-hipX, hipX].map((x, i) => {
    const hip = new THREE.Group();
    hip.position.set(x, 0.86, Z.legs);
    body.add(hip);
    const s = legS(i);
    addCard(hip, legF(i), paper, seed + 10 + i, { y: -0.86, name: `v leg ${i}` });
    addCard(hip, s, paper, seed + 20 + i, { y: -0.86, z: behindZ(s, 0), ry: PROFILE, name: `v leg ${i} side` });
    return hip;
  });

  const face = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.34, 0.32, 0.34);
    gg.fillStyle = ink(PALETTE.ink, 'print');
    D.ell(gg, -0.10, 0.35, 0.04, 0.05);
    D.ell(gg, 0.10, 0.35, 0.04, 0.05);
    D.rect(gg, -0.06, 0.18, 0.12, 0.03, 0.01);
  }, { w: 0.82, h: 0.82, res: 60, name: 'v face' });
  addCard(body, face, paper, seed + 3, { y: 1.82, z: Z.face, back: plainBack(PALETTE.oakDark), name: 'v face' });

  const headSide = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(PALETTE.skin, -0.05));
    D.ell(gg, 0, 0.34, 0.30, 0.34);
    gg.fillStyle = ink(PALETTE.oakDark);
    D.ell(gg, -0.10, 0.38, 0.20, 0.28);
  }, { w: 0.78, h: 0.82, res: 60, name: 'v head side' });
  const headY = 1.82;
  const hatY = 2.34;
  const torsoTop = 0.74 + extOf(torsoF).y1;
  const hsCut = bandCut(bandCut(headSide[0], torsoTop + GAP - headY, hatY - 0.22 - headY), extOf(headSide).x1 - 0.16, 9, 0);
  addCard(body, headSide, paper, seed + 4, { y: headY, z: behindZ(headSide, Z.face), ry: PROFILE, name: 'v head side', cut: hsCut });

  if (headgear !== 'none') {
    const hat = drawnPiece((gg, ink) => {
      if (headgear === 'wimple') {
        gg.fillStyle = ink(PALETTE.stock);
        D.rect(gg, -0.38, 0, 0.76, 0.34, 0.12);
      } else {
        gg.fillStyle = ink(PALETTE.oak);
        D.rect(gg, -0.34, 0, 0.68, 0.26, 0.10);
      }
    }, { w: 0.96, h: 0.55, res: 60, name: 'v hat' });
    addCard(body, hat, paper, seed + 5, { y: hatY, z: Z.hat, name: 'v hat' });
  }

  const armP = (nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(tunic);
    D.rect(gg, -0.09, 0.14, 0.18, 0.60, 0.07);
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.08, 0.08, 0.08);
  }, { w: 0.30, h: 0.88, res: 60, name: nm });
  const armSP = (nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(tunic, -0.08));
    D.rect(gg, -0.06, 0.14, 0.12, 0.34, 0.04);
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.08, 0.06, 0.07);
  }, { w: 0.22, h: 0.64, res: 60, name: nm });
  const shX = tx.x1 + extOf(armP('arm')).x1 + SIDE;
  const arms = [-shX, shX].map((x, i) => {
    const sh = new THREE.Group();
    sh.position.set(x, 1.86, Z.torso);
    body.add(sh);
    const s = armSP(`v arm ${i} side`);
    addCard(sh, armP(`v arm ${i}`), paper, seed + 30 + i, { y: -0.74, name: `v arm ${i}` });
    addCard(sh, s, paper, seed + 40 + i, { y: -0.74, z: behindZ(s, 0), ry: PROFILE, name: `v arm ${i} side` });
    return sh;
  });

  if (tool === 'hammer') {
    const ham = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.oak);
      D.rect(gg, -0.05, 0, 0.10, 0.82, 0.03);
      gg.fillStyle = ink(PALETTE.ironDark);
      D.rect(gg, -0.22, 0.68, 0.44, 0.24, 0.05);
    }, { w: 0.66, h: 1.08, res: 60, name: 'v hammer' });
    addCard(arms[1], ham, paper, seed + 50, { x: 0.11, y: -0.72, z: 0.08, ry: PROFILE, name: 'v hammer' });
  } else if (tool === 'bread') {
    const peel = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.oak);
      D.rect(gg, -0.05, 0, 0.10, 0.90, 0.03);
      gg.fillStyle = ink(PALETTE.gold);
      D.ell(gg, 0, 0.92, 0.22, 0.14);
    }, { w: 0.65, h: 1.25, res: 60, name: 'v bread' });
    addCard(arms[1], peel, paper, seed + 52, { x: 0.11, y: -0.72, z: 0.08, ry: PROFILE, name: 'v bread' });
  }

  g.scale.setScalar(scale);
  g.userData.parts = { body, legs, arms };
  return g;
}

/** 20. Lady Carcas 3D Heroine (crimson Occitan gown, gold circlet, royal mantle & crossbow; zero cardClips). */
export function buildLadyCarcas3D(paper, { scale = 1.08, withCrossbow = true, seed = 400 } = {}) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);
  const Z = { crown: 0.22, face: 0.11, gown: 0, cape: -0.48 };

  const gownF = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.occitanRed);
    D.poly(gg, [[-0.58, 0], [0.58, 0], [0.38, 1.38], [-0.38, 1.38]]);
    gg.fillStyle = ink(PALETTE.gold, 'print');
    D.rect(gg, -0.44, 0.08, 0.88, 0.12);
    D.rect(gg, -0.36, 0.92, 0.72, 0.10);
    D.ell(gg, 0, 1.15, 0.12, 0.12);
  }, { w: 1.4, h: 1.6, res: 62, name: 'carcas gown' });
  const gx = extOf(gownF);
  addCard(body, gownF, paper, seed + 1, { y: 0.05, z: Z.gown, back: plainBack('#70221c'), name: 'carcas gown' });

  const gownS = drawnPiece((gg, ink) => {
    gg.fillStyle = ink('#8e2c24');
    D.poly(gg, [[-0.36, 0], [0.36, 0], [0.22, 1.34], [-0.22, 1.34]]);
  }, { w: 0.9, h: 1.55, res: 60, name: 'carcas gown side' });
  const gsZ = behindZ(gownS, Z.gown);
  const gbZ = Z.gown - T / 2 - GAP - 0.28;
  addCard(body, gownS, paper, seed + 2, {
    y: 0.06, z: gsZ, ry: PROFILE, name: 'carcas gown side',
    cut: bandCut(gownS[0], gbZ - gsZ, 9, 0),
  });

  const face = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.36, 0.34, 0.36);
    gg.fillStyle = ink(PALETTE.ink, 'print');
    D.ell(gg, -0.10, 0.37, 0.04, 0.05);
    D.ell(gg, 0.10, 0.37, 0.04, 0.05);
    D.rect(gg, -0.06, 0.19, 0.12, 0.03, 0.01);
  }, { w: 0.88, h: 0.88, res: 62, name: 'carcas face' });
  addCard(body, face, paper, seed + 3, { y: 1.48, z: Z.face, back: plainBack(PALETTE.oakDark), name: 'carcas face' });

  const crown = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.stock);
    D.rect(gg, -0.36, 0, 0.72, 0.24, 0.08);
    gg.fillStyle = ink(PALETTE.gold);
    D.rect(gg, -0.38, 0.18, 0.76, 0.10, 0.03);
    D.poly(gg, [[-0.24, 0.28], [-0.14, 0.46], [-0.04, 0.28]]);
    D.poly(gg, [[-0.08, 0.28], [0, 0.50], [0.08, 0.28]]);
    D.poly(gg, [[0.04, 0.28], [0.14, 0.46], [0.24, 0.28]]);
  }, { w: 1.0, h: 0.72, res: 62, name: 'carcas crown' });
  addCard(body, crown, paper, seed + 4, { y: 2.02, z: Z.crown, name: 'carcas crown' });

  const cape = drawnPiece((gg, ink) => {
    gg.fillStyle = ink('#6d221c');
    D.poly(gg, [[-0.44, 1.45], [0.44, 1.45], [0.68, 0], [-0.68, 0]]);
    gg.fillStyle = ink(PALETTE.gold, 'print');
    D.rect(gg, -0.60, 0.08, 1.20, 0.10);
  }, { w: 1.6, h: 1.65, res: 56, name: 'carcas cape' });
  addCard(body, cape, paper, seed + 5, { y: 0.08, z: Z.cape, back: plainBack('#4e1713'), name: 'carcas cape' });

  const armP = (nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(PALETTE.occitanRed);
    D.rect(gg, -0.09, 0.14, 0.18, 0.60, 0.07);
    gg.fillStyle = ink(PALETTE.skin);
    D.ell(gg, 0, 0.08, 0.08, 0.08);
  }, { w: 0.30, h: 0.88, res: 60, name: nm });
  const shX = gx.x1 + extOf(armP('arm')).x1 + SIDE;
  const arms = [-shX, shX].map((x, i) => {
    const sh = new THREE.Group();
    sh.position.set(x, 1.42, Z.gown);
    body.add(sh);
    addCard(sh, armP(`carcas arm ${i}`), paper, seed + 20 + i, { y: -0.72, name: `carcas arm ${i}` });
    return sh;
  });

  let crossbowMesh = null;
  if (withCrossbow) {
    const cb = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.oak);
      D.rect(gg, -0.06, 0, 0.12, 0.88, 0.03);
      gg.fillStyle = ink(PALETTE.ironDark);
      D.poly(gg, [[-0.48, 0.70], [0.48, 0.70], [0.42, 0.80], [-0.42, 0.80]]);
    }, { w: 1.15, h: 1.1, res: 60, name: 'crossbow' });
    crossbowMesh = addCard(arms[1], cb, paper, seed + 30, { x: 0.12, y: -0.70, z: 0.08, ry: PROFILE, name: 'crossbow' });
    crossbowMesh.rotation.x = 0.65;
    crossbowMesh.visible = false;
  }

  g.scale.setScalar(scale);
  g.userData.parts = { body, arms, crossbowMesh };
  return g;
}

/** 21. Medieval Soldier / Guard / Straw Dummy Decoy (standing 3D T-card; 'frank' | 'garrison' | 'straw_decoy'). */
export function buildSoldier3D(paper, { mode = 'frank', scale = 1.0, seed = 500 } = {}) {
  const g = new THREE.Group();
  const isStraw = mode === 'straw_decoy';
  const isFrank = mode === 'frank';
  const tunicCol = isStraw ? PALETTE.straw : (isFrank ? PALETTE.frankBlue : PALETTE.occitanRed);
  const shieldCol = isStraw ? PALETTE.strawDark : (isFrank ? PALETTE.frankCrimson : PALETTE.gold);

  const body = drawnPiece((gg, ink) => {
    if (isStraw) {
      gg.fillStyle = ink(PALETTE.oakDark);
      D.rect(gg, -0.08, 0, 0.16, 1.05, 0.02);
      gg.fillStyle = ink(PALETTE.straw);
      D.rect(gg, -0.34, 0.72, 0.68, 0.92, 0.16);
      D.rect(gg, -0.70, 1.32, 1.40, 0.18, 0.06);
      gg.fillStyle = ink(PALETTE.oak, 'print');
      D.rect(gg, -0.32, 1.02, 0.64, 0.10);
      gg.fillStyle = ink(PALETTE.strawDark);
      D.ell(gg, 0, 1.88, 0.28, 0.26);
      gg.fillStyle = ink(PALETTE.iron);
      D.poly(gg, [[-0.30, 1.98], [0.30, 1.98], [0.22, 2.38], [-0.22, 2.38]]);
    } else {
      gg.fillStyle = ink(PALETTE.oakDark);
      D.rect(gg, -0.22, 0, 0.16, 0.75, 0.04);
      D.rect(gg, 0.06, 0, 0.16, 0.75, 0.04);
      gg.fillStyle = ink(tunicCol);
      D.rect(gg, -0.34, 0.66, 0.68, 1.02, 0.12);
      gg.fillStyle = ink(PALETTE.iron, 'print');
      D.rect(gg, -0.32, 1.02, 0.64, 0.10);
      gg.fillStyle = ink(PALETTE.skin);
      D.ell(gg, 0, 1.88, 0.24, 0.24);
      gg.fillStyle = ink(PALETTE.iron);
      D.poly(gg, [[-0.28, 1.96], [0.28, 1.96], [0, 2.48]]);
      gg.fillStyle = ink(PALETTE.oak);
      D.rect(gg, 0.34, 0.15, 0.10, 2.15, 0.02);
      gg.fillStyle = ink(PALETTE.ironDark);
      D.poly(gg, [[0.28, 2.25], [0.50, 2.25], [0.39, 2.62]]);
    }
  }, { w: 1.65, h: 2.85, res: 52, name: `soldier-${mode}` });

  addCard(g, body, paper, seed + 1, { y: 0, z: 0, name: `soldier-${mode}` });

  const shield = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shieldCol);
    D.poly(gg, [[-0.32, 0.76], [0.32, 0.76], [0.28, 0.28], [0, 0], [-0.28, 0.28]]);
    gg.fillStyle = ink(PALETTE.gold, 'print');
    D.ell(gg, 0, 0.50, 0.10, 0.10);
  }, { w: 0.85, h: 0.96, res: 54, name: `shield-${mode}` });
  addCard(g, shield, paper, seed + 2, { x: -0.22, y: 0.65, z: 0.13, name: `shield-${mode}` });

  g.scale.setScalar(scale);
  return g;
}

/** 22. Pig & Medieval Scene Props (3D fattened pig, cart with sacks, cistern, well, brazier, wheat trough, banner). */
export const props = {
  paperPig3D(paper, { scale = 1.0, seed = 600 } = {}) {
    const g = new THREE.Group();
    const flank = drawnPiece((gg, ink) => {
      gg.fillStyle = ink('#df9c8d');
      D.ell(gg, 0, 0.65, 0.95, 0.64);
      D.ell(gg, 0.84, 0.78, 0.38, 0.34);
      gg.fillStyle = ink('#c87e6f');
      D.poly(gg, [[0.65, 1.02], [0.85, 1.32], [0.96, 1.02]]);
      D.rect(gg, 1.12, 0.64, 0.20, 0.24, 0.06);
      D.ell(gg, -0.98, 0.78, 0.14, 0.14);
      D.rect(gg, -0.60, 0, 0.22, 0.36, 0.05);
      D.rect(gg, 0.38, 0, 0.22, 0.36, 0.05);
      gg.fillStyle = ink(PALETTE.ink, 'print');
      D.ell(gg, 0.96, 0.86, 0.05, 0.05);
    }, { w: 2.65, h: 1.6, res: 58, name: 'paper-pig' });
    addCard(g, flank, paper, seed + 1, { x: -0.15, y: 0, ry: PROFILE, name: 'pig L' });
    addCard(g, flank, paper, seed + 5, { x: 0, y: 0.04, ry: PROFILE, name: 'pig spine' });
    addCard(g, flank, paper, seed + 2, { x: 0.15, y: 0, ry: PROFILE, name: 'pig R' });
    const snoutFront = drawnPiece((gg, ink) => {
      gg.fillStyle = ink('#e8aa9c');
      D.ell(gg, 0, 0.45, 0.30, 0.28);
      gg.fillStyle = ink('#a85e50', 'print');
      D.ell(gg, -0.08, 0.44, 0.04, 0.05);
      D.ell(gg, 0.08, 0.44, 0.04, 0.05);
    }, { w: 0.8, h: 0.95, res: 58, name: 'pig snout' });
    addCard(g, snoutFront, paper, seed + 3, { y: 0.32, z: 1.34, name: 'pig snout' });
    g.scale.setScalar(scale);
    return g;
  },

  wheatSackProp() {
    return drawnPiece((gg, ink) => {
      gg.fillStyle = ink('#c2a56e');
      D.ell(gg, 0, 0.46, 0.50, 0.46);
      D.rect(gg, -0.44, 0, 0.88, 0.48, 0.08);
      gg.fillStyle = ink(PALETTE.occitanRed, 'print');
      D.rect(gg, -0.24, 0.72, 0.48, 0.09, 0.03);
      gg.fillStyle = ink(PALETTE.gold);
      D.ell(gg, 0, 0.96, 0.26, 0.16);
    }, { w: 1.35, h: 1.35, res: 58, name: 'wheat-sack' });
  },

  wheatTrough() {
    return drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.oakDark);
      D.rect(gg, -0.95, 0, 1.90, 0.58, 0.06);
      gg.fillStyle = ink(PALETTE.gold);
      D.ell(gg, 0, 0.58, 0.84, 0.24);
      gg.fillStyle = ink('#f0d88c', 'print');
      D.ell(gg, -0.25, 0.62, 0.28, 0.10);
      D.ell(gg, 0.25, 0.62, 0.28, 0.10);
    }, { w: 2.2, h: 1.1, res: 58, name: 'wheat-trough' });
  },

  cartWithSacks() {
    return drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.oak);
      D.rect(gg, -1.05, 0.48, 2.10, 0.55, 0.06);
      gg.fillStyle = ink('#b89a64');
      D.ell(gg, -0.42, 1.06, 0.45, 0.34);
      D.ell(gg, 0.38, 1.06, 0.45, 0.34);
      D.ell(gg, 0, 1.24, 0.42, 0.30);
      gg.fillStyle = ink(PALETTE.oakDark);
      D.ell(gg, -0.62, 0.42, 0.42, 0.42);
      D.ell(gg, 0.62, 0.42, 0.42, 0.42);
      gg.fillStyle = ink(PALETTE.iron, 'print');
      D.ell(gg, -0.62, 0.42, 0.14, 0.14);
      D.ell(gg, 0.62, 0.42, 0.14, 0.14);
    }, { w: 2.5, h: 1.8, res: 54, name: 'cart-sacks' });
  },

  stoneCistern() {
    return drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.limestoneDark);
      D.rect(gg, -1.25, 0, 2.50, 0.85, 0.10);
      gg.fillStyle = ink(PALETTE.limestoneLight);
      D.rect(gg, -1.32, 0.76, 2.64, 0.18, 0.05);
      gg.fillStyle = ink(PALETTE.water, 'print');
      D.ell(gg, 0, 0.90, 1.06, 0.18);
      gg.fillStyle = ink(PALETTE.ink, 'print');
      D.rect(gg, -1.05, 0.25, 0.85, 0.20, 0.04);
      D.rect(gg, 0.20, 0.45, 0.85, 0.20, 0.04);
    }, { w: 3.0, h: 1.4, res: 56, name: 'stone-cistern' });
  },

  stoneWell() {
    return drawnPiece((gg, ink) => {
      gg.fillStyle = ink('#52483b');
      D.rect(gg, -0.68, 0.72, 1.36, 1.18, 0.04);
      gg.fillStyle = ink(PALETTE.limestone);
      D.rect(gg, -0.92, 0, 1.84, 0.92, 0.10);
      gg.fillStyle = ink(PALETTE.oak);
      D.rect(gg, -0.74, 0.84, 0.16, 1.08);
      D.rect(gg, 0.58, 0.84, 0.16, 1.08);
      gg.fillStyle = ink(PALETTE.terracotta);
      D.poly(gg, [[-1.08, 1.84], [0, 2.48], [1.08, 1.84]]);
    }, { w: 2.5, h: 2.75, res: 54, name: 'stone-well' });
  },

  brazierPost(height = 3.2) {
    const [pts, basePaint] = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.ironDark);
      D.rect(gg, -0.14, 0, 0.28, height * 0.72, 0.04);
      D.poly(gg, [[-0.36, height * 0.74], [0.36, height * 0.74], [0.22, height * 0.58], [-0.22, height * 0.58]]);
      gg.fillStyle = ink(PALETTE.ember);
      fillLeaf(gg, 0, height * 0.68, height * 0.32, Math.PI / 2, 0.36);
    }, { w: 1.1, h: height + 0.3, res: 54, name: 'brazier-post' });
    return [pts, (P) => {
      basePaint(P);
      P.glow((gc) => {
        gc.beginPath();
        gc.arc(0, P.box.y0 + P.box.h * 0.80, P.box.w * 0.30, 0, Math.PI * 2);
        gc.fill();
      });
    }];
  },

  barrelCrates() {
    return drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.oak);
      D.rect(gg, -0.82, 0, 0.88, 0.84, 0.06);
      D.ell(gg, 0.28, 0.48, 0.38, 0.48);
      gg.fillStyle = ink(PALETTE.ironDark, 'print');
      D.rect(gg, -0.04, 0.22, 0.64, 0.08);
      D.rect(gg, -0.04, 0.66, 0.64, 0.08);
      D.rect(gg, -0.76, 0.36, 0.72, 0.08);
    }, { w: 1.95, h: 1.25, res: 54, name: 'barrel-crates' });
  },

  occitanBanner(color = PALETTE.occitanRed, height = 4.4) {
    return drawnPiece((gg, ink) => {
      gg.fillStyle = ink(PALETTE.oakDark);
      D.rect(gg, -0.09, 0, 0.18, height * 0.96, 0.03);
      gg.fillStyle = ink(color);
      D.poly(gg, [[0.06, height * 0.92], [1.18, height * 0.78], [0.78, height * 0.62], [1.08, height * 0.48], [0.06, height * 0.42]]);
      gg.fillStyle = ink(PALETTE.gold, 'print');
      D.ell(gg, 0.46, height * 0.68, 0.18, 0.14);
    }, { w: 2.75, h: height + 0.3, res: 52, name: 'occitan-banner' });
  },
};
