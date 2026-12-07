// Reusable Niche #4 Urban Planning & Miniature Systems 3D Papercraft Asset Pack.
// Built strictly around skills/papercraft/SKILL.md: dead-matte paper materials, warm/world-colored
// shadows, thin directional cut edges, layered collage prints, zero cardClips across all poses,
// and strictly positive-Y silhouettes in drawnPiece.
import * as THREE from 'three';
import * as P2 from 'papercraft/lib/paperkit-2d.js';
import { makeCard } from 'papercraft/lib/paperkit-3d.js';

export const SYSTEMS_PALETTE = {
  stock: '#f4ede0',           // warm architectural cream cardstock
  cream: '#efe4ce',           // limestone & architectural cream facade
  groundLight: '#dcd6c6',     // muted drafting-sheet light floor
  groundDark: '#c5bfb0',      // muted stone/slate ground tone

  slate: '#556575',           // slate blue-grey (transit, steelwork, engineer coat)
  slateLight: '#738596',
  slateDark: '#394654',

  terracotta: '#b85d43',      // weathered terracotta brick
  terracottaLight: '#d07a60',
  terracottaDark: '#8b412c',

  copperOxidized: '#4b7a78',  // oxidized canal copper
  copperLight: '#699794',
  copperDark: '#345856',

  ink: '#232733',             // blueprint ink
  blueprintInk: '#232733',
  blueprintBlue: '#355070',

  brass: '#c89b3c',           // drafting brass
  brassLight: '#dfba64',
  brassDark: '#967123',

  asphalt: '#63676f',         // asphalt stone roadbed
  asphaltLight: '#7f838c',
  asphaltDark: '#474a52',
  limestone: '#d4cab6',       // civic dressed masonry
  limestoneDark: '#afa38c',

  canalTurquoise: '#4e7c85',  // canal turquoise
  canalDeep: '#335962',
  foam: '#ece6d6',

  vermilion: '#c1442e',       // signal vermilion
  vermilionDark: '#912e1d',

  walnut: '#5f432c',          // timber walnut
  walnutLight: '#7d5c40',
  walnutDark: '#3f2a1a',

  oliveMuted: '#6f7e60',
  skin: '#ebd0b0',
  glowAmber: '#ffca64',
  shadowDay: '#7a5d42',
  shadowCool: '#2c3d59',
  hazeDay: '#cfc8b8',
};

const D = P2.draw2;
const { shade, mix, rgba, shape, drawnPiece, scallopTiles } = P2;

const STRUCT_T = 0.08;
const STRUCT_EDGE = 0.055;
const ACTOR_T = 0.05;
const ACTOR_EDGE = 0.045;
const PROFILE = -Math.PI / 2;

const rectCentered = (w, h) => [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]];

const smooth01 = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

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

function plainBack(col) {
  return (P) => {
    P.gradient(shade(col, 0.08), shade(col, -0.10), 0.5);
    P.felt(0.75);
    P.innerShade(shade(col, -0.5), { alpha: 0.25, blurPx: 8 });
  };
}

function paintMasonryWall({
  baseCol = SYSTEMS_PALETTE.limestone,
  brick = false,
  courses = true,
  copingCol = SYSTEMS_PALETTE.cream,
  plinthCol = SYSTEMS_PALETTE.slateDark,
  rivets = false,
} = {}) {
  return (P) => {
    const { box, U, px } = P;
    P.gradient(shade(baseCol, 0.10), shade(baseCol, -0.12), 0.45);
    P.felt(0.92);
    if (courses) {
      P.marks('brick', {
        color: brick ? SYSTEMS_PALETTE.terracottaDark : SYSTEMS_PALETTE.ink,
        alpha: brick ? 0.45 : 0.34,
        size: 0.075,
      });
    }
    P.layer((gg) => gg.fillRect(box.x0 - 0.04, box.y0 - 0.04, box.w + 0.08, box.h * 0.14 + 0.04),
      plinthCol, { lip: 0.7, depth: 0.7 });
    P.layer((gg) => gg.fillRect(box.x0 - 0.04, box.y1 - box.h * 0.10, box.w + 0.08, box.h * 0.12),
      copingCol, { lip: 0.8, depth: 0.75 });
    if (rivets) {
      P.marks('rivet', { color: SYSTEMS_PALETTE.brassDark, alpha: 0.7, size: 0.055 });
    }
    P.draw((gg) => {
      gg.strokeStyle = rgba(SYSTEMS_PALETTE.ink, 0.36);
      gg.lineWidth = Math.max(1.2 * px, U * 0.015);
      gg.beginPath();
      gg.moveTo(box.x0, box.y1 - box.h * 0.10);
      gg.lineTo(box.x1, box.y1 - box.h * 0.10);
      gg.stroke();
    });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.30, blurPx: 8 });
  };
}

function paintCanalWater({ deep = false } = {}) {
  return (P) => {
    const { box, r, U, px } = P;
    const base = deep ? SYSTEMS_PALETTE.canalDeep : SYSTEMS_PALETTE.canalTurquoise;
    P.gradient(shade(base, 0.10), shade(base, -0.14), 0.35);
    P.felt(0.75);
    P.layer((gg) => {
      gg.fillStyle = mix(base, SYSTEMS_PALETTE.copperLight, 0.35);
      gg.fillRect(box.x0 + box.w * 0.08, box.y0 + box.h * 0.06, box.w * 0.84, box.h * 0.88);
    }, base, { lip: 0.5, shadow: 0.4, depth: 0.5 });
    P.draw((gg) => {
      const n = Math.max(8, Math.round((box.w * box.h) * 0.9));
      for (let i = 0; i < n; i++) {
        const rx = box.x0 + box.w * (0.10 + r() * 0.80);
        const ry = box.y0 + box.h * (0.10 + r() * 0.80);
        const len = Math.max(0.25, U * (0.14 + r() * 0.18));
        gg.strokeStyle = i % 3 === 0 ? rgba(SYSTEMS_PALETTE.canalDeep, 0.55) : rgba(SYSTEMS_PALETTE.foam, 0.72);
        gg.lineWidth = Math.max(1.4 * px, U * 0.022);
        gg.lineCap = 'round';
        gg.beginPath();
        gg.moveTo(rx - len * 0.5, ry);
        gg.quadraticCurveTo(rx, ry + U * 0.03, rx + len * 0.5, ry);
        gg.stroke();
      }
    });
    P.innerShade(SYSTEMS_PALETTE.canalDeep, { alpha: 0.30, blurPx: 8 });
  };
}

function paintTimberPlanks(col = SYSTEMS_PALETTE.walnut, planks = 5, vertical = false) {
  return (P) => {
    const { box, U, r, px } = P;
    P.gradient(shade(col, 0.10), shade(col, -0.14), 0.45);
    P.felt(0.90);
    P.layer((gg) => {
      for (let i = 0; i < planks; i++) {
        const f0 = i / planks;
        const f1 = (i + 1) / planks;
        gg.fillStyle = i % 2 ? shade(col, -0.07) : shade(col, 0.06);
        if (vertical) {
          gg.fillRect(box.x0 + box.w * f0 + box.w * 0.008, box.y0, box.w * (f1 - f0) - box.w * 0.016, box.h);
        } else {
          gg.fillRect(box.x0, box.y0 + box.h * f0 + box.h * 0.008, box.w, box.h * (f1 - f0) - box.h * 0.016);
        }
      }
    }, col, { lip: 0.7, depth: 0.7 });
    P.draw((gg) => {
      gg.strokeStyle = rgba(SYSTEMS_PALETTE.ink, 0.45);
      gg.lineWidth = Math.max(1.2 * px, U * 0.015);
      for (let i = 0; i < 6; i++) {
        const y = box.y0 + box.h * (0.12 + r() * 0.76);
        const x = box.x0 + box.w * (0.1 + r() * 0.5);
        gg.beginPath();
        gg.moveTo(x, y);
        gg.lineTo(x + box.w * 0.3, y + (r() - 0.5) * U * 0.03);
        gg.stroke();
      }
    });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.30, blurPx: 6 });
  };
}

function paintLitWindows(P, rects, frameCol = SYSTEMS_PALETTE.slateDark) {
  for (const [wx, wy, ww, wh] of rects) {
    const fr = Math.min(ww, wh) * 0.12;
    P.layer((gg) => {
      gg.fillStyle = frameCol;
      gg.fillRect(wx - ww * 0.5 - fr, wy - fr, ww + 2 * fr, wh + 2 * fr);
      gg.fillStyle = SYSTEMS_PALETTE.cream;
      gg.fillRect(wx - ww * 0.5 - fr * 1.15, wy - fr * 1.4, ww + 2.3 * fr, fr * 0.9);
    }, frameCol, { lip: 0.7, depth: 0.65 });
    P.draw((gg) => {
      const gr = gg.createRadialGradient(wx, wy + wh * 0.5, 0, wx, wy + wh * 0.5, ww * 0.75);
      gr.addColorStop(0, '#fff2bc');
      gr.addColorStop(1, SYSTEMS_PALETTE.glowAmber);
      gg.fillStyle = gr;
      gg.fillRect(wx - ww * 0.5, wy, ww, wh);
      gg.fillStyle = frameCol;
      gg.fillRect(wx - fr * 0.35, wy, fr * 0.7, wh);
      gg.fillRect(wx - ww * 0.5, wy + wh * 0.5 - fr * 0.35, ww, fr * 0.7);
    });
    P.glow((gc) => {
      gc.fillRect(wx - ww * 0.5, wy, ww * 0.5 - fr * 0.35, wh * 0.5 - fr * 0.35);
      gc.fillRect(wx + fr * 0.35, wy, ww * 0.5 - fr * 0.35, wh * 0.5 - fr * 0.35);
      gc.fillRect(wx - ww * 0.5, wy + wh * 0.5 + fr * 0.35, ww * 0.5 - fr * 0.35, wh * 0.5 - fr * 0.35);
      gc.fillRect(wx + fr * 0.35, wy + wh * 0.5 + fr * 0.35, ww * 0.5 - fr * 0.35, wh * 0.5 - fr * 0.35);
    });
  }
}

/**
 * Zero-clip folded papercraft gable house assembly (strict >= 0.13 seam clearance between
 * front/gable/roof panels so cardClips(group).length === 0 while supporting userData.follow(p)).
 */
function paperBoxHouse({
  w = 4.8,
  d = 3.8,
  wallH = 3.4,
  roofH = 1.8,
  overhang = 0.24,
  paper,
  seed = 1,
  print = {},
  paints = {},
} = {}) {
  const g = new THREE.Group();
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE, back: 'kraft',
    pxPerUnit: print.pxPerUnit ?? 52, effects: print.effects ?? 1,
  };
  const gap = 0.14;

  // Front wall at z = 0
  const front = makeCard(shape.rect(w, wallH), {
    ...base, seed, paint: paints.front, folds: ['bottom'],
  });
  g.add(front);

  // Side gable walls starting strictly behind front slab (z from -gap to -(d + gap))
  const gablePtsL = [[gap, 0], [d + gap, 0], [d + gap, wallH], [d * 0.5 + gap, wallH + roofH], [gap, wallH]];
  const leftPivot = new THREE.Group();
  leftPivot.position.set(-w * 0.5, 0, 0);
  const leftGable = makeCard(gablePtsL, {
    ...base, seed: seed + 3, paint: paints.gable, folds: ['bottom'],
  });
  leftPivot.add(leftGable);
  g.add(leftPivot);

  const gablePtsR = [[-d - gap, 0], [-gap, 0], [-gap, wallH], [-d * 0.5 - gap, wallH + roofH], [-d - gap, wallH]];
  const rightPivot = new THREE.Group();
  rightPivot.position.set(w * 0.5, 0, 0);
  const rightGable = makeCard(gablePtsR, {
    ...base, seed: seed + 5, paint: paints.gable, folds: ['bottom'],
  });
  rightPivot.add(rightGable);
  g.add(rightPivot);

  // Back wall closing rear strictly behind gables (z = -(d + gap * 2))
  const backWall = makeCard(shape.rect(w, wallH), {
    ...base, seed: seed + 6, paint: paints.gable, folds: ['bottom'],
  });
  backWall.position.set(0, 0, -(d + gap * 2));
  backWall.rotation.y = Math.PI;
  g.add(backWall);

  // Roof slopes sitting proud of gable top edge & clear of ridge by >= 0.14
  const phi = Math.atan2(roofH, d * 0.5);
  const slopeLen = Math.hypot(d * 0.5, roofH) - 0.10;
  const roofW = w + overhang * 2;
  const nLift = 0.14;

  const roofFrontPivot = new THREE.Group();
  roofFrontPivot.position.set(0, wallH + nLift * Math.cos(phi), -gap + nLift * Math.sin(phi));
  const roofFrontCard = makeCard(shape.rect(roofW, slopeLen), {
    ...base, seed: seed + 7, paint: paints.roof, folds: ['top'],
  });
  roofFrontPivot.add(roofFrontCard);
  g.add(roofFrontPivot);

  const roofBackPivot = new THREE.Group();
  roofBackPivot.position.set(0, wallH + nLift * Math.cos(phi), -(d + gap) - nLift * Math.sin(phi));
  const roofBackCard = makeCard(shape.rect(roofW, slopeLen), {
    ...base, seed: seed + 9, paint: paints.roof, folds: ['top'],
  });
  roofBackCard.rotation.y = Math.PI;
  roofBackPivot.add(roofBackCard);
  g.add(roofBackPivot);

  // Ridge frame cleanly above the ridge gap
  const ridge = new THREE.Group();
  ridge.position.set(0, wallH + roofH + 0.15, -(d * 0.5 + gap));
  g.add(ridge);

  g.userData.parts = { front, left: leftGable, right: rightGable, back: backWall, roofFront: roofFrontCard, roofBack: roofBackCard, ridge };
  g.userData.ridge = ridge;
  g.userData.follow = (p) => {
    const k1 = smooth01(0.05, 0.6, p ?? 1);
    const k2 = smooth01(0.4, 0.95, p ?? 1);
    leftPivot.rotation.y = Math.PI * 0.5 * k1;
    rightPivot.rotation.y = -Math.PI * 0.5 * k1;
    roofFrontPivot.rotation.x = -(Math.PI * 0.5 - phi) * k2;
    roofBackPivot.rotation.x = (Math.PI * 0.5 - phi) * k2;
  };
  g.userData.follow(1);
  return g;
}

/**
 * Zero-clip octagonal smock tower (`8` gapped wall panels + `8` gapped pyramid roof facets + finial cap)
 * so cardClips(group).length === 0 across all poses.
 */
