// Procedural felt-piano, harp, and warm-bell score starter for Paper Worlds Studio episodes.
// Compatible with `renderScoreOffline(score, seconds, { sampleRate, from })` in `papercraft/lib/paper-music.js`.
// Supports D Dorian (historical weight, mystery, siege/crisis) and D Lydian (mechanical wonder, urban systems).

const MODES = {
  // D Dorian: D3=50, E3=52, F3=53, G3=55, A3=57, B3=59, C4=60 | D4=62, E4=64, F4=65, G4=67, A4=69, B4=71, C5=72
  dorian: {
    tonic: [50, 57, 62],
    sub: [48, 55, 60],
    iv: [43, 50, 53],
    v: [45, 52, 57],
    vi: [46, 53, 58],
    scale: [62, 64, 65, 67, 69, 71, 72],
    resolveChord: [50, 57, 62, 65],
  },
  // D Lydian: D3=50, E3=52, F#3=54, G#3=56, A3=57, B3=59, C#4=61 | D4=62, E4=64, F#4=66, G#4=68, A4=69, B4=71, C#5=73
  lydian: {
    tonic: [50, 54, 57, 62],
    sub: [52, 56, 59, 64],
    iv: [43, 50, 54, 59],
    v: [45, 52, 57, 61],
    vi: [47, 54, 59, 62],
    scale: [62, 64, 66, 68, 69, 71, 73],
    resolveChord: [50, 54, 57, 62, 66],
  },
};

const CHAPTER_PROFILES = {
  ch01: { bpm: 78, seedOffset: 1, gain: 0.56, dry: 0.85, wet: 0.34, reverb: 2.5, drive: 'open', arp: true, bellAt: 3.2 },
  ch02: { bpm: 74, seedOffset: 2, gain: 0.54, dry: 0.85, wet: 0.32, reverb: 2.2, drive: 'steady', arp: true, bellAt: null },
  ch03: { bpm: 76, seedOffset: 3, gain: 0.56, dry: 0.85, wet: 0.34, reverb: 2.4, drive: 'pulse', arp: true, bellAt: 22.0 },
  ch04: { bpm: 84, seedOffset: 4, gain: 0.58, dry: 0.84, wet: 0.35, reverb: 2.4, drive: 'drive', arp: true, bellAt: 30.0 },
  ch05: { bpm: 62, seedOffset: 5, gain: 0.50, dry: 0.80, wet: 0.42, reverb: 3.3, drive: 'sparse', arp: false, bellAt: 34.0 },
  ch06: { bpm: 80, seedOffset: 6, gain: 0.54, dry: 0.84, wet: 0.36, reverb: 2.6, drive: 'pulse', arp: true, bellAt: null },
  ch07: { bpm: 88, seedOffset: 7, gain: 0.58, dry: 0.85, wet: 0.34, reverb: 2.3, drive: 'climax', arp: true, bellAt: 28.0 },
  ch08: { bpm: 76, seedOffset: 8, gain: 0.58, dry: 0.84, wet: 0.36, reverb: 2.8, drive: 'finale', arp: true, bellAt: 1.8 },
  short01: { bpm: 82, seedOffset: 11, gain: 0.57, dry: 0.85, wet: 0.33, reverb: 2.2, drive: 'pulse', arp: true, bellAt: 1.4 },
  short02: { bpm: 88, seedOffset: 12, gain: 0.58, dry: 0.85, wet: 0.33, reverb: 2.2, drive: 'climax', arp: true, bellAt: 1.4 },
};