function paperOctagonTower({ r = 2.3, h = 5.2, roofH = 2.4, paper, seed = 1, print = {}, paints = {} } = {}) {
  const g = new THREE.Group();
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE, back: 'kraft',
    pxPerUnit: print.pxPerUnit ?? 52, effects: print.effects ?? 1,
  };
  const N = 8;
  const apothem = r * Math.cos(Math.PI / N);
  const fullSide = 2 * r * Math.sin(Math.PI / N);
  const wallW = fullSide - 0.18;

  for (let i = 0; i < N; i++) {
    const ang = (i / N) * Math.PI * 2;
    const panel = makeCard(shape.rect(wallW, h), {
      ...base, seed: seed + i * 3, paint: paints.wall, folds: ['bottom'],
    });
    const holder = new THREE.Group();
    holder.rotation.y = ang;
    panel.position.set(0, 0, apothem);
    holder.add(panel);
    g.add(holder);
  }

  // Pyramid roof facets starting 0.14 above walls & stopping 0.45 before peak apex under turret cap
  const roofBaseR = apothem + 0.08;
  const roofBaseW = fullSide - 0.26;
  const roofSlope = Math.hypot(roofBaseR, roofH);
  const tilt = Math.atan2(roofBaseR, roofH);
  const triPts = [
    [-roofBaseW * 0.5, 0],
    [roofBaseW * 0.5, 0],
    [0.03, roofSlope - 0.45],
    [-0.03, roofSlope - 0.45],
  ];

  for (let i = 0; i < N; i++) {
    const ang = (i / N) * Math.PI * 2;
    const tri = makeCard(triPts, {
      ...base, seed: seed + 40 + i * 3, paint: paints.roof, folds: ['bottom'],
    });
    const holder = new THREE.Group();
    holder.rotation.y = ang;
    const pv = new THREE.Group();
    pv.position.set(0, h + 0.14, roofBaseR);
    pv.rotation.x = -tilt;
    pv.add(tri);
    holder.add(pv);
    g.add(holder);
  }

  const cap = makeCard(shape.ngon(8, 0.52), {
    ...base, thickness: 0.06, edgeWidth: 0.04, seed: seed + 90, back: 'mirror', folds: [],
    paint: (P) => { P.fill(SYSTEMS_PALETTE.brass); P.felt(0.8); },
  });
  cap.rotation.x = -Math.PI / 2;
  cap.position.set(0, h + roofH + 0.14, 0);
  g.add(cap);

  g.userData.follow = () => {};
  return g;
}

// ===============================================================================================================
// 1. CANAL LOCK GATE (masonry chamber, animated mitre gates & animated water level)
// ===============================================================================================================

/**
 * Miniature hydraulic canal lock chamber with gapped masonry lock walls, mooring bollards,
 * hinged timber-and-copper mitre gates (`setGateOpen(0..1)`), and an animated chamber water surface
 * (`setWaterLevel(0..1)`). Channel runs along local Z; zero cardClips across all gate/water states.
 */
export function buildCanalLockGate({ w = 5.6, d = 10.0, h = 4.2, paper, seed = 101, print = {} } = {}) {
  const g = new THREE.Group();
  const wallW = 1.45;
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE,
    pxPerUnit: print.pxPerUnit ?? 54, effects: print.effects ?? 1,
  };

  const paintWallFace = (isLeft) => (P) => {
    paintMasonryWall({
      baseCol: SYSTEMS_PALETTE.limestone,
      brick: false,
      copingCol: SYSTEMS_PALETTE.cream,
      plinthCol: SYSTEMS_PALETTE.slateDark,
    })(P);
    const { box } = P;
    const gx = isLeft ? box.x0 + box.w * 0.56 : box.x0 + box.w * 0.44;
    P.layer((gg) => {
      gg.fillStyle = SYSTEMS_PALETTE.brass;
      gg.fillRect(gx - 0.14, box.y0 + box.h * 0.14, 0.28, box.h * 0.72);
    }, SYSTEMS_PALETTE.brass, { lip: 0.7, depth: 0.65 });
    P.draw((gg) => {
      gg.fillStyle = SYSTEMS_PALETTE.ink;
      for (let i = 0; i < 6; i++) {
        const ty = box.y0 + box.h * (0.20 + i * 0.105);
        gg.fillRect(gx - 0.11, ty, 0.22, 0.04);
      }
    });
  };

  const paintWallDeck = (P) => {
    const { box } = P;
    P.gradient(shade(SYSTEMS_PALETTE.cream, 0.04), shade(SYSTEMS_PALETTE.limestoneDark, -0.06), 0.35);
    P.felt(0.88);
    P.marks('brick', { color: SYSTEMS_PALETTE.ink, alpha: 0.24, size: 0.08 });
    P.layer((gg) => {
      gg.fillRect(box.x0, box.y0 + box.h * 0.06, box.w, box.h * 0.12);
    }, SYSTEMS_PALETTE.slate, { lip: 0.6 });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.22, blurPx: 8 });
  };

  const bollardSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.slateDark);
    D.rect(gg, -0.22, 0, 0.44, 0.16, 0.04);
    gg.fillStyle = ink(SYSTEMS_PALETTE.ink);
    D.rect(gg, -0.14, 0.12, 0.28, 0.48, 0.06);
    gg.fillStyle = ink(SYSTEMS_PALETTE.brass);
    D.ell(gg, 0, 0.60, 0.18, 0.11);
  }, { w: 0.68, h: 0.88, res: 54, name: 'lock-bollard' });

  for (const side of [-1, 1]) {
    const isLeft = side < 0;
    const innerX = side * (w * 0.5);
    const outerX = side * (w * 0.5 + wallW);
    const midX = side * (w * 0.5 + wallW * 0.5);

    const innerFace = makeCard(shape.rect(d, h), {
      ...base, seed: seed + (isLeft ? 1 : 2), back: 'mirror', folds: ['bottom'],
      paint: paintWallFace(isLeft),
    });
    innerFace.position.set(innerX, 0, 0);
    innerFace.rotation.y = isLeft ? Math.PI / 2 : -Math.PI / 2;
    g.add(innerFace);

    const outerFace = makeCard(shape.rect(d, h), {
      ...base, seed: seed + (isLeft ? 3 : 4), back: 'mirror', folds: ['bottom'],
      paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.limestoneDark }),
    });
    outerFace.position.set(outerX, 0, 0);
    outerFace.rotation.y = isLeft ? -Math.PI / 2 : Math.PI / 2;
    g.add(outerFace);

    // Top masonry walkway deck strictly above & clear between inner & outer walls (y = h + 0.10)
    const wallDeck = makeCard(rectCentered(wallW - 0.18, d - 0.16), {
      ...base, seed: seed + (isLeft ? 5 : 6), back: 'mirror', folds: [],
      paint: paintWallDeck,
    });
    wallDeck.rotation.x = -Math.PI / 2;
    wallDeck.position.set(midX, h + 0.10, 0);
    g.add(wallDeck);

    // End cheek caps closing front & rear ends (0.14 clear in Z)
    for (const endZ of [-1, 1]) {
      const cap = makeCard(shape.rect(wallW - 0.18, h), {
        ...base, seed: seed + 10 + (isLeft ? 2 : 4) + (endZ > 0 ? 1 : 0),
        folds: ['bottom'], back: 'mirror',
        paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.limestoneDark, courses: true }),
      });
      cap.position.set(midX, 0, endZ * (d * 0.5 + 0.14));
      g.add(cap);
    }

    // Mooring bollards standing cleanly 0.08 above top deck surface
    for (const bz of [-d * 0.28, d * 0.28]) {
      const bCard = makeCard(bollardSpec[0], {
        ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 20, back: 'mirror', paint: bollardSpec[1],
      });
      bCard.position.set(midX, h + 0.20, bz);
      g.add(bCard);
    }
  }

  // Hydraulic capstan gear wheel on left lock deck (0.10 above deck surface)
  const capstanSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.copperOxidized);
    D.rect(gg, -0.34, 0, 0.68, 0.72, 0.08);
    gg.fillStyle = ink(SYSTEMS_PALETTE.brass);
    D.ell(gg, 0, 0.78, 0.36, 0.36);
    gg.fillStyle = ink(SYSTEMS_PALETTE.ink, 'print');
    D.ell(gg, 0, 0.78, 0.12, 0.12);
    gg.fillStyle = ink(SYSTEMS_PALETTE.vermilion, 'print');
    D.rect(gg, -0.26, 0.74, 0.52, 0.08);
  }, { w: 0.98, h: 1.35, res: 54, name: 'lock-capstan' });
  const capstan = makeCard(capstanSpec[0], {
    ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 30, back: 'mirror', paint: capstanSpec[1],
  });
  capstan.position.set(-(w * 0.5 + wallW * 0.5), h + 0.20, d * 0.38);
  g.add(capstan);

  // Downstream hinged mitre gate pair at z = +d * 0.36
  const gateZ = d * 0.36;
  const gateH = h * 0.94;
  const hingeInset = 0.22;
  const leafW = (w - hingeInset * 2) * 0.475;
  const mitreClosedAngle = 0.28;
  const gateOpenAngle = Math.PI / 2 - 0.18;

  const paintMitreGate = (side) => (P) => {
    const { box } = P;
    paintTimberPlanks(SYSTEMS_PALETTE.walnut, 6, true)(P);
    P.layer((gg) => {
      gg.fillStyle = SYSTEMS_PALETTE.copperOxidized;
      gg.fillRect(box.x0, box.y0 + box.h * 0.06, box.w, box.h * 0.12);
      gg.fillRect(box.x0, box.y0 + box.h * 0.46, box.w, box.h * 0.11);
      gg.fillRect(box.x0, box.y1 - box.h * 0.15, box.w, box.h * 0.14);
    }, SYSTEMS_PALETTE.copperOxidized, { lip: 0.7, depth: 0.7 });
    P.layer((gg) => {
      const bx = side < 0 ? box.x0 + box.w * 0.06 : box.x1 - box.w * 0.18;
      gg.fillStyle = SYSTEMS_PALETTE.brass;
      gg.fillRect(bx, box.y0, box.w * 0.12, box.h);
    }, SYSTEMS_PALETTE.brass, { lip: 0.7, depth: 0.65 });
    P.layer((gg) => {
      const px = (box.x0 + box.x1) * 0.5 - box.w * 0.22;
      gg.fillStyle = SYSTEMS_PALETTE.slateDark;
      gg.fillRect(px, box.y0 + box.h * 0.18, box.w * 0.44, box.h * 0.24);
    }, SYSTEMS_PALETTE.slateDark, { lip: 0.6 });
    P.marks('rivet', { color: SYSTEMS_PALETTE.brassLight, alpha: 0.7, size: 0.045 });
  };

  const leftLeafPivot = new THREE.Group();
  leftLeafPivot.position.set(-(w * 0.5 - hingeInset), 0, gateZ);
  g.add(leftLeafPivot);
  const leftLeafPts = shape.rect(leafW, gateH).map(([x, y]) => [x + leafW * 0.5, y]);
  const leftLeaf = makeCard(leftLeafPts, {
    ...base, seed: seed + 41, back: 'mirror', folds: ['bottom'], paint: paintMitreGate(-1),
  });
  leftLeafPivot.add(leftLeaf);

  const rightLeafPivot = new THREE.Group();
  rightLeafPivot.position.set(w * 0.5 - hingeInset, 0, gateZ);
  g.add(rightLeafPivot);
  const rightLeafPts = shape.rect(leafW, gateH).map(([x, y]) => [x - leafW * 0.5, y]);
  const rightLeaf = makeCard(rightLeafPts, {
    ...base, seed: seed + 42, back: 'mirror', folds: ['bottom'], paint: paintMitreGate(1),
  });
  rightLeafPivot.add(rightLeaf);

  // Upstream vertical-sliding weir/lock gate at z = -d * 0.35
  const rearGateZ = -d * 0.35;
  const rearGateW = w - 0.36;
  const rearGatePivot = new THREE.Group();
  rearGatePivot.position.set(0, 0, rearGateZ);
  g.add(rearGatePivot);
  const rearGateCard = makeCard(shape.rect(rearGateW, gateH * 0.92), {
    ...base, seed: seed + 45, back: 'mirror', folds: ['bottom'], paint: paintMitreGate(-1),
  });
  rearGatePivot.add(rearGateCard);

  // Centered water surfaces: downWater [+3.90..+5.00], chamberWater [-3.10..+0.80], upWater [-5.00..-3.90]
  const waterW = w - 0.40;
  const lowWaterY = h * 0.18;
  const highWaterY = h * 0.78;

  const downWater = makeCard(rectCentered(waterW, d * 0.11), {
    ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 50, folds: [], back: 'mirror',
    paint: paintCanalWater({ deep: false }),
  });
  downWater.rotation.x = -Math.PI / 2;
  downWater.position.set(0, lowWaterY, d * 0.445);
  g.add(downWater);

  const chamberWater = makeCard(rectCentered(waterW, d * 0.39), {
    ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 51, folds: [], back: 'mirror',
    paint: paintCanalWater({ deep: false }),
  });
  chamberWater.rotation.x = -Math.PI / 2;
  chamberWater.position.set(0, lowWaterY, -d * 0.115);
  g.add(chamberWater);

  const upWater = makeCard(rectCentered(waterW, d * 0.11), {
    ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 52, folds: [], back: 'mirror',
    paint: paintCanalWater({ deep: true }),
  });
  upWater.rotation.x = -Math.PI / 2;
  upWater.position.set(0, highWaterY, -d * 0.445);
  g.add(upWater);

  g.userData.setGateOpen = (u) => {
    const k = Math.max(0, Math.min(1, u));
    // Positive rotY swings +x upstream (-z); negative rotY swings -x upstream (-z)
    leftLeafPivot.rotation.y = mitreClosedAngle + (gateOpenAngle - mitreClosedAngle) * k;
    rightLeafPivot.rotation.y = -mitreClosedAngle - (gateOpenAngle - mitreClosedAngle) * k;
  };
  g.userData.setWaterLevel = (u) => {
    const k = Math.max(0, Math.min(1, u));
    chamberWater.position.y = lowWaterY + (highWaterY - lowWaterY) * k;
  };
  g.userData.setRearGate = (u) => {
    const k = Math.max(0, Math.min(1, u));
    rearGatePivot.position.y = k * (h * 0.55);
  };
  g.userData.follow = () => {};
  g.userData.setGateOpen(0.15);
  g.userData.setWaterLevel(0.65);
  return g;
}

// ===============================================================================================================
// 2. WATERWHEEL MILL (brick/timber millhouse, rotating cut-out wheel, flume chute & sluice gate)
// ===============================================================================================================

/**
 * Hydraulic waterwheel workshop mill (zero-clip folded masonry + timber millhouse, elevated overhead
 * flume chute, sliding sluice gate via `setSluice(0..1)`, and spinning spoked wheel on `userData.wheelPivot`).
 */
export function buildWaterwheelMill({ w = 5.4, d = 4.2, wallH = 3.4, roofH = 2.0, paper, seed = 201, print = {} } = {}) {
  const g = new THREE.Group();
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE,
    pxPerUnit: print.pxPerUnit ?? 54, effects: print.effects ?? 1,
  };

  const paintMillFront = (P) => {
    const { box } = P;
    paintMasonryWall({
      baseCol: SYSTEMS_PALETTE.terracotta,
      brick: true,
      copingCol: SYSTEMS_PALETTE.cream,
      plinthCol: SYSTEMS_PALETTE.slateDark,
    })(P);
    P.layer((gg) => {
      const tw = box.w * 0.06;
      gg.fillRect(box.x0 + box.w * 0.06, box.y0 + box.h * 0.14, tw, box.h * 0.76);
      gg.fillRect(box.x1 - box.w * 0.06 - tw, box.y0 + box.h * 0.14, tw, box.h * 0.76);
      gg.fillRect(box.x0, box.y0 + box.h * 0.50, box.w, tw * 0.9);
    }, SYSTEMS_PALETTE.walnutDark, { lip: 0.65 });
    const dx = box.x0 + box.w * 0.28;
    const dw = box.w * 0.22;
    const dh = box.h * 0.44;
    P.layer((gg) => {
      gg.beginPath();
      gg.moveTo(dx - dw * 0.5, box.y0);
      gg.lineTo(dx - dw * 0.5, box.y0 + dh * 0.72);
      gg.arc(dx, box.y0 + dh * 0.72, dw * 0.5, Math.PI, 0, true);
      gg.lineTo(dx + dw * 0.5, box.y0);
      gg.closePath();
      gg.fill();
    }, SYSTEMS_PALETTE.walnut, { lip: 0.7 });
    paintLitWindows(P, [
      [box.x0 + box.w * 0.72, box.y0 + box.h * 0.26, box.w * 0.17, box.h * 0.19],
      [box.x0 + box.w * 0.34, box.y0 + box.h * 0.62, box.w * 0.16, box.h * 0.19],
      [box.x0 + box.w * 0.68, box.y0 + box.h * 0.62, box.w * 0.16, box.h * 0.19],
    ]);
  };

  const paintMillGable = (P) => {
    const { box } = P;
    paintMasonryWall({
      baseCol: SYSTEMS_PALETTE.terracotta,
      brick: true,
      copingCol: SYSTEMS_PALETTE.cream,
      plinthCol: SYSTEMS_PALETTE.slateDark,
    })(P);
    paintLitWindows(P, [
      [(box.x0 + box.x1) * 0.5, box.y0 + box.h * 0.56, box.w * 0.19, box.h * 0.16],
    ]);
  };

  const paintMillRoof = (P) => {
    const { box } = P;
    P.gradient(SYSTEMS_PALETTE.slateLight, SYSTEMS_PALETTE.slateDark, 0.45);
    P.felt(0.90);
    scallopTiles(P, box, { color: SYSTEMS_PALETTE.slate, rows: 5 });
    P.layer((gg) => gg.fillRect(box.x0 - 0.1, box.y1 - box.h * 0.10, box.w + 0.2, box.h * 0.12),
      SYSTEMS_PALETTE.copperOxidized, { lip: 0.75 });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.30, blurPx: 8 });
  };

  const mill = paperBoxHouse({
    w, d, wallH, roofH, overhang: 0.24, paper, seed, print,
    paints: { front: paintMillFront, gable: paintMillGable, roof: paintMillRoof },
  });
  g.add(mill);

  // Brick chimney seated cleanly on ridge frame
  const ch = makeCard(shape.rect(0.76, 1.35), {
    ...base, seed: seed + 12, back: 'kraft', folds: ['bottom'],
    paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.terracottaDark, brick: true, copingCol: SYSTEMS_PALETTE.slateDark }),
  });
  ch.position.set(-w * 0.24, 0, 0);
  mill.userData.ridge.add(ch);

  // Multi-layer spoked waterwheel on right gable (+x)
  const wheelR = Math.min(wallH * 0.41, 1.48);
  const wheelMount = new THREE.Group();
  wheelMount.position.set(w * 0.5 + 0.72, wheelR + 0.18, -(d * 0.5 + 0.14));
  wheelMount.rotation.y = Math.PI / 2;
  g.add(wheelMount);

  const wheelPivot = new THREE.Group();
  wheelMount.add(wheelPivot);

  const circlePoly = (rad, segs = 28) => {
    const pts = [];
    for (let i = 0; i < segs; i++) {
      const a = (i / segs) * Math.PI * 2;
      pts.push([Math.cos(a) * rad, Math.sin(a) * rad]);
    }
    return pts;
  };

  const wheelHoles = [];
  const nSpokes = 6;
  const innerR = wheelR * 0.28;
  const outerHoleR = wheelR * 0.72;
  for (let i = 0; i < nSpokes; i++) {
    const a0 = (i / nSpokes) * Math.PI * 2 + 0.18;
    const a1 = ((i + 1) / nSpokes) * Math.PI * 2 - 0.18;
    const mid = (a0 + a1) * 0.5;
    wheelHoles.push([
      [Math.cos(a0) * innerR, Math.sin(a0) * innerR],
      [Math.cos(a0) * outerHoleR, Math.sin(a0) * outerHoleR],
      [Math.cos(mid) * outerHoleR, Math.sin(mid) * outerHoleR],
      [Math.cos(a1) * outerHoleR, Math.sin(a1) * outerHoleR],
      [Math.cos(a1) * innerR, Math.sin(a1) * innerR],
    ]);
  }

  const paintWheelRim = (col) => (P) => {
    const { box } = P;
    P.gradient(shade(col, 0.12), shade(col, -0.14), 0.45);
    P.felt(0.90);
    P.layer((gg) => {
      gg.strokeStyle = SYSTEMS_PALETTE.brass;
      gg.lineWidth = box.w * 0.04;
      gg.beginPath();
      gg.arc(0, 0, wheelR * 0.84, 0, Math.PI * 2);
      gg.stroke();
    }, SYSTEMS_PALETTE.brass, { lip: 0.7 });
    P.marks('rivet', { color: SYSTEMS_PALETTE.ink, alpha: 0.5, size: 0.045 });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.30, blurPx: 6 });
  };

  const outerWheelPts = circlePoly(wheelR, 28);
  const wheelInner = makeCard(outerWheelPts, {
    ...base, seed: seed + 21, back: 'mirror', folds: [], holes: wheelHoles,
    paint: paintWheelRim(SYSTEMS_PALETTE.walnutDark),
  });
  wheelInner.position.z = -0.22;

  const paddlePts = circlePoly(wheelR * 1.04, 16);
  const wheelPaddles = makeCard(paddlePts, {
    ...base, seed: seed + 22, back: 'mirror', folds: [], holes: wheelHoles,
    paint: (P) => {
      P.gradient(SYSTEMS_PALETTE.copperOxidized, SYSTEMS_PALETTE.copperDark, 0.4);
      P.felt(0.88);
      P.draw((gg) => {
        for (let i = 0; i < 12; i++) {
          const a = (i / 12) * Math.PI * 2;
          gg.save();
          gg.rotate(a);
          gg.fillStyle = SYSTEMS_PALETTE.brass;
          gg.fillRect(wheelR * 0.74, -0.05, wheelR * 0.28, 0.10);
          gg.restore();
        }
      });
    },
  });
  wheelPaddles.position.z = 0;

  const wheelOuter = makeCard(outerWheelPts, {
    ...base, seed: seed + 23, back: 'mirror', folds: [], holes: wheelHoles,
    paint: paintWheelRim(SYSTEMS_PALETTE.walnut),
  });
  wheelOuter.position.z = 0.22;

  const hubCap = makeCard(circlePoly(wheelR * 0.26, 12), {
    ...base, seed: seed + 24, back: 'mirror', folds: [],
    paint: (P) => {
      P.gradient(SYSTEMS_PALETTE.brassLight, SYSTEMS_PALETTE.brassDark, 0.45);
      P.felt(0.8);
      P.draw((gg) => {
        gg.fillStyle = SYSTEMS_PALETTE.ink;
        gg.beginPath();
        gg.arc(0, 0, wheelR * 0.08, 0, Math.PI * 2);
        gg.fill();
      });
    },
  });
  hubCap.position.z = 0.34;
  wheelPivot.add(wheelInner, wheelPaddles, wheelOuter, hubCap);

  // Overhead flume chute standing cleanly above wheel
  const flumeY = wheelR * 2 + 0.36;
  const flumeLen = d * 0.88;
  const flumeCenterZ = -(d * 0.5 + 0.14) - flumeLen * 0.46;
  const flumeX = w * 0.5 + 0.72;
  const flumeW = 0.62;
  const flumeH = 0.42;

  const flumeGroup = new THREE.Group();
  flumeGroup.position.set(flumeX, flumeY, flumeCenterZ);
  g.add(flumeGroup);

  for (const sx of [-flumeW * 0.5, flumeW * 0.5]) {
    const sideCard = makeCard(shape.rect(flumeLen, flumeH), {
      ...base, seed: seed + 30, back: 'mirror', folds: [],
      paint: paintTimberPlanks(SYSTEMS_PALETTE.walnut, 2, false),
    });
    sideCard.position.set(sx, 0, 0);
    sideCard.rotation.y = Math.PI / 2;
    flumeGroup.add(sideCard);
  }
  const flumeBed = makeCard(rectCentered(flumeW - 0.18, flumeLen - 0.10), {
    ...base, thickness: 0.05, seed: seed + 31, back: 'mirror', folds: [],
    paint: paintTimberPlanks(SYSTEMS_PALETTE.walnutDark, 4, true),
  });
  flumeBed.rotation.x = -Math.PI / 2;
  flumeBed.position.set(0, 0.04, 0);
  flumeGroup.add(flumeBed);

  const flumeWater = makeCard(rectCentered(flumeW - 0.20, flumeLen - 0.12), {
    ...base, thickness: 0.05, seed: seed + 32, back: 'mirror', folds: [],
    paint: paintCanalWater({ deep: false }),
  });
  flumeWater.rotation.x = -Math.PI / 2;
  flumeWater.position.set(0, 0.22, 0);
  flumeGroup.add(flumeWater);

  // Flume support trestle post behind wheel sweep (clearing flume Z end)
  const trestle = makeCard(shape.rect(flumeW + 0.24, flumeY - 0.10), {
    ...base, seed: seed + 35, back: 'mirror', folds: ['bottom'],
    holes: [
      [[-0.18, 0.25], [0.18, 0.25], [0.18, flumeY * 0.52], [-0.18, flumeY * 0.52]],
    ],
    paint: paintTimberPlanks(SYSTEMS_PALETTE.walnutDark, 3, true),
  });
  trestle.position.set(flumeX, 0, flumeCenterZ - flumeLen * 0.5 - 0.14);
  g.add(trestle);

  // Sliding sluice gate at spout end of flume
  const sluiceGroup = new THREE.Group();
  sluiceGroup.position.set(0, 0.04, flumeLen * 0.5 + 0.14);
  flumeGroup.add(sluiceGroup);
  const sluiceCard = makeCard(shape.rect(flumeW - 0.12, flumeH * 1.1), {
    ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 36, back: 'mirror', folds: [],
    paint: (P) => {
      P.gradient(SYSTEMS_PALETTE.copperOxidized, SYSTEMS_PALETTE.copperDark, 0.4);
      P.felt(0.85);
      P.layer((gg) => gg.fillRect(P.box.x0 + P.box.w * 0.4, P.box.y0, P.box.w * 0.2, P.box.h),
        SYSTEMS_PALETTE.brass, { lip: 0.7 });
      P.marks('rivet', { color: SYSTEMS_PALETTE.brassLight, size: 0.07 });
    },
  });
  sluiceGroup.add(sluiceCard);

  g.userData.wheelPivot = wheelPivot;
  g.userData.setSluice = (u) => {
    const k = Math.max(0, Math.min(1, u));
    sluiceGroup.position.y = 0.04 + k * 0.52;
  };
  g.userData.follow = (p) => mill.userData.follow(p);
  g.userData.setSluice(0.65);
  g.userData.follow(1);
  return g;
}

// ===============================================================================================================
// 3. AQUEDUCT ARCH (multi-tier stone/terracotta viaduct arches + open water trough along deck)
// ===============================================================================================================

/**
 * Multi-tier Roman/civic viaduct aqueduct with open lower arch bays, pierced upper arcade arches,
 * stone pier cross-ribs, and a centered open turquoise water trough running along the top deck.
 */
export function buildAqueductArch({ bays = 3, spanW = 4.0, h = 6.2, d = 2.6, paper, seed = 301, print = {} } = {}) {
  const g = new THREE.Group();
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE,
    pxPerUnit: print.pxPerUnit ?? 48, effects: print.effects ?? 1,
  };

  const totalW = bays * spanW;
  const hw = totalW * 0.5;
  const pierW = spanW * 0.28;
  const lowerArchH = h * 0.45;
  const lowerCrownY = h * 0.54;
  const upperBaseY = h * 0.58;
  const upperTopY = h * 0.80;
  const deckFloorY = h * 0.85;
  const parapetTopY = h * 1.06;

  const archPts = [[-hw, 0]];
  for (let b = 0; b < bays; b++) {
    const xL = -hw + b * spanW + pierW * 0.5;
    const xR = -hw + (b + 1) * spanW - pierW * 0.5;
    const cx = (xL + xR) * 0.5;
    const rx = (xR - xL) * 0.5;
    const springY = lowerArchH * 0.48;
    archPts.push([xL, 0], [xL, springY]);
    for (let s = 1; s < 14; s++) {
      const a = Math.PI - (s / 14) * Math.PI;
      archPts.push([cx + Math.cos(a) * rx, springY + Math.sin(a) * (lowerArchH - springY)]);
    }
    archPts.push([xR, springY], [xR, 0]);
  }
  archPts.push([hw, 0], [hw, parapetTopY], [-hw, parapetTopY]);

  const upperHoles = [];
  const subCount = bays * 2;
  const subSpan = totalW / subCount;
  for (let i = 0; i < subCount; i++) {
    const cx = -hw + (i + 0.5) * subSpan;
    const rx = subSpan * 0.28;
    const springY = upperBaseY + (upperTopY - upperBaseY) * 0.48;
    const hole = [[cx - rx, upperBaseY], [cx + rx, upperBaseY], [cx + rx, springY]];
    for (let s = 1; s < 10; s++) {
      const a = (s / 10) * Math.PI;
      hole.push([cx + Math.cos(a) * rx, springY + Math.sin(a) * (upperTopY - springY)]);
    }
    hole.push([cx - rx, springY]);
    upperHoles.push(hole);
  }

  const paintArcade = (P) => {
    const { box, U } = P;
    P.gradient(shade(SYSTEMS_PALETTE.limestone, 0.12), shade(SYSTEMS_PALETTE.limestoneDark, -0.10), 0.45);
    P.felt(0.94);
    P.marks('brick', { color: SYSTEMS_PALETTE.ink, alpha: 0.38, size: 0.055 });
    P.layer((gg) => {
      gg.fillRect(box.x0 - 0.1, lowerCrownY - 0.12, box.w + 0.2, 0.26);
      gg.fillRect(box.x0 - 0.1, deckFloorY - 0.08, box.w + 0.2, 0.22);
      gg.fillRect(box.x0 - 0.1, parapetTopY - 0.18, box.w + 0.2, 0.22);
    }, SYSTEMS_PALETTE.cream, { lip: 0.75, depth: 0.75 });
    P.layer((gg) => {
      for (let b = 0; b < bays; b++) {
        const cx = -hw + (b + 0.5) * spanW;
        const rx = (spanW - pierW) * 0.54;
        const springY = lowerArchH * 0.48;
        gg.beginPath();
        gg.ellipse(cx, springY, rx, (lowerArchH - springY) * 1.12, 0, 0, Math.PI);
        gg.lineWidth = Math.max(0.14, U * 0.04);
        gg.strokeStyle = SYSTEMS_PALETTE.terracotta;
        gg.stroke();
      }
    }, SYSTEMS_PALETTE.terracotta, { lip: 0.6 });
    P.draw((gg) => {
      gg.fillStyle = SYSTEMS_PALETTE.copperOxidized;
      for (let i = 0; i < subCount; i++) {
        const cx = -hw + (i + 0.5) * subSpan;
        gg.fillRect(cx - 0.14, deckFloorY + 0.18, 0.28, 0.14);
      }
    });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 8 });
  };

  for (const sz of [1, -1]) {
    const face = makeCard(archPts, {
      ...base, seed: seed + (sz > 0 ? 1 : 2), back: 'mirror', folds: ['bottom'], holes: upperHoles,
      paint: paintArcade,
    });
    face.position.z = sz * (d * 0.5);
    g.add(face);
  }

  const ribDepth = d - 0.26;
  const ribH = deckFloorY - 0.10;
  for (let b = 0; b <= bays; b++) {
    const px = -hw + b * spanW + (b === 0 ? pierW * 0.25 : b === bays ? -pierW * 0.25 : 0);
    const rib = makeCard(shape.rect(ribDepth, ribH), {
      ...base, seed: seed + 10 + b, back: 'mirror', folds: ['bottom'],
      paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.limestoneDark }),
    });
    rib.position.set(px, 0, 0);
    rib.rotation.y = Math.PI / 2;
    g.add(rib);
  }

  // Centered trough floor & water card strictly clear inside front & rear arcade walls
  const troughFloor = makeCard(rectCentered(totalW - 0.22, d - 0.28), {
    ...base, thickness: 0.06, seed: seed + 40, back: 'mirror', folds: [],
    paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.copperDark, courses: false }),
  });
  troughFloor.rotation.x = -Math.PI / 2;
  troughFloor.position.set(0, deckFloorY, 0);
  g.add(troughFloor);

  const troughWater = makeCard(rectCentered(totalW - 0.26, d - 0.32), {
    ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 41, back: 'mirror', folds: [],
    paint: paintCanalWater({ deep: false }),
  });
  troughWater.rotation.x = -Math.PI / 2;
  troughWater.position.set(0, deckFloorY + 0.14, 0);
  g.add(troughWater);

  g.userData.follow = () => {};
  return g;
}