function buildBars(pal, drive) {
  const s = pal.scale;
  const bassRoot = (chord) => chord[0] - 12;
  const bassFifth = (chord) => chord[0] - 5;

  const makeBass = (chord, idx) => {
    const r = bassRoot(chord);
    const f = bassFifth(chord);
    if (drive === 'sparse') return [[0, r, 0.20], [2.5, f, 0.16]];
    if (drive === 'drive' || drive === 'climax') {
      return [[0, r, 0.28], [1, f, 0.20], [2, r, 0.26], [3, f, 0.21]];
    }
    if (drive === 'pulse') {
      return [[0, r, 0.24], [1.5, f, 0.18], [2.5, r, 0.22], [3.5, f, 0.18]];
    }
    return idx % 2 === 0 ? [[0, r, 0.24], [2, f, 0.19]] : [[0, r, 0.23], [2.5, f, 0.18]];
  };

  const makeMelody = (idx) => {
    if (drive === 'sparse') {
      return idx % 2 === 0
        ? [[1, s[0], 0.17], [3, s[4] - 12, 0.15]]
        : [[0.5, s[2], 0.16], [2.5, s[1], 0.15]];
    }
    if (drive === 'climax' || drive === 'finale') {
      const top = idx === 3 ? [s[4], s[0] + 12, s[4]] : [s[2], s[4], s[6], s[5]];
      return top.map((m, k) => [k === 0 ? 0.5 : k * 1.0, m, 0.23 + (k === 2 ? 0.03 : 0)]);
    }
    const motifs = [
      [[0.5, s[0], 0.20], [2.0, s[2], 0.22], [3.0, s[1], 0.19]],
      [[0.0, s[4], 0.21], [1.5, s[3], 0.19], [3.0, s[2], 0.20]],
      [[0.5, s[1], 0.20], [2.0, s[4], 0.22], [3.0, s[5], 0.21]],
      [[0.0, s[2], 0.21], [2.0, s[0], 0.19]],
    ];
    return motifs[idx % motifs.length];
  };

  const chordOrder = drive === 'drive'
    ? [pal.tonic, pal.vi, pal.sub, pal.v]
    : drive === 'finale'
      ? [pal.tonic, pal.iv, pal.v, pal.resolveChord]
      : [pal.tonic, pal.sub, pal.v, pal.tonic];

  const chordVel = drive === 'sparse' ? 0.11 : drive === 'climax' ? 0.16 : 0.14;
  return chordOrder.map((chord, idx) => ({
    beats: 4,
    chord,
    chordVel,
    bass: makeBass(chord, idx),
    melody: makeMelody(idx),
  }));
}

/**
 * Generate a chapter or short score object for `renderScoreOffline`.
 * @param {string} chapterId - e.g. 'ch01'..'ch08', 'short01', 'short02'
 * @param {number} durationSec - chapter/short length in seconds (from timing.json)
 * @param {'dorian'|'lydian'|'auto'} mode - 'dorian' (Pillar #1 / tension), 'lydian' (Pillar #4 / wonder), or 'auto'
 */
export function getChapterScore(chapterId = 'ch01', durationSec = 60, mode = 'dorian') {
  const profile = CHAPTER_PROFILES[chapterId] || CHAPTER_PROFILES.ch01;
  const resolvedMode = mode === 'auto'
    ? (['ch04', 'ch05', 'ch06'].includes(chapterId) ? 'dorian' : 'lydian')
    : (MODES[mode] ? mode : 'dorian');

  const pal = MODES[resolvedMode];
  const bars = buildBars(pal, profile.drive);
  const filterTimed = (arr) => (arr || []).filter((e) => e.t >= 0 && e.t < Math.max(0.5, durationSec - 1.5));

  const flourishes = profile.arp
    ? [
        { t: 1.8, notes: [...pal.tonic, pal.scale[4]], step: 0.095, vel: 0.13, pan: -0.14 },
        { t: Math.max(8, durationSec * 0.45), notes: [pal.sub[0], ...pal.sub.slice(1), pal.scale[2]], step: 0.09, vel: 0.12, pan: 0.14 },
      ]
    : [];

  const bells = profile.bellAt !== null
    ? [{ t: profile.bellAt, midi: pal.scale[4], vel: 0.10, pan: 0.05, dur: 2.6 }]
    : [];

  return {
    bpm: profile.bpm,
    seed: 300 + profile.seedOffset,
    gain: profile.gain,
    dry: profile.dry,
    wet: profile.wet,
    reverbDuration: profile.reverb,
    startOffset: 0.08,
    fadeIn: 0.4,
    fadeOut: 1.2,
    bars,
    flourishes: filterTimed(flourishes),
    bells: filterTimed(bells),
  };
}