// ===============================================================================================================
// 4. POLDER WINDMILL (octagonal drainage smock mill, rotating sailsPivot, scoop drainage chute)
// ===============================================================================================================

/**
 * Dutch-style polder drainage windmill (zero-clip octagonal smock tower, spinning 4-blade paper sails
 * on `userData.sailsPivot`, plus a timber/copper Archimedean drainage scoop chute at its base).
 */
export function buildPolderWindmill({ r = 2.3, h = 5.2, roofH = 2.4, paper, seed = 401, print = {} } = {}) {
  const g = new THREE.Group();
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE,
    pxPerUnit: print.pxPerUnit ?? 52, effects: print.effects ?? 1,
  };

  const millTower = paperOctagonTower({
    r, h, roofH, paper, seed, print,
    paints: {
      wall: (P) => {
        const { box } = P;
        P.gradient(shade(SYSTEMS_PALETTE.cream, 0.06), shade(SYSTEMS_PALETTE.limestoneDark, -0.06), 0.45);
        P.felt(0.92);
        P.layer((gg) => gg.fillRect(box.x0, box.y0, box.w, box.h * 0.34),
          SYSTEMS_PALETTE.terracotta, { lip: 0.7 });
        P.marks('brick', {
          color: SYSTEMS_PALETTE.terracottaDark, alpha: 0.48, size: 0.065,
          region: { ...box, y1: box.y0 + box.h * 0.34 },
        });
        P.marks('scallop', {
          color: SYSTEMS_PALETTE.walnutDark, alpha: 0.34, size: 0.08,
          region: { ...box, y0: box.y0 + box.h * 0.34 },
        });
        P.layer((gg) => gg.fillRect(box.x0, box.y0 + box.h * 0.33, box.w, box.h * 0.05),
          SYSTEMS_PALETTE.copperOxidized, { lip: 0.65 });
        const cx = (box.x0 + box.x1) * 0.5;
        paintLitWindows(P, [[cx, box.y0 + box.h * 0.62, box.w * 0.24, box.h * 0.16]]);
        P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 8 });
      },
      roof: (P) => {
        P.gradient(SYSTEMS_PALETTE.copperLight, SYSTEMS_PALETTE.copperDark, 0.45);
        P.felt(0.90);
        P.marks('scallop', { color: SYSTEMS_PALETTE.ink, alpha: 0.42, size: 0.08 });
        P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 8 });
      },
    },
  });
  g.add(millTower);

  // Rotating windmill sails mounted proud on front cap, safely clearing ground & drainage chute
  const hubY = h + roofH * 0.38;
  const sailLen = Math.min(3.9, hubY * 0.68);
  const sailsPivot = new THREE.Group();
  sailsPivot.position.set(0, hubY, r + 0.42);
  g.add(sailsPivot);

  const sailSpec = drawnPiece((gg, ink) => {
    const half = sailLen;
    gg.fillStyle = ink(SYSTEMS_PALETTE.walnut);
    D.rect(gg, -0.09, 0.08, 0.18, half * 2, 0.03);
    gg.fillStyle = ink(SYSTEMS_PALETTE.cream);
    D.rect(gg, 0.05, half + 0.35, 0.68, half - 0.48, 0.05);
    D.rect(gg, -0.73, 0.25, 0.68, half - 0.48, 0.05);
    gg.fillStyle = ink(SYSTEMS_PALETTE.vermilion);
    D.rect(gg, 0.05, half * 2 - 0.45, 0.68, 0.32, 0.04);
    D.rect(gg, -0.73, 0.25, 0.68, 0.32, 0.04);
    gg.fillStyle = ink(SYSTEMS_PALETTE.walnutDark, 'print');
    for (let k = 0; k < 5; k++) {
      const yTop = half + 0.48 + k * ((half - 0.72) / 4);
      const yBot = 0.40 + k * ((half - 0.72) / 4);
      D.rect(gg, 0.08, yTop, 0.62, 0.04);
      D.rect(gg, -0.70, yBot, 0.62, 0.04);
    }
  }, { w: 1.85, h: sailLen * 2 + 0.35, res: 48, name: 'polder-sail' });

  const sailA = makeCard(sailSpec[0], {
    ...base, thickness: 0.06, edgeWidth: 0.045, seed: seed + 11, back: 'mirror', folds: [], paint: sailSpec[1],
  });
  sailA.position.set(0, -(sailLen + 0.12), 0);

  const sailBWrap = new THREE.Group();
  sailBWrap.rotation.z = Math.PI / 2;
  const sailB = makeCard(sailSpec[0], {
    ...base, thickness: 0.06, edgeWidth: 0.045, seed: seed + 12, back: 'mirror', folds: [], paint: sailSpec[1],
  });
  sailB.position.set(0, -(sailLen + 0.12), 0.11);
  sailBWrap.add(sailB);

  const noseCap = makeCard(shape.ngon(8, 0.28), {
    ...base, thickness: 0.06, edgeWidth: 0.04, seed: seed + 13, back: 'mirror', folds: [],
    paint: (P) => { P.fill(SYSTEMS_PALETTE.brass); P.felt(0.7); },
  });
  noseCap.position.set(0, 0, 0.22);
  sailsPivot.add(sailA, sailBWrap, noseCap);

  // Sloped drainage scoop chute & water channel beside tower base (+x side)
  const chuteX = r + 0.65;
  const chuteGroup = new THREE.Group();
  chuteGroup.position.set(chuteX, 0, -0.15);
  g.add(chuteGroup);

  const chuteSideSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.walnutDark);
    D.rect(gg, -1.25, 0, 0.28, 0.56, 0.04);
    D.rect(gg, 0.85, 0, 0.28, 1.32, 0.04);
    gg.fillStyle = ink(SYSTEMS_PALETTE.walnut);
    D.poly(gg, [[-1.45, 0.22], [1.25, 1.15], [1.25, 1.65], [-1.45, 0.68]]);
    gg.fillStyle = ink(SYSTEMS_PALETTE.copperOxidized, 'print');
    D.poly(gg, [[-1.35, 0.34], [1.18, 1.25], [1.18, 1.48], [-1.35, 0.54]]);
  }, { w: 3.1, h: 1.9, res: 48, name: 'polder-chute' });

  for (const sx of [-0.34, 0.34]) {
    const wall = makeCard(chuteSideSpec[0], {
      ...base, seed: seed + (sx > 0 ? 21 : 22), back: 'mirror', folds: ['bottom'], paint: chuteSideSpec[1],
    });
    wall.position.set(sx, 0, 0);
    wall.rotation.y = Math.PI / 2;
    chuteGroup.add(wall);
  }

  const chuteWater = makeCard(rectCentered(0.42, 2.55), {
    ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 24, back: 'mirror', folds: [],
    paint: paintCanalWater({ deep: false }),
  });
  chuteWater.rotation.x = -Math.PI / 2 + 0.34;
  chuteWater.position.set(0, 0.96, 0.08);
  chuteGroup.add(chuteWater);

  // Rear tail-winding timber frame (-z) as explicit clean polygon (zero degenerate normals)
  const tailPts = [
    [-0.22, 0], [0.22, 0], [0.22, 0.34],
    [1.16, h * 0.70], [0.94, h * 0.73], [-0.14, 0.38], [-0.22, 0.34],
  ];
  const tailCard = makeCard(tailPts, {
    ...base, seed: seed + 30, back: 'mirror', folds: ['bottom'],
    paint: paintTimberPlanks(SYSTEMS_PALETTE.walnutDark, 3, true),
  });
  tailCard.position.set(0, 0, -r - 0.38);
  tailCard.rotation.y = Math.PI / 2;
  g.add(tailCard);

  g.userData.sailsPivot = sailsPivot;
  g.userData.follow = (p) => millTower.userData.follow(p);
  return g;
}

// ===============================================================================================================
// 5. BRIDGE CROSSING ('bascule' double-leaf drawbridge & 'truss' vertical-lift Pratt truss)
// ===============================================================================================================

/**
 * Civic/hydraulic bridge crossing spanning along local X (`-span/2 .. +span/2`, width `w` along Z).
 * Supports `mode: 'bascule'` (hinged twin bascule roadway leaves) or `mode: 'truss'` (vertical-lift
 * riveted steel truss with cut-out truss holes), animated smoothly via `userData.setLift(0..1)`.
 */
export function buildBridgeCrossing({ mode = 'bascule', span = 12.0, w = 3.4, paper, seed = 501, print = {} } = {}) {
  const g = new THREE.Group();
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE,
    pxPerUnit: print.pxPerUnit ?? 50, effects: print.effects ?? 1,
  };

  const paintAsphaltDeck = (P) => {
    const { box } = P;
    P.gradient(SYSTEMS_PALETTE.asphaltLight, SYSTEMS_PALETTE.asphaltDark, 0.45);
    P.felt(0.88);
    P.layer((gg) => {
      gg.fillRect(box.x0, box.y0 + box.h * 0.14, box.w, box.h * 0.72);
    }, SYSTEMS_PALETTE.asphalt, { lip: 0.4 });
    P.draw((gg) => {
      const cy = (box.y0 + box.y1) * 0.5;
      gg.fillStyle = SYSTEMS_PALETTE.cream;
      const n = Math.max(4, Math.round(box.w / 1.1));
      for (let i = 0; i < n; i++) {
        gg.fillRect(box.x0 + (i + 0.18) * (box.w / n), cy - 0.05, (box.w / n) * 0.54, 0.10);
      }
    });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.26, blurPx: 6 });
  };

  if (mode === 'truss') {
    const deckY = 1.45;
    const trussH = 2.35;
    const towerX = span * 0.47;
    const clearSpan = span * 0.84;

    for (const sx of [-1, 1]) {
      for (const sz of [-1, 1]) {
        const post = makeCard(shape.rect(0.75, deckY + trussH + 1.65), {
          ...base, seed: seed + (sx > 0 ? 1 : 2) + (sz > 0 ? 4 : 8), back: 'mirror', folds: ['bottom'],
          paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.limestone, brick: false, rivets: true }),
        });
        post.position.set(sx * towerX, 0, sz * (w * 0.5 + 0.18));
        g.add(post);
      }
      const crossPortal = makeCard(shape.rect(w + 0.12, 0.72), {
        ...base, seed: seed + 15 + (sx > 0 ? 1 : 2), back: 'mirror', folds: [],
        paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.copperOxidized, courses: false, rivets: true }),
      });
      crossPortal.position.set(sx * towerX, deckY + trussH + 0.95, 0);
      crossPortal.rotation.y = Math.PI / 2;
      g.add(crossPortal);
    }

    const liftPivot = new THREE.Group();
    g.add(liftPivot);

    const deck = makeCard(rectCentered(clearSpan, w - 0.22), {
      ...base, seed: seed + 20, back: 'mirror', folds: [], paint: paintAsphaltDeck,
    });
    deck.rotation.x = -Math.PI / 2;
    deck.position.set(0, deckY, 0);
    liftPivot.add(deck);

    const nBays = Math.max(4, Math.round(clearSpan / 1.9));
    const bayW = clearSpan / nBays;
    const trussHoles = [];
    for (let i = 0; i < nBays; i++) {
      const bx0 = -clearSpan * 0.5 + i * bayW + 0.24;
      const bx1 = -clearSpan * 0.5 + (i + 1) * bayW - 0.24;
      const midX = (bx0 + bx1) * 0.5;
      trussHoles.push([[bx0, 0.34], [bx1, 0.34], [midX, trussH - 0.34]]);
      if (i < nBays - 1) {
        const nx0 = midX + 0.22;
        const nx1 = midX + bayW - 0.22;
        const nMid = (nx0 + nx1) * 0.5;
        trussHoles.push([[nMid, 0.42], [nx1, trussH - 0.32], [nx0, trussH - 0.32]]);
      }
    }

    const paintTruss = (P) => {
      P.gradient(SYSTEMS_PALETTE.slateLight, SYSTEMS_PALETTE.slateDark, 0.45);
      P.felt(0.88);
      P.layer((gg) => {
        gg.fillRect(P.box.x0, P.box.y0, P.box.w, 0.26);
        gg.fillRect(P.box.x0, P.box.y1 - 0.26, P.box.w, 0.26);
      }, SYSTEMS_PALETTE.copperOxidized, { lip: 0.7 });
      P.marks('rivet', { color: SYSTEMS_PALETTE.brassLight, alpha: 0.75, size: 0.04 });
      P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 6 });
    };

    for (const sz of [-1, 1]) {
      const trussCard = makeCard(shape.rect(clearSpan, trussH), {
        ...base, seed: seed + 25 + (sz > 0 ? 1 : 2), back: 'mirror', folds: [], holes: trussHoles,
        paint: paintTruss,
      });
      trussCard.position.set(0, deckY + 0.08, sz * (w * 0.5 + 0.04));
      liftPivot.add(trussCard);
    }

    for (let i = 1; i < nBays; i++) {
      const bx = -clearSpan * 0.5 + i * bayW;
      const brace = makeCard(shape.rect(w - 0.22, 0.26), {
        ...base, seed: seed + 30 + i, back: 'mirror', folds: [],
        paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.slate, courses: false, rivets: true }),
      });
      brace.position.set(bx, deckY + trussH - 0.28, 0);
      brace.rotation.y = Math.PI / 2;
      liftPivot.add(brace);
    }

    g.userData.setLift = (u) => {
      const k = Math.max(0, Math.min(1, u));
      liftPivot.position.y = k * 2.15;
    };
    g.userData.setLift(0);
    g.userData.follow = () => {};
    return g;
  }

  // 'bascule' mode: two masonry operator piers & twin hinged lifting roadway leaves
  const deckY = 1.65;
  const pierX = span * 0.44;
  const leafHingeX = span * 0.35;
  const leafLen = leafHingeX - 0.12;

  for (const sx of [-1, 1]) {
    const isLeft = sx < 0;
    const pierH = isLeft ? 4.35 : 3.25;
    for (const sz of [-1, 1]) {
      const pierWall = makeCard(shape.rect(1.35, pierH), {
        ...base, seed: seed + (isLeft ? 1 : 3) + (sz > 0 ? 10 : 20), back: 'mirror', folds: ['bottom'],
        paint: (P) => {
          paintMasonryWall({ baseCol: SYSTEMS_PALETTE.terracotta, brick: true, copingCol: SYSTEMS_PALETTE.cream })(P);
          if (isLeft) {
            paintLitWindows(P, [[0, pierH * 0.72, 0.54, 0.58]]);
          }
        },
      });
      pierWall.position.set(sx * pierX, 0, sz * (w * 0.5 + 0.22));
      g.add(pierWall);
    }

    // Pier abutment support face strictly beneath approach deck (y = 0 .. deckY - 0.12)
    const abutment = makeCard(shape.rect(w + 0.14, deckY - 0.14), {
      ...base, seed: seed + 35 + (isLeft ? 1 : 2), back: 'mirror', folds: ['bottom'],
      paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.limestoneDark, brick: false }),
    });
    abutment.position.set(sx * (span * 0.44), 0, 0);
    abutment.rotation.y = Math.PI / 2;
    g.add(abutment);

    // Centered approach apron deck outside hinge
    const approach = makeCard(rectCentered(span * 0.15, w - 0.18), {
      ...base, seed: seed + 40 + (isLeft ? 1 : 2), back: 'mirror', folds: [], paint: paintAsphaltDeck,
    });
    approach.rotation.x = -Math.PI / 2;
    approach.position.set(sx * (span * 0.445), deckY, 0);
    g.add(approach);

    if (isLeft) {
      const cap = makeCard([[-0.85, 0], [0.85, 0], [0, 0.95]], {
        ...base, seed: seed + 45, back: 'mirror', folds: ['bottom'],
        paint: (P) => {
          P.gradient(SYSTEMS_PALETTE.copperLight, SYSTEMS_PALETTE.copperDark, 0.4);
          P.felt(0.85);
          P.draw((gg) => {
            gg.fillStyle = SYSTEMS_PALETTE.vermilion;
            D.ell(gg, 0, 0.62, 0.16, 0.16);
          });
          P.glow((gc) => { gc.beginPath(); gc.arc(0, 0.62, 0.14, 0, Math.PI * 2); gc.fill(); });
        },
      });
      cap.position.set(sx * pierX, pierH + 0.10, w * 0.5 + 0.22);
      g.add(cap);
    }
  }

  const makeBasculeLeaf = (side) => {
    const pivot = new THREE.Group();
    pivot.position.set(side * leafHingeX, deckY, 0);
    g.add(pivot);

    const deckPts = rectCentered(leafLen, w - 0.22).map(([x, y]) => [x - side * leafLen * 0.5, y]);
    const deck = makeCard(deckPts, {
      ...base, seed: seed + (side < 0 ? 50 : 51), back: 'mirror', folds: [], paint: paintAsphaltDeck,
    });
    deck.rotation.x = -Math.PI / 2;
    pivot.add(deck);

    // Riveted bascule side parapet girders cleanly outside deck edge in Z & clear of piers
    const girderPts = [
      [0, 0], [leafLen, 0], [leafLen, 0.72], [leafLen * 0.28, 0.92], [0, 1.25],
    ].map(([x, y]) => [-side * x, y]);
    const orderedGirder = side > 0 ? girderPts : girderPts.slice().reverse();
    for (const sz of [-1, 1]) {
      const girder = makeCard(orderedGirder, {
        ...base, seed: seed + (side < 0 ? 55 : 58) + (sz > 0 ? 1 : 2), back: 'mirror', folds: [],
        paint: (P) => {
          P.gradient(SYSTEMS_PALETTE.slateLight, SYSTEMS_PALETTE.slateDark, 0.45);
          P.felt(0.88);
          P.marks('rivet', { color: SYSTEMS_PALETTE.brassLight, alpha: 0.7, size: 0.05 });
          P.layer((gg) => gg.fillRect(P.box.x0, P.box.y1 - 0.14, P.box.w, 0.14),
            SYSTEMS_PALETTE.copperOxidized, { lip: 0.7 });
        },
      });
      girder.position.set(0, 0.04, sz * (w * 0.5 + 0.04));
      pivot.add(girder);
    }
    return pivot;
  };

  const leftLeaf = makeBasculeLeaf(-1);
  const rightLeaf = makeBasculeLeaf(1);

  g.userData.setLift = (u) => {
    const k = Math.max(0, Math.min(1, u));
    leftLeaf.rotation.z = k * 1.02;
    rightLeaf.rotation.z = -k * 1.02;
  };
  g.userData.setLift(0.28);
  g.userData.follow = () => {};
  return g;
}

// ===============================================================================================================
// 6. URBAN BLOCK ('rowhouse' | 'station' | 'warehouse')
// ===============================================================================================================

/**
 * Reusable urban systems architectural block (`style: 'rowhouse' | 'station' | 'warehouse'`) with
 * layered masonry, lit window matrices (`P.glow`), architectural canopies, and zero cardClips.
 */
export function buildUrbanBlock({ style = 'rowhouse', w = 4.8, d = 3.8, wallH = 4.2, roofH = 1.8, paper, seed = 601, print = {} } = {}) {
  const g = new THREE.Group();
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE,
    pxPerUnit: print.pxPerUnit ?? 52, effects: print.effects ?? 1,
  };

  if (style === 'station') {
    const mainHall = paperBoxHouse({
      w, d, wallH, roofH, overhang: 0.26, paper, seed, print,
      paints: {
        front: (P) => {
          const { box } = P;
          paintMasonryWall({
            baseCol: SYSTEMS_PALETTE.cream, brick: false,
            copingCol: SYSTEMS_PALETTE.brass, plinthCol: SYSTEMS_PALETTE.slateDark,
          })(P);
          const cx = (box.x0 + box.x1) * 0.5;
          paintLitWindows(P, [
            [cx, box.y0 + box.h * 0.48, box.w * 0.28, box.h * 0.42],
            [box.x0 + box.w * 0.18, box.y0 + box.h * 0.52, box.w * 0.14, box.h * 0.32],
            [box.x1 - box.w * 0.18, box.y0 + box.h * 0.52, box.w * 0.14, box.h * 0.32],
          ], SYSTEMS_PALETTE.copperDark);
        },
        gable: (P) => {
          paintMasonryWall({ baseCol: SYSTEMS_PALETTE.limestone })(P);
          paintLitWindows(P, [[(P.box.x0 + P.box.x1) * 0.5, P.box.y0 + P.box.h * 0.52, P.box.w * 0.22, P.box.h * 0.24]]);
        },
        roof: (P) => {
          P.gradient(SYSTEMS_PALETTE.copperLight, SYSTEMS_PALETTE.copperDark, 0.45);
          P.felt(0.90);
          P.marks('panel', { color: SYSTEMS_PALETTE.ink, alpha: 0.38, size: 0.12 });
          P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 8 });
        },
      },
    });
    g.add(mainHall);

    // Station clock plaque mounted cleanly proud of front wall
    const clock = makeCard(shape.ngon(12, 0.54), {
      ...base, seed: seed + 11, back: 'mirror', folds: [],
      paint: (P) => {
        P.fill(SYSTEMS_PALETTE.brass);
        P.felt(0.8);
        P.draw((gg) => {
          gg.fillStyle = SYSTEMS_PALETTE.stock;
          gg.beginPath(); gg.arc(0, 0, 0.38, 0, Math.PI * 2); gg.fill();
          gg.strokeStyle = SYSTEMS_PALETTE.ink; gg.lineWidth = 0.06;
          gg.beginPath(); gg.moveTo(0, 0); gg.lineTo(0, 0.26); gg.moveTo(0, 0); gg.lineTo(0.20, -0.08); gg.stroke();
        });
        P.glow((gc) => { gc.beginPath(); gc.arc(0, 0, 0.36, 0, Math.PI * 2); gc.fill(); });
      },
    });
    clock.position.set(0, wallH * 0.84, 0.16);
    g.add(clock);

    // Open-column passenger canopy projecting cleanly in front (zero clips)
    const canopyD = 1.15;
    const canopyH = wallH * 0.46;
    const colFacePts = [
      [-w * 0.46, 0], [-w * 0.34, 0], [-w * 0.34, canopyH * 0.72],
      [-w * 0.08, canopyH * 0.72], [-w * 0.08, 0], [w * 0.08, 0],
      [w * 0.08, canopyH * 0.72], [w * 0.34, canopyH * 0.72], [w * 0.34, 0],
      [w * 0.46, 0], [w * 0.46, canopyH], [-w * 0.46, canopyH],
    ];
    const canopyFace = makeCard(colFacePts, {
      ...base, seed: seed + 15, back: 'mirror', folds: ['bottom'],
      paint: (P) => {
        P.fill(SYSTEMS_PALETTE.copperDark); P.felt(0.85);
        P.layer((gg) => gg.fillRect(P.box.x0, P.box.y1 - 0.24, P.box.w, 0.24), SYSTEMS_PALETTE.brass, { lip: 0.7 });
      },
    });
    canopyFace.position.set(0, 0, canopyD + 0.24);
    g.add(canopyFace);

    const canopyRoof = makeCard(rectCentered(w * 0.92, canopyD), {
      ...base, seed: seed + 16, back: 'mirror', folds: [],
      paint: (P) => {
        P.gradient(SYSTEMS_PALETTE.copperLight, SYSTEMS_PALETTE.copperDark, 0.4);
        P.felt(0.85);
        P.marks('stripe', { color: SYSTEMS_PALETTE.ink, alpha: 0.3, size: 0.10 });
      },
    });
    canopyRoof.rotation.x = -Math.PI / 2;
    canopyRoof.position.set(0, canopyH + 0.11, canopyD * 0.5 + 0.14);
    g.add(canopyRoof);

    g.userData.follow = (p) => mainHall.userData.follow(p);
    g.userData.follow(1);
    return g;
  }

  if (style === 'warehouse') {
    const wh = paperBoxHouse({
      w, d, wallH, roofH: roofH * 0.75, overhang: 0.20, paper, seed, print,
      paints: {
        front: (P) => {
          const { box } = P;
          paintMasonryWall({
            baseCol: SYSTEMS_PALETTE.terracotta, brick: true,
            copingCol: SYSTEMS_PALETTE.slate, plinthCol: SYSTEMS_PALETTE.asphaltDark,
          })(P);
          const cx = (box.x0 + box.x1) * 0.5;
          for (const dx of [cx - box.w * 0.22, cx + box.w * 0.22]) {
            P.layer((gg) => gg.fillRect(dx - box.w * 0.14, box.y0, box.w * 0.28, box.h * 0.42),
              SYSTEMS_PALETTE.walnutDark, { lip: 0.7 });
            P.draw((gg) => {
              gg.strokeStyle = SYSTEMS_PALETTE.brass;
              gg.lineWidth = 0.05;
              gg.strokeRect(dx - box.w * 0.12, box.y0 + 0.06, box.w * 0.24, box.h * 0.36);
            });
          }
          paintLitWindows(P, [
            [cx - box.w * 0.22, box.y0 + box.h * 0.62, box.w * 0.24, box.h * 0.20],
            [cx + box.w * 0.22, box.y0 + box.h * 0.62, box.w * 0.24, box.h * 0.20],
          ], SYSTEMS_PALETTE.ink);
        },
        gable: (P) => {
          paintMasonryWall({ baseCol: SYSTEMS_PALETTE.terracottaDark, brick: true })(P);
          paintLitWindows(P, [[(P.box.x0 + P.box.x1) * 0.5, P.box.y0 + P.box.h * 0.58, P.box.w * 0.26, P.box.h * 0.16]]);
        },
        roof: (P) => {
          P.gradient(SYSTEMS_PALETTE.asphaltLight, SYSTEMS_PALETTE.asphaltDark, 0.45);
          P.felt(0.90);
          P.marks('stripe', { color: SYSTEMS_PALETTE.ink, alpha: 0.35, size: 0.10 });
          P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 8 });
        },
      },
    });
    g.add(wh);

    const vent = makeCard(shape.rect(w * 0.66, roofH * 0.58), {
      ...base, seed: seed + 18, back: 'kraft', folds: ['bottom'],
      paint: (P) => {
        P.fill(SYSTEMS_PALETTE.slateDark); P.felt(0.85);
        paintLitWindows(P, [
          [-w * 0.18, P.box.y0 + P.box.h * 0.24, w * 0.20, P.box.h * 0.48],
          [w * 0.18, P.box.y0 + P.box.h * 0.24, w * 0.20, P.box.h * 0.48],
        ]);
      },
    });
    wh.userData.ridge.add(vent);
    g.userData.follow = (p) => wh.userData.follow(p);
    g.userData.follow(1);
    return g;
  }

  // Default: 'rowhouse' (canal-side stepped-gable brick townhouse)
  const house = paperBoxHouse({
    w, d, wallH, roofH, overhang: 0.20, paper, seed, print,
    paints: {
      front: (P) => {
        const { box } = P;
        paintMasonryWall({
          baseCol: SYSTEMS_PALETTE.terracotta, brick: true,
          copingCol: SYSTEMS_PALETTE.cream, plinthCol: SYSTEMS_PALETTE.slateDark,
        })(P);
        const winRects = [];
        for (const rowY of [0.36, 0.68]) {
          for (const colX of [-0.26, 0, 0.26]) {
            if (rowY < 0.5 && colX < -0.1) continue;
            winRects.push([box.x0 + box.w * (0.5 + colX), box.y0 + box.h * rowY, box.w * 0.16, box.h * 0.22]);
          }
        }
        paintLitWindows(P, winRects, SYSTEMS_PALETTE.cream);
        const dx = box.x0 + box.w * 0.24;
        P.layer((gg) => gg.fillRect(dx - box.w * 0.09, box.y0, box.w * 0.18, box.h * 0.34),
          SYSTEMS_PALETTE.copperOxidized, { lip: 0.75 });
      },
      gable: (P) => {
        paintMasonryWall({ baseCol: SYSTEMS_PALETTE.terracottaDark, brick: true })(P);
        paintLitWindows(P, [[(P.box.x0 + P.box.x1) * 0.5, P.box.y0 + P.box.h * 0.54, P.box.w * 0.18, P.box.h * 0.18]]);
      },
      roof: (P) => {
        P.gradient(SYSTEMS_PALETTE.slateLight, SYSTEMS_PALETTE.slateDark, 0.45);
        P.felt(0.90);
        scallopTiles(P, P.box, { color: SYSTEMS_PALETTE.slate, rows: 5 });
        P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 8 });
      },
    },
  });
  g.add(house);

  // Stepped gable crest (non-collinear step ratios so ExtrudeGeometry never emits zero-area triangles)
  const stepPts = [
    [-w * 0.48, 0], [w * 0.48, 0], [w * 0.48, 0.40],
    [w * 0.33, 0.40], [w * 0.33, 0.86], [w * 0.14, 0.86], [w * 0.14, 1.32],
    [-w * 0.14, 1.32], [-w * 0.14, 0.86], [-w * 0.33, 0.86], [-w * 0.33, 0.40], [-w * 0.48, 0.40],
  ];
  const steppedCrown = makeCard(stepPts, {
    ...base, seed: seed + 29, back: 'mirror', folds: ['bottom'],
    paint: (P) => {
      paintMasonryWall({ baseCol: SYSTEMS_PALETTE.terracotta, brick: true, copingCol: SYSTEMS_PALETTE.cream })(P);
      P.layer((gg) => gg.fillRect(-0.18, 0.25, 0.36, 0.65), SYSTEMS_PALETTE.cream, { lip: 0.7 });
      P.draw((gg) => {
        gg.fillStyle = SYSTEMS_PALETTE.brass;
        D.ell(gg, 0, 1.08, 0.16, 0.16);
      });
    },
  });
  steppedCrown.position.set(0, wallH + 0.08, 0.16);
  g.add(steppedCrown);

  g.userData.follow = (p) => house.userData.follow(p);
  g.userData.follow(1);
  return g;
}

// ===============================================================================================================
// 7. GANTRY CRANE (port/rail container gantry, trolleyPivot & hoist telescoping cables + container)
// ===============================================================================================================

/**
 * Industrial intermodal port/rail gantry crane with open-arch A-frame legs, overhanging bridge girders,
 * sliding overhead trolley (`setTrolley(0..1)`), telescoping hoist cables, and suspended shipping container
 * (`setHoist(0..1)`). Zero cardClips across the full trolley/hoist envelope.
 */
export function buildGantryCrane({ span = 8.4, h = 6.8, d = 3.4, paper, seed = 701, print = {} } = {}) {
  const g = new THREE.Group();
  const base = {
    paper, thickness: STRUCT_T, edgeWidth: STRUCT_EDGE,
    pxPerUnit: print.pxPerUnit ?? 48, effects: print.effects ?? 1,
  };

  const legSpanZ = d * 0.76;
  const legHalfZ = legSpanZ * 0.5;
  // Clean explicit A-frame polygon + pierced truss holes (zero collinear/zero-area triangles)
  const legPts = [
    [-legHalfZ - 0.16, 0],
    [legHalfZ + 0.16, 0],
    [legHalfZ + 0.16, 0.42],
    [0.78, h - 0.84],
    [0.72, h],
    [-0.72, h],
    [-0.78, h - 0.84],
    [-legHalfZ - 0.16, 0.42],
  ];
  const legHoles = [
    [
      [-legHalfZ + 0.36, 0.36],
      [legHalfZ - 0.36, 0.36],
      [legHalfZ * 0.46, h * 0.43],
      [-legHalfZ * 0.46, h * 0.43],
    ],
    [
      [-legHalfZ * 0.38, h * 0.54],
      [legHalfZ * 0.38, h * 0.54],
      [0.28, h - 0.96],
      [-0.28, h - 0.96],
    ],
  ];
  const paintGantryLeg = (P) => {
    const { box } = P;
    P.gradient(SYSTEMS_PALETTE.vermilion, SYSTEMS_PALETTE.vermilionDark, 0.45);
    P.felt(0.88);
    P.layer((gg) => {
      gg.fillRect(box.x0, box.y0, box.w, 0.42);
      gg.fillRect(box.x0, h * 0.43, box.w, h * 0.11);
      gg.fillRect(box.x0, h - 0.84, box.w, 0.84);
    }, SYSTEMS_PALETTE.slateDark, { lip: 0.7 });
    P.marks('rivet', { color: SYSTEMS_PALETTE.brassLight, alpha: 0.75, size: 0.045 });
    P.draw((gg) => {
      gg.fillStyle = SYSTEMS_PALETTE.brass;
      gg.fillRect(-legHalfZ - 0.10, 0.14, 0.38, 0.12);
      gg.fillRect(legHalfZ - 0.28, 0.14, 0.38, 0.12);
    });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 6 });
  };

  for (const sx of [-1, 1]) {
    const leg = makeCard(legPts, {
      ...base, seed: seed + (sx > 0 ? 1 : 2), back: 'mirror', folds: ['bottom'],
      holes: legHoles, paint: paintGantryLeg,
    });
    leg.position.set(sx * (span * 0.5), 0, 0);
    leg.rotation.y = Math.PI / 2;
    g.add(leg);

    // Front-facing side leg pier brace strictly clear outside leg plane in X so leg never reads thin head-on
    const footBrace = makeCard(shape.rect(0.42, h * 0.88), {
      ...base, seed: seed + 5 + (sx > 0 ? 1 : 2), back: 'mirror', folds: ['bottom'],
      paint: paintMasonryWall({ baseCol: SYSTEMS_PALETTE.vermilionDark, courses: false, rivets: true }),
    });
    footBrace.position.set(sx * (span * 0.5 + 0.30), 0, legHalfZ);
    g.add(footBrace);
  }

  const girderLen = span * 1.24;
  const girderH = 0.88;
  const girderZ = legHalfZ + 0.32;
  const paintGirder = (P) => {
    const { box } = P;
    P.gradient(SYSTEMS_PALETTE.vermilion, SYSTEMS_PALETTE.vermilionDark, 0.45);
    P.felt(0.88);
    P.marks('rivet', { color: SYSTEMS_PALETTE.brassLight, alpha: 0.72, size: 0.07 });
    P.layer((gg) => gg.fillRect(box.x0, box.y0, box.w, box.h * 0.22),
      SYSTEMS_PALETTE.ink, { lip: 0.6 });
    P.draw((gg) => {
      gg.fillStyle = SYSTEMS_PALETTE.brass;
      const n = 10;
      for (let i = 0; i < n; i += 2) {
        gg.fillRect(box.x0 + (i / n) * box.w, box.y0 + box.h * 0.04, (box.w / n) * 0.65, box.h * 0.14);
      }
    });
    P.innerShade(SYSTEMS_PALETTE.ink, { alpha: 0.28, blurPx: 6 });
  };

  for (const sz of [-1, 1]) {
    const girder = makeCard(shape.rect(girderLen, girderH), {
      ...base, seed: seed + 10 + (sz > 0 ? 1 : 2), back: 'mirror', folds: [], paint: paintGirder,
    });
    girder.position.set(0, h - girderH * 0.92, sz * girderZ);
    g.add(girder);
  }

  const containerW = 2.35;
  const containerH = 1.15;
  const trolleyMinX = -(span * 0.5 - containerW * 0.5 - 0.35);
  const trolleyMaxX = span * 0.5 - containerW * 0.5 - 0.35;

  const trolleyPivot = new THREE.Group();
  trolleyPivot.position.set(0, h - 0.06, 0);
  g.add(trolleyPivot);

  const cabSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.brass);
    D.rect(gg, -0.78, 0, 1.56, 0.78, 0.10);
    gg.fillStyle = ink(SYSTEMS_PALETTE.slateDark);
    D.rect(gg, -0.52, 0.14, 0.64, 0.44, 0.06);
    gg.fillStyle = ink(SYSTEMS_PALETTE.glowAmber, 'print');
    D.rect(gg, -0.44, 0.20, 0.48, 0.32, 0.04);
  }, { w: 1.85, h: 1.05, res: 50, name: 'gantry-cab' });

  const cabCard = makeCard(cabSpec[0], {
    ...base, seed: seed + 20, back: 'mirror', folds: [],
    paint: (P) => {
      cabSpec[1](P);
      P.glow((gc) => gc.fillRect(-0.44, 0.20, 0.48, 0.32));
    },
  });
  cabCard.position.set(0, 0.02, 0);
  trolleyPivot.add(cabCard);

  const upperCableLen = h * 0.36;
  const upperCableSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.ink);
    D.rect(gg, -0.68, upperCableLen - 0.22, 1.36, 0.22, 0.04);
    D.rect(gg, -0.58, 0, 0.14, upperCableLen, 0.03);
    D.rect(gg, 0.44, 0, 0.14, upperCableLen, 0.03);
  }, { w: 1.75, h: upperCableLen + 0.15, res: 50, name: 'gantry-cables-up' });
  const upperCable = makeCard(upperCableSpec[0], {
    ...base, thickness: 0.05, edgeWidth: 0.04, seed: seed + 22, back: 'mirror', folds: [], paint: upperCableSpec[1],
  });
  upperCable.position.set(0, -upperCableLen - 0.04, 0);
  trolleyPivot.add(upperCable);

  const hoistGroup = new THREE.Group();
  trolleyPivot.add(hoistGroup);

  const lowerCableLen = h * 0.36;
  const lowerCableSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.slateDark);
    D.rect(gg, -0.58, containerH + 0.08, 0.14, lowerCableLen, 0.03);
    D.rect(gg, 0.44, containerH + 0.08, 0.14, lowerCableLen, 0.03);
    gg.fillStyle = ink(SYSTEMS_PALETTE.brass);
    D.rect(gg, -containerW * 0.48, containerH, containerW * 0.96, 0.22, 0.04);
    gg.fillStyle = ink(SYSTEMS_PALETTE.copperOxidized);
    D.rect(gg, -containerW * 0.5, 0, containerW, containerH + 0.04, 0.06);
    gg.fillStyle = ink(SYSTEMS_PALETTE.copperDark, 'print');
    for (let i = -4; i <= 4; i++) {
      D.rect(gg, i * 0.22 - 0.03, 0.12, 0.06, containerH - 0.22);
    }
    gg.fillStyle = ink(SYSTEMS_PALETTE.cream, 'print');
    D.rect(gg, -containerW * 0.42, containerH * 0.62, containerW * 0.45, 0.16);
  }, { w: containerW + 0.35, h: containerH + lowerCableLen + 0.25, res: 52, name: 'gantry-container' });

  const containerCard = makeCard(lowerCableSpec[0], {
    ...base, thickness: 0.06, edgeWidth: 0.045, seed: seed + 25, back: 'mirror', folds: [], paint: lowerCableSpec[1],
  });
  containerCard.position.set(0, 0, 0.11);
  hoistGroup.add(containerCard);

  const hoistLowY = -(h - 0.65);
  const hoistHighY = -(containerH + 1.35);

  g.userData.setTrolley = (u) => {
    const k = Math.max(0, Math.min(1, u));
    trolleyPivot.position.x = trolleyMinX + (trolleyMaxX - trolleyMinX) * k;
  };
  g.userData.setHoist = (u) => {
    const k = Math.max(0, Math.min(1, u));
    hoistGroup.position.y = hoistLowY + (hoistHighY - hoistLowY) * k;
  };
  g.userData.setTrolley(0.45);
  g.userData.setHoist(0.55);
  g.userData.follow = () => {};
  return g;
}

// ===============================================================================================================
// 8. MINI VEHICLES 3D ('barge' | 'tram' | 'cargo_truck') — ZERO cardClips
// ===============================================================================================================

function addActorCard(parent, piece, paper, seed, { x = 0, y = 0, z = 0, ry = 0, rx = 0, back = 'mirror', name = '', cut = null } = {}) {
  const m = makeCard(piece[0], {
    paint: piece[1], paper, thickness: ACTOR_T, edgeWidth: ACTOR_EDGE, pxPerUnit: 56, seed, back, folds: [], geomPts: cut,
  });
  m.position.set(x, y, z);
  m.rotation.y = ry;
  m.rotation.x = rx;
  m.name = name;
  parent.add(m);
  return m;
}

/**
 * Reusable 3D multi-card miniature transport vehicle (`kind: 'barge' | 'tram' | 'cargo_truck'`),
 * facing +Z with `thickness: 0.05` and strictly non-intersecting centered layers (`cardClips === 0`).
 */
export function buildMiniVehicle3D(paper, { kind = 'barge', col, scale = 1.0, seed = 801 } = {}) {
  const g = new THREE.Group();

  if (kind === 'tram') {
    const bodyCol = col || SYSTEMS_PALETTE.vermilion;
    const flankSpec = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(SYSTEMS_PALETTE.ink);
      D.ell(gg, -0.76, 0.14, 0.14, 0.14);
      D.ell(gg, -0.44, 0.14, 0.14, 0.14);
      D.ell(gg, 0.44, 0.14, 0.14, 0.14);
      D.ell(gg, 0.76, 0.14, 0.14, 0.14);
      gg.fillStyle = ink(bodyCol);
      D.rect(gg, -1.24, 0.18, 2.48, 0.46, 0.06);
      gg.fillStyle = ink(SYSTEMS_PALETTE.cream);
      D.rect(gg, -1.20, 0.62, 2.40, 0.46, 0.06);
      gg.fillStyle = ink(SYSTEMS_PALETTE.brass, 'print');
      D.rect(gg, -1.22, 0.56, 2.44, 0.07);
      gg.fillStyle = ink(SYSTEMS_PALETTE.glowAmber, 'print');
      for (const wx of [-0.90, -0.45, 0, 0.45, 0.90]) {
        D.rect(gg, wx - 0.16, 0.68, 0.32, 0.32, 0.04);
      }
    }, { w: 2.75, h: 1.25, res: 56, name: 'tram-flank' });

    const tramPaint = (P) => {
      flankSpec[1](P);
      P.glow((gc) => {
        for (const wx of [-0.90, -0.45, 0, 0.45, 0.90]) gc.fillRect(wx - 0.16, 0.68, 0.32, 0.32);
      });
    };

    for (const sx of [-0.46, 0.46]) {
      addActorCard(g, [flankSpec[0], tramPaint], paper, seed + (sx > 0 ? 1 : 2), {
        x: sx, y: 0, z: 0, ry: PROFILE, name: `tram flank ${sx > 0 ? 'R' : 'L'}`,
      });
    }

    const endSpec = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(bodyCol);
      D.rect(gg, -0.39, 0.18, 0.78, 0.46, 0.06);
      gg.fillStyle = ink(SYSTEMS_PALETTE.cream);
      D.rect(gg, -0.37, 0.62, 0.74, 0.46, 0.06);
      gg.fillStyle = ink(SYSTEMS_PALETTE.glowAmber, 'print');
      D.rect(gg, -0.25, 0.68, 0.50, 0.28, 0.04);
      D.ell(gg, 0, 0.36, 0.10, 0.10);
    }, { w: 1.0, h: 1.25, res: 56, name: 'tram-end' });

    const endPaint = (P) => {
      endSpec[1](P);
      P.glow((gc) => {
        gc.fillRect(-0.25, 0.68, 0.50, 0.28);
        gc.beginPath(); gc.arc(0, 0.36, 0.10, 0, Math.PI * 2); gc.fill();
      });
    };

    for (const sz of [-1.315, 1.315]) {
      addActorCard(g, [endSpec[0], endPaint], paper, seed + (sz > 0 ? 3 : 4), {
        x: 0, y: 0, z: sz, name: `tram end ${sz > 0 ? 'F' : 'B'}`,
      });
    }

    const roof = makeCard(rectCentered(0.76, 2.44), {
      paper, thickness: ACTOR_T, edgeWidth: ACTOR_EDGE, seed: seed + 5, back: 'mirror', folds: [],
      paint: (P) => { P.fill(SYSTEMS_PALETTE.slate); P.felt(0.85); },
    });
    roof.rotation.x = -Math.PI / 2;
    roof.position.set(0, 1.135, 0);
    roof.name = 'tram roof';
    g.add(roof);

    const pantoSpec = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(SYSTEMS_PALETTE.brass);
      D.rect(gg, -0.22, 0, 0.44, 0.08, 0.02);
      D.poly(gg, [[-0.14, 0.06], [-0.28, 0.22], [-0.04, 0.38], [0.04, 0.38], [0.28, 0.22], [0.14, 0.06]]);
      gg.fillStyle = ink(SYSTEMS_PALETTE.ink, 'print');
      D.rect(gg, -0.32, 0.34, 0.64, 0.05);
    }, { w: 0.85, h: 0.55, res: 56, name: 'tram-panto' });
    addActorCard(g, pantoSpec, paper, seed + 6, { x: 0, y: 1.21, z: 0, name: 'tram pantograph' });

    g.scale.setScalar(scale);
    return g;
  }

  if (kind === 'cargo_truck') {
    const cargoCol = col || SYSTEMS_PALETTE.copperOxidized;
    const flankSpec = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(SYSTEMS_PALETTE.ink);
      D.ell(gg, -0.68, 0.22, 0.22, 0.22);
      D.ell(gg, 0.68, 0.22, 0.22, 0.22);
      gg.fillStyle = ink(SYSTEMS_PALETTE.slateDark);
      D.rect(gg, -1.06, 0.22, 2.12, 0.18, 0.04);
      gg.fillStyle = ink(cargoCol);
      D.rect(gg, -1.08, 0.36, 1.42, 0.72, 0.06);
      gg.fillStyle = ink(SYSTEMS_PALETTE.cream);
      D.rect(gg, 0.36, 0.36, 0.72, 0.56, 0.08);
      gg.fillStyle = ink(SYSTEMS_PALETTE.brass, 'print');
      D.ell(gg, -0.68, 0.22, 0.09, 0.09);
      D.ell(gg, 0.68, 0.22, 0.09, 0.09);
      gg.fillStyle = ink(SYSTEMS_PALETTE.glowAmber, 'print');
      D.rect(gg, 0.52, 0.64, 0.42, 0.20, 0.04);
    }, { w: 2.45, h: 1.32, res: 56, name: 'truck-flank' });

    for (const sx of [-0.46, 0.46]) {
      addActorCard(g, flankSpec, paper, seed + (sx > 0 ? 1 : 2), {
        x: sx, y: 0, z: 0, ry: PROFILE, name: `truck flank ${sx > 0 ? 'R' : 'L'}`,
      });
    }

    const cabFrontSpec = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(SYSTEMS_PALETTE.slateDark);
      D.rect(gg, -0.38, 0.16, 0.76, 0.22, 0.04);
      gg.fillStyle = ink(SYSTEMS_PALETTE.cream);
      D.rect(gg, -0.36, 0.36, 0.72, 0.56, 0.08);
      gg.fillStyle = ink(SYSTEMS_PALETTE.blueprintBlue, 'print');
      D.rect(gg, -0.28, 0.62, 0.56, 0.22, 0.04);
      gg.fillStyle = ink(SYSTEMS_PALETTE.glowAmber, 'print');
      D.ell(gg, -0.24, 0.46, 0.07, 0.07);
      D.ell(gg, 0.24, 0.46, 0.07, 0.07);
    }, { w: 0.96, h: 1.15, res: 56, name: 'truck-cab' });
    const cabPaint = (P) => {
      cabFrontSpec[1](P);
      P.glow((gc) => {
        gc.beginPath(); gc.arc(-0.24, 0.46, 0.06, 0, Math.PI * 2); gc.fill();
        gc.beginPath(); gc.arc(0.24, 0.46, 0.06, 0, Math.PI * 2); gc.fill();
      });
    };
    addActorCard(g, [cabFrontSpec[0], cabPaint], paper, seed + 3, { x: 0, y: 0, z: 1.17, name: 'truck front' });

    const rearDoorSpec = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(cargoCol);
      D.rect(gg, -0.38, 0.28, 0.76, 0.78, 0.05);
      gg.fillStyle = ink(SYSTEMS_PALETTE.ink, 'print');
      D.rect(gg, -0.02, 0.32, 0.04, 0.70);
    }, { w: 0.96, h: 1.25, res: 56, name: 'truck-rear' });
    addActorCard(g, rearDoorSpec, paper, seed + 4, { x: 0, y: 0, z: -1.17, name: 'truck rear' });

    const cargoRoof = makeCard(rectCentered(0.74, 1.38), {
      paper, thickness: ACTOR_T, edgeWidth: ACTOR_EDGE, seed: seed + 5, back: 'mirror', folds: [],
      paint: (P) => { P.fill(shade(cargoCol, 0.10)); P.felt(0.85); P.marks('stripe', { color: SYSTEMS_PALETTE.ink, alpha: 0.25, size: 0.14 }); },
    });
    cargoRoof.rotation.x = -Math.PI / 2;
    cargoRoof.position.set(0, 1.145, -0.36);
    cargoRoof.name = 'truck cargo roof';
    g.add(cargoRoof);

    const cabRoof = makeCard(rectCentered(0.70, 0.66), {
      paper, thickness: ACTOR_T, edgeWidth: ACTOR_EDGE, seed: seed + 6, back: 'mirror', folds: [],
      paint: (P) => { P.fill(SYSTEMS_PALETTE.cream); P.felt(0.85); },
    });
    cabRoof.rotation.x = -Math.PI / 2;
    cabRoof.position.set(0, 0.985, 0.72);
    cabRoof.name = 'truck cab roof';
    g.add(cabRoof);

    g.scale.setScalar(scale);
    return g;
  }

  // Default: 'barge' (canal freight barge with full 3D cabin & cargo volumes)
  const hullCol = col || SYSTEMS_PALETTE.walnut;
  const hullFlankSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(hullCol);
    D.poly(gg, [[-1.34, 0.12], [-1.14, 0], [1.14, 0], [1.34, 0.18], [1.34, 0.56], [-1.34, 0.56]]);
    gg.fillStyle = ink(SYSTEMS_PALETTE.copperOxidized);
    D.rect(gg, -1.26, 0.44, 2.52, 0.12, 0.03);
    gg.fillStyle = ink(SYSTEMS_PALETTE.brass, 'print');
    D.rect(gg, -1.16, 0.26, 2.32, 0.05);
  }, { w: 2.95, h: 0.76, res: 54, name: 'barge-flank' });

  for (const sx of [-0.50, 0.50]) {
    addActorCard(g, hullFlankSpec, paper, seed + (sx > 0 ? 1 : 2), {
      x: sx, y: 0, z: 0, ry: PROFILE, name: `barge flank ${sx > 0 ? 'R' : 'L'}`,
    });
  }

  const endCardSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(hullCol);
    D.poly(gg, [[-0.40, 0], [0.40, 0], [0.42, 0.54], [-0.42, 0.54]]);
    gg.fillStyle = ink(SYSTEMS_PALETTE.vermilion);
    D.rect(gg, -0.34, 0.40, 0.68, 0.12, 0.02);
  }, { w: 1.05, h: 0.75, res: 54, name: 'barge-end' });

  for (const sz of [-1.425, 1.425]) {
    addActorCard(g, endCardSpec, paper, seed + (sz > 0 ? 3 : 4), {
      x: 0, y: 0, z: sz, name: `barge end ${sz > 0 ? 'F' : 'B'}`,
    });
  }

  const deckCard = makeCard(rectCentered(0.84, 2.60), {
    paper, thickness: ACTOR_T, edgeWidth: ACTOR_EDGE, seed: seed + 5, back: 'mirror', folds: [],
    paint: paintTimberPlanks(SYSTEMS_PALETTE.walnutDark, 6, true),
  });
  deckCard.rotation.x = -Math.PI / 2;
  deckCard.position.set(0, 0.44, 0);
  deckCard.name = 'barge deck';
  g.add(deckCard);

  // 3D Stern Wheelhouse Cabin (front/back + left/right sides + roof, zero clips)
  const cabinSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.cream);
    D.rect(gg, -0.34, 0, 0.68, 0.58, 0.06);
    gg.fillStyle = ink(SYSTEMS_PALETTE.copperDark);
    D.rect(gg, -0.38, 0.50, 0.76, 0.12, 0.04);
    gg.fillStyle = ink(SYSTEMS_PALETTE.glowAmber, 'print');
    D.rect(gg, -0.22, 0.24, 0.44, 0.20, 0.04);
  }, { w: 0.92, h: 0.82, res: 56, name: 'barge-cabin' });
  const cabinPaint = (P) => {
    cabinSpec[1](P);
    P.glow((gc) => gc.fillRect(-0.22, 0.24, 0.44, 0.20));
  };
  for (const cz of [-1.02, -0.54]) {
    addActorCard(g, [cabinSpec[0], cabinPaint], paper, seed + 6, { x: 0, y: 0.54, z: cz, name: 'barge cabin fb' });
  }
  const cabinSideSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.cream);
    D.rect(gg, -0.16, 0, 0.32, 0.58, 0.04);
    gg.fillStyle = ink(SYSTEMS_PALETTE.copperDark);
    D.rect(gg, -0.18, 0.50, 0.36, 0.12, 0.03);
    gg.fillStyle = ink(SYSTEMS_PALETTE.glowAmber, 'print');
    D.rect(gg, -0.10, 0.24, 0.20, 0.20, 0.03);
  }, { w: 0.50, h: 0.82, res: 56, name: 'barge-cabin-side' });
  const cabinSidePaint = (P) => {
    cabinSideSpec[1](P);
    P.glow((gc) => gc.fillRect(-0.10, 0.24, 0.20, 0.20));
  };
  for (const cx of [-0.36, 0.36]) {
    addActorCard(g, [cabinSideSpec[0], cabinSidePaint], paper, seed + 8, {
      x: cx, y: 0.54, z: -0.78, ry: PROFILE, name: 'barge cabin side',
    });
  }
  const cabinRoof = makeCard(rectCentered(0.64, 0.42), {
    paper, thickness: ACTOR_T, edgeWidth: ACTOR_EDGE, seed: seed + 9, back: 'mirror', folds: [],
    paint: (P) => { P.fill(SYSTEMS_PALETTE.copperDark); P.felt(0.85); },
  });
  cabinRoof.rotation.x = -Math.PI / 2;
  cabinRoof.position.set(0, 1.22, -0.78);
  cabinRoof.name = 'barge cabin roof';
  g.add(cabinRoof);

  // 3D Bow Cargo Crate (front/back + left/right sides + top lid, zero clips)
  const cargoSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.terracotta);
    D.rect(gg, -0.34, 0, 0.68, 0.48, 0.05);
    gg.fillStyle = ink(SYSTEMS_PALETTE.brass, 'print');
    D.rect(gg, -0.28, 0.20, 0.56, 0.08);
  }, { w: 0.92, h: 0.68, res: 56, name: 'barge-cargo' });
  for (const cz of [0.10, 0.66]) {
    addActorCard(g, cargoSpec, paper, seed + 7, { x: 0, y: 0.54, z: cz, name: 'barge cargo fb' });
  }
  const cargoSideSpec = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.terracottaDark);
    D.rect(gg, -0.20, 0, 0.40, 0.48, 0.04);
    gg.fillStyle = ink(SYSTEMS_PALETTE.brass, 'print');
    D.rect(gg, -0.16, 0.20, 0.32, 0.08);
  }, { w: 0.56, h: 0.68, res: 56, name: 'barge-cargo-side' });
  for (const cx of [-0.36, 0.36]) {
    addActorCard(g, cargoSideSpec, paper, seed + 10, {
      x: cx, y: 0.54, z: 0.38, ry: PROFILE, name: 'barge cargo side',
    });
  }
  const cargoLid = makeCard(rectCentered(0.64, 0.48), {
    paper, thickness: ACTOR_T, edgeWidth: ACTOR_EDGE, seed: seed + 11, back: 'mirror', folds: [],
    paint: (P) => { P.fill(SYSTEMS_PALETTE.terracottaLight); P.felt(0.85); },
  });
  cargoLid.rotation.x = -Math.PI / 2;
  cargoLid.position.set(0, 1.09, 0.38);
  cargoLid.name = 'barge cargo lid';
  g.add(cargoLid);

  g.scale.setScalar(scale);
  return g;
}

// ===============================================================================================================
// 9. FLOW ARROWS 3D (folded V-chevron arrows along spline with setFlow(t) & reveal(0..1))
// ===============================================================================================================

/**
 * 3D folded paper chevron arrows arranged along a curved or linear spline so systems visually
 * explain hydraulic/rail/logistic direction without HTML overlays. Supports `userData.reveal(0..1)`
 * (hinge-unfold along path) and `userData.setFlow(t)` (continuous traveling motion without pops/scales).
 */
export function buildFlowArrows3D({
  count = 6,
  spacing = 1.4,
  color = SYSTEMS_PALETTE.brass,
  paper,
  seed = 901,
  print = {},
  points = null,
} = {}) {
  const g = new THREE.Group();
  const safeCount = Math.max(1, count);
  const safeSpacing = Math.max(1.25, spacing);
  const totalLen = Math.max(safeCount * safeSpacing, 2.2);

  const ctrl = (points && points.length >= 2)
    ? points.map((p) => (p.length === 2 ? new THREE.Vector3(p[0], 0, p[1]) : new THREE.Vector3(p[0], p[1], p[2])))
    : Array.from({ length: 5 }, (_, i) => {
      const u = i / 4 - 0.5;
      return new THREE.Vector3(u * totalLen, 0, Math.sin(u * Math.PI * 2) * 0.85);
    });
  const curve = new THREE.CatmullRomCurve3(ctrl);

  const arrowPts = [[-0.14, 0], [0.14, 0], [0.05, 0.56], [-0.05, 0.56]];
  const paintArrowWing = (isLeft) => (P) => {
    const { box } = P;
    P.gradient(shade(color, isLeft ? 0.14 : -0.06), shade(color, isLeft ? -0.04 : -0.22), 0.45);
    P.felt(0.85);
    P.layer((gg) => {
      gg.fillRect(box.x0 + box.w * 0.16, box.y0 + box.h * 0.14, box.w * 0.68, box.h * 0.68);
    }, shade(color, 0.18), { lip: 0.7 });
    P.draw((gg) => {
      gg.fillStyle = SYSTEMS_PALETTE.ink;
      gg.fillRect(box.x0 + box.w * 0.25, box.y1 - box.h * 0.16, box.w * 0.50, box.h * 0.08);
    });
    P.glow((gc) => gc.fillRect(box.x0 + box.w * 0.20, box.y1 - box.h * 0.34, box.w * 0.60, box.h * 0.14));
  };

  const base = {
    paper, thickness: 0.055, edgeWidth: 0.045,
    pxPerUnit: print.pxPerUnit ?? 54, effects: print.effects ?? 1,
    back: 'mirror', folds: ['bottom'],
  };

  const arrows = [];
  for (let i = 0; i < safeCount; i++) {
    const holder = new THREE.Group();
    const hingePivot = new THREE.Group();
    holder.add(hingePivot);

    // Separate left/right wings cleanly across center (x = +-0.19) so cardClips === 0 at every angle
    const dartTilt = -Math.PI / 2 + 0.45;
    const leftWing = makeCard(arrowPts, { ...base, seed: seed + i * 2, paint: paintArrowWing(true) });
    leftWing.position.set(-0.19, 0, 0);
    leftWing.rotation.set(dartTilt, -0.32, 0.30, 'YXZ');

    const rightWing = makeCard(arrowPts, { ...base, seed: seed + i * 2 + 1, paint: paintArrowWing(false) });
    rightWing.position.set(0.19, 0, 0);
    rightWing.rotation.set(dartTilt, 0.32, -0.30, 'YXZ');

    hingePivot.add(leftWing, rightWing);
    g.add(holder);
    arrows.push({ holder, hingePivot, idx: i });
  }

  const posTmp = new THREE.Vector3();
  const tanTmp = new THREE.Vector3();
  const poseArrow = (item, uPath, foldOpen) => {
    const u = Math.max(0.001, Math.min(0.999, uPath));
    curve.getPointAt(u, posTmp);
    curve.getTangentAt(u, tanTmp);
    item.holder.position.copy(posTmp);
    item.holder.rotation.y = Math.atan2(tanTmp.x, tanTmp.z);
    item.hingePivot.rotation.x = (-Math.PI / 2 + 0.02) * (1 - foldOpen);
  };

  g.userData.reveal = (u) => {
    const k = Math.max(0, Math.min(1, u));
    for (let i = 0; i < arrows.length; i++) {
      const uPath = (i + 0.5) / arrows.length;
      const p = smooth01(i / arrows.length, (i + 0.85) / arrows.length, k);
      poseArrow(arrows[i], uPath, p);
    }
  };

  g.userData.setFlow = (t) => {
    const shift = ((t * 0.25) % 1 + 1) % 1;
    for (let i = 0; i < arrows.length; i++) {
      const uPath = ((i / arrows.length) + shift) % 1;
      const edgeFade = Math.min(smooth01(0, 0.12, uPath), 1 - smooth01(0.88, 1.0, uPath));
      poseArrow(arrows[i], uPath, edgeFade);
    }
  };

  g.userData.reveal(1);
  g.userData.follow = (p) => g.userData.reveal(p);
  return g;
}

// ===============================================================================================================
// 10. ENGINEER 3D (T-card miniature engineer character with stride & zero cardClips)
// ===============================================================================================================

/**
 * Miniature 3D T-card systems engineer character (`coat`, `hat: 'hard'|'cap'|'none'`,
 * `tool: 'blueprint'|'wrench'|'lever'`, `scale`, `seed`). Zero `cardClips` standing or mid-stride!
 * Implements `userData.stride(walked, gait)` for `harness.setHero()`.
 */
export function buildEngineer3D(paper, {
  coat = SYSTEMS_PALETTE.slate,
  hat = 'hard',
  tool = 'blueprint',
  scale = 1.0,
  seed = 1001,
} = {}) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);

  const GAP = 0.045;
  const SIDE = 0.032;
  const Z = { hat: 0.22, face: 0.11, torso: 0, legs: -0.24 };

  const addE = (parent, piece, s, { x = 0, y = 0, z = 0, ry = 0, back = 'mirror', name = '', cut = null } = {}) => {
    const m = makeCard(piece[0], {
      paint: piece[1], paper, thickness: ACTOR_T, edgeWidth: ACTOR_EDGE, pxPerUnit: 60, seed: s, back, folds: [], geomPts: cut,
    });
    m.position.set(x, y, z);
    m.rotation.y = ry;
    m.name = name;
    parent.add(m);
    return m;
  };
  const behindZ = (piece, zFront) => zFront - ACTOR_T * 0.5 - GAP - extOf(piece).x1;

  const torsoF = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(coat);
    D.rect(gg, -0.36, 0, 0.72, 1.22, 0.18);
    gg.fillStyle = ink(SYSTEMS_PALETTE.cream, 'print');
    D.poly(gg, [[-0.22, 1.22], [0.22, 1.22], [0.08, 1.02], [-0.08, 1.02]]);
    gg.fillStyle = ink(SYSTEMS_PALETTE.vermilion, 'print');
    D.rect(gg, -0.32, 0.62, 0.16, 0.52, 0.03);
    D.rect(gg, 0.16, 0.62, 0.16, 0.52, 0.03);
    gg.fillStyle = ink(SYSTEMS_PALETTE.walnutDark, 'print');
    D.rect(gg, -0.36, 0.38, 0.72, 0.09);
    gg.fillStyle = ink(SYSTEMS_PALETTE.brass, 'print');
    D.rect(gg, -0.06, 0.37, 0.12, 0.11, 0.02);
  }, { w: 0.90, h: 1.38, res: 60, name: 'eng-torso' });
  const tx = extOf(torsoF);
  const torsoY = 0.76;
  const torsoTop = torsoY + tx.y1;
  addE(body, torsoF, seed + 1, { y: torsoY, z: Z.torso, back: plainBack(shade(coat, -0.10)), name: 'eng torso' });

  const torsoS = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(coat, -0.08));
    D.rect(gg, -0.20, 0, 0.40, 1.18, 0.14);
    gg.fillStyle = ink(SYSTEMS_PALETTE.vermilion, 'print');
    D.rect(gg, -0.04, 0.52, 0.08, 0.56);
  }, { w: 0.60, h: 1.35, res: 60, name: 'eng-torso-side' });
  const tsZ = behindZ(torsoS, Z.torso);
  const tbZ = Z.torso - ACTOR_T * 0.5 - GAP - 0.30;
  addE(body, torsoS, seed + 2, {
    y: torsoY + 0.02, z: tsZ, ry: PROFILE, name: 'eng torso side',
    cut: bandCut(torsoS[0], tbZ - tsZ, 9, 0),
  });

  const legF = (i) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.ink);
    D.rect(gg, -0.09, 0.14, 0.18, 0.74, 0.05);
    gg.fillStyle = ink(SYSTEMS_PALETTE.walnutDark);
    D.rect(gg, -0.11, 0, 0.22, 0.17, 0.05);
  }, { w: 0.36, h: 1.0, res: 60, name: `eng-leg-${i}` });

  const legS = (i) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(SYSTEMS_PALETTE.ink, 0.08));
    D.rect(gg, -0.09, 0.14, 0.18, 0.74, 0.05);
    gg.fillStyle = ink(SYSTEMS_PALETTE.walnutDark);
    D.rect(gg, -0.09, 0, 0.25, 0.17, 0.05);
  }, { w: 0.44, h: 1.0, res: 60, name: `eng-leg-side-${i}` });

  const hipX = extOf(legF(0)).x1 + ACTOR_T * 0.5 + SIDE;
  const legs = [-hipX, hipX].map((x, i) => {
    const hip = new THREE.Group();
    hip.position.set(x, 0.88, Z.legs);
    body.add(hip);
    const s = legS(i);
    addE(hip, legF(i), seed + 10 + i, { y: -0.88, name: `eng leg ${i}` });
    addE(hip, s, seed + 20 + i, { y: -0.88, z: behindZ(s, 0), ry: PROFILE, name: `eng leg ${i} side` });
    return hip;
  });

  const face = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(SYSTEMS_PALETTE.skin);
    D.ell(gg, 0, 0.31, 0.31, 0.30);
    gg.fillStyle = ink(SYSTEMS_PALETTE.ink, 'print');
    D.ell(gg, -0.10, 0.32, 0.038, 0.048);
    D.ell(gg, 0.10, 0.32, 0.038, 0.048);
    D.rect(gg, -0.16, 0.40, 0.12, 0.025, 0.01);
    D.rect(gg, 0.04, 0.40, 0.12, 0.025, 0.01);
    D.rect(gg, -0.06, 0.16, 0.12, 0.03, 0.01);
  }, { w: 0.80, h: 0.76, res: 60, name: 'eng-face' });
  const headY = 1.90;
  addE(body, face, seed + 3, { y: headY, z: Z.face, back: plainBack(SYSTEMS_PALETTE.walnutDark), name: 'eng face' });

  const hatY = 2.44;
  const headSide = drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(SYSTEMS_PALETTE.skin, -0.05));
    D.ell(gg, 0, 0.31, 0.29, 0.30);
    gg.fillStyle = ink(SYSTEMS_PALETTE.walnutDark);
    D.ell(gg, -0.10, 0.34, 0.19, 0.25);
  }, { w: 0.76, h: 0.76, res: 60, name: 'eng-head-side' });
  const hsZ = behindZ(headSide, Z.face);
  const hsCut = bandCut(
    bandCut(headSide[0], torsoTop + GAP - headY, hatY - GAP - headY),
    extOf(headSide).x1 - 0.16, 9, 0,
  );
  addE(body, headSide, seed + 4, { y: headY, z: hsZ, ry: PROFILE, name: 'eng head side', cut: hsCut });

  // Headgear ('hard' | 'cap' | 'none') strictly inside y >= 0; hatSide stays above face & under hatFront view-Y
  if (hat !== 'none') {
    const hatFront = drawnPiece((gg, ink) => {
      if (hat === 'hard') {
        gg.fillStyle = ink(SYSTEMS_PALETTE.brass);
        D.ell(gg, 0, 0.28, 0.34, 0.28);
        D.rect(gg, -0.40, 0, 0.80, 0.16, 0.05);
        gg.fillStyle = ink(SYSTEMS_PALETTE.brassLight, 'print');
        D.rect(gg, -0.06, 0.16, 0.12, 0.34, 0.03);
      } else {
        gg.fillStyle = ink(SYSTEMS_PALETTE.slateDark);
        D.rect(gg, -0.34, 0, 0.68, 0.36, 0.12);
        gg.fillStyle = ink(SYSTEMS_PALETTE.ink);
        D.rect(gg, -0.32, 0, 0.64, 0.08, 0.03);
      }
    }, { w: 1.05, h: 0.76, res: 60, name: 'eng-hat' });
    addE(body, hatFront, seed + 5, { y: hatY, z: Z.hat, name: 'eng hat' });

    const hatSide = drawnPiece((gg, ink) => {
      if (hat === 'hard') {
        gg.fillStyle = ink(shade(SYSTEMS_PALETTE.brass, -0.06));
        D.ell(gg, 0, 0.07, 0.14, 0.07);
        D.rect(gg, -0.13, 0, 0.27, 0.12, 0.04);
      } else {
        gg.fillStyle = ink(SYSTEMS_PALETTE.slateDark);
        D.rect(gg, -0.13, 0, 0.26, 0.13, 0.04);
        D.rect(gg, 0.04, 0, 0.14, 0.05, 0.02);
      }
    }, { w: 0.56, h: 0.34, res: 60, name: 'eng-hat-side' });
    addE(body, hatSide, seed + 6, { y: 2.57, z: behindZ(hatSide, Z.hat), ry: PROFILE, name: 'eng hat side' });
  }

  const armF = (nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(coat);
    D.rect(gg, -0.09, 0.14, 0.18, 0.62, 0.07);
    gg.fillStyle = ink(SYSTEMS_PALETTE.skin);
    D.ell(gg, 0, 0.08, 0.08, 0.08);
  }, { w: 0.32, h: 0.90, res: 60, name: nm });

  const armS = (nm) => drawnPiece((gg, ink) => {
    gg.fillStyle = ink(shade(coat, -0.08));
    D.rect(gg, -0.06, 0.14, 0.12, 0.38, 0.04);
    gg.fillStyle = ink(SYSTEMS_PALETTE.skin);
    D.ell(gg, 0, 0.08, 0.06, 0.07);
  }, { w: 0.24, h: 0.68, res: 60, name: nm });

  const shX = tx.x1 + extOf(armF('arm')).x1 + SIDE;
  const arms = [-shX, shX].map((x, i) => {
    const sh = new THREE.Group();
    sh.position.set(x, 1.90, Z.torso);
    body.add(sh);
    const s = armS(`eng arm ${i} side`);
    addE(sh, armF(`eng arm ${i}`), seed + 30 + i, { y: -0.76, name: `eng arm ${i}` });
    addE(sh, s, seed + 40 + i, { y: -0.76, z: behindZ(s, 0), ry: PROFILE, name: `eng arm ${i} side` });
    return sh;
  });

  // Tool in right hand strictly inside y >= 0
  let toolMesh = null;
  if (tool === 'blueprint') {
    const bp = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(SYSTEMS_PALETTE.blueprintBlue);
      D.rect(gg, -0.10, 0.04, 0.20, 0.84, 0.06);
      gg.fillStyle = ink(SYSTEMS_PALETTE.cream);
      D.ell(gg, 0, 0.88, 0.11, 0.06);
      gg.fillStyle = ink(SYSTEMS_PALETTE.brass, 'print');
      D.rect(gg, -0.10, 0.42, 0.20, 0.09);
    }, { w: 0.44, h: 1.12, res: 60, name: 'eng-blueprint' });
    toolMesh = addE(arms[1], bp, seed + 50, { x: 0.14, y: -0.78, z: 0.12, ry: PROFILE, name: 'eng blueprint' });
  } else if (tool === 'wrench') {
    const wr = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(SYSTEMS_PALETTE.slate);
      D.rect(gg, -0.06, 0.12, 0.12, 0.72, 0.04);
      gg.fillStyle = ink(SYSTEMS_PALETTE.brass);
      D.ell(gg, 0, 0.84, 0.16, 0.14);
      D.ell(gg, 0, 0.13, 0.13, 0.11);
    }, { w: 0.56, h: 1.15, res: 60, name: 'eng-wrench' });
    toolMesh = addE(arms[1], wr, seed + 51, { x: 0.14, y: -0.78, z: 0.12, ry: PROFILE, name: 'eng wrench' });
  } else if (tool === 'lever') {
    const lv = drawnPiece((gg, ink) => {
      gg.fillStyle = ink(SYSTEMS_PALETTE.walnutDark);
      D.rect(gg, -0.05, 0, 0.10, 0.92, 0.03);
      gg.fillStyle = ink(SYSTEMS_PALETTE.vermilion);
      D.ell(gg, 0, 0.94, 0.12, 0.12);
      gg.fillStyle = ink(SYSTEMS_PALETTE.brass, 'print');
      D.rect(gg, -0.05, 0.52, 0.10, 0.08);
    }, { w: 0.44, h: 1.22, res: 60, name: 'eng-lever' });
    toolMesh = addE(arms[1], lv, seed + 52, { x: 0.14, y: -0.78, z: 0.12, ry: PROFILE, name: 'eng lever' });
  }

  const legLen = 0.88 * 1.25;
  const stepLen = 1.15;
  const R = stepLen / (2 * legLen);
  const legSwing = (ph, gait) => {
    const u = (ph / Math.PI) % 2;
    const A = gait * R;
    if (u >= 1) return A * (3 - 2 * u);
    const e = u * u * (3 - 2 * u);
    return A * (2 * e - 1);
  };

  g.userData.stride = (walked, gait) => {
    const ph = (walked / stepLen) * Math.PI;
    const l0 = legSwing(ph, gait);
    const l1 = legSwing(ph + Math.PI, gait);
    legs[0].rotation.x = -l0;
    legs[1].rotation.x = -l1;
    arms[0].rotation.x = l0 * 0.65;
    arms[1].rotation.x = l1 * 0.65 * 0.30;
    body.position.y = Math.abs(Math.sin(ph)) * 0.045 * gait;
  };

  g.scale.setScalar(scale);
  g.userData.parts = { body, legs, arms, toolMesh };
  return g;
}
