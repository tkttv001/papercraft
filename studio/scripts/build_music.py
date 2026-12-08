#!/usr/bin/env python3
"""Gemini Lyria 3.5 Music Director, Prompt Engineer & FFmpeg Bed Builder for Folded Systems.

Ports the Music Director, Sonic Soul, 0-5s Opening Hook, 6-Layer Prompt Grammar,
SHA-256 Checkpoint Manifest, and FFmpeg Crossfade-Loop + Mid-Scoop Bed Builder
specifically tailored for Folded Systems (Miniature Systems).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import wave
from dataclasses import dataclass
from typing import Any

import numpy as np

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_SCHEDULE_PATH = os.path.join(REPO_ROOT, "studio", "schedule.json")

SAMPLE_RATE = 48000
CHANNELS = 2
MIN_VALID_AUDIO_BYTES = 10_000
MIN_AUDIO_RMS = 1e-4
STANDARD_TRACK_DURATION_S = 175
SHORT_TRACK_DURATION_S = 30
LOOP_CROSSFADE_S = 2.5
FADEOUT_DURATION_S = 1.8

VALID_GEMINI_MUSIC_GENRES: tuple[str, ...] = (
    "Nhạc điện ảnh",
    "Lo-fi",
    "Ambient",
    "Nhạc dân gian",
    "Cổ điển",
    "Acoustic",
    "Điện tử",
    "Rock",
    "Pop",
    "Hip Hop và Rap",
    "Jazz và Blues",
    "Đồng quê",
    "Nhạc K-pop",
    "Latinh",
    "Afrobeat",
    "Reggae",
    "Tuỳ chỉnh",
)

VOICEOVER_PREFERRED_GENRES: tuple[str, ...] = (
    "Ambient",
    "Lo-fi",
    "Cổ điển",
    "Acoustic",
    "Tuỳ chỉnh",
    "Nhạc điện ảnh",
    "Điện tử",
    "Nhạc dân gian",
    "Jazz và Blues",
)

VOICEOVER_DISCOURAGED_GENRES: frozenset[str] = frozenset({
    "Rock",
    "Pop",
    "Hip Hop và Rap",
    "Nhạc K-pop",
})

VALID_MODES: tuple[str, ...] = ("per-chapter", "act-4")
VALID_ACT_ROLES: tuple[str, ...] = (
    "opening_hook",
    "curious_explainer",
    "rising_conflict",
    "dramatic_climax",
    "reflective_outro",
)

MANDATORY_VOCAL_HEADROOM_SUFFIX = (
    "scooped mid-frequencies for crystal-clear vocal headroom, pure instrumental score, no vocals."
)

# Policy / acoustic-clutter replacements so prompts remain pure acoustic instruction.
_BANNED_KEYWORD_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\bthundering\s+war\s+drums?\b", "resonant acoustic pulse"),
    (r"\bpounding\s+war\s+drums?\b", "muffled low-end heartbeat pulse"),
    (r"\bblazing\s+brass\s+fanfares?\b", "majestic low brass swells"),
    (r"\baggressive\s+brass\s+braams?\b", "warm low brass resonance"),
    (r"\bfurious\s+staccato\s+strings\b", "driving staccato strings"),
    (r"\bfierce\s+combat\s+rhythm\b", "urgent rhythmic momentum"),
    (r"\bbattle\s+clash\b", "dramatic tension"),
    (r"\bchaotic\s+ensemble\b", "layered acoustic ensemble"),
    (r"\babrasive\s+distortion\b", "warm harmonic saturation"),
    (r"\bwar\s+drums?\b", "resonant frame drums"),
    (
        r"\b(?:wars?|battles?|battlefields?|blood(?:shed|y)?|kill(?:ing|ed|s)?|"
        r"murder(?:ed|s|ing)?|slaughter(?:ed|ing)?|massacr(?:e|ed|ing)?|"
        r"execut(?:e|ed|ing|ion)|tortur(?:e|ed|ing)?|tyrant(?:s)?|"
        r"corpses?|deadly|death|weapons?|swords?|spears?|guns?|bombs?|"
        r"violen(?:t|ce)|sieges?|clash(?:es|ing)?|combat|skirmish(?:es)?|assaults?)\b",
        "dramatic",
    ),
    (
        r"(?i)(?:chiến\s+tranh|trận\s+chiến|máu\s+lửa|đẫm\s+máu|tử\s+hình|"
        r"hành\s+quyết|tra\s+tấn|thảm\s+sát|bạo\s+chúa|vũ\s+khí|đao\s+kiếm|chém\s+giết)",
        "dramatic",
    ),
)

_GENRE_HOOK_MATRIX: dict[str, tuple[str, str]] = {
    "Nhạc điện ảnh": (
        "crisp staccato burst and resonant low downbeat",
        "easing into warm sustained low pads",
    ),
    "Lo-fi": (
        "warm vinyl drop and mellow chord cadence",
        "flowing into a relaxed mellow groove",
    ),
    "Ambient": (
        "ethereal reverse swell and crystalline chime",
        "dissolving into an expansive cushion",
    ),
    "Acoustic": (
        "crisp fingerpicked lick and warm organic attack",
        "settling into a gentle arpeggio bed",
    ),
    "Cổ điển": (
        "decisive opening strike and delicate chamber ostinato",
        "opening into a spacious chamber bed",
    ),
    "Điện tử": (
        "clean analog pluck and subtle rising filter pulse",
        "gliding into a steady minimal pulse",
    ),
    "Nhạc dân gian": (
        "haunting solo ornament and resonant wooden downbeat",
        "settling into a quiet meditative bed",
    ),
    "Tuỳ chỉnh": (
        "expressive solo phrase and muted frame-drum hit",
        "settling into warm sustained low pads",
    ),
    "Jazz và Blues": (
        "warm bass riff and soft brushed percussion",
        "easing into an understated groove",
    ),
    "Đồng quê": (
        "warm acoustic strum and gentle slide phrase",
        "settling into a relaxed acoustic bed",
    ),
}

_ACT_HOOK_OVERRIDES: dict[str, tuple[str, str]] = {
    "opening_hook": (
        "crisp melodic phrase and resonant low downbeat",
        "easing into an inquisitive spacious bed",
    ),
    "dramatic_climax": (
        "arresting staccato surge and deep resonant downbeat",
        "building toward a soaring harmonic peak",
    ),
    "reflective_outro": (
        "delicate shimmering chime and warm sustained breath",
        "dissolving into serene contemplative stillness",
    ),
}


@dataclass(frozen=True)
class SonicSoulArchetype:
    archetype_id: str
    keywords: tuple[str, ...]
    era_style: str
    lead_instrument: str
    solo_instrument: str
    accompaniment_bed: str
    atmosphere_space: str
    base_genre: str
    climax_genre: str
    outro_genre: str
    short_genre: str
    bpm_contemplative: int
    bpm_climax: int
    cultural_motif: str


SONIC_SOUL_ARCHETYPES: tuple[SonicSoulArchetype, ...] = (
    SonicSoulArchetype(
        archetype_id="roman_mediterranean",
        keywords=(
            "s1e01", "roman", "rome", "aqueduct", "pont du gard",
            "nimes", "nîmes", "castellum", "chorobates",
            "specus", "mediterranean",
        ),
        era_style="Classical Mediterranean antiquity documentary underscore",
        lead_instrument="Solo Cello and Classical Nylon Guitar",
        solo_instrument="Solo Acoustic Cello",
        accompaniment_bed="warm sustained low string pads and subtle stone frame pulse",
        atmosphere_space="sunlit Mediterranean limestone colonnade",
        base_genre="Cổ điển",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Nhạc điện ảnh",
        bpm_contemplative=68,
        bpm_climax=92,
        cultural_motif="graceful modal phrasing and marble-hall clarity",
    ),
    SonicSoulArchetype(
        archetype_id="panama_tropical",
        keywords=(
            "s1e02", "panama", "gatun", "miraflores", "canal", "isthmus",
            "tropical", "culebra", "continental divide",
        ),
        era_style="Tropical maritime engineering documentary underscore",
        lead_instrument="Warm Acoustic Marimba and Solo Cello",
        solo_instrument="Warm Acoustic Marimba",
        accompaniment_bed="deep sustained low strings and steady hydraulic mallet pulse",
        atmosphere_space="humid tropical canal lock chamber",
        base_genre="Nhạc điện ảnh",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Nhạc điện ảnh",
        bpm_contemplative=72,
        bpm_climax=94,
        cultural_motif="rolling oceanic swell and rhythmic lockstep precision",
    ),
    SonicSoulArchetype(
        archetype_id="dutch_hydraulic",
        keywords=(
            "s1e03", "dutch", "polder", "windmill", "boezem",
            "archimedes", "dike",
        ),
        era_style="Northern European coastal engineering documentary underscore",
        lead_instrument="Muted Grand Piano and Chamber Cello",
        solo_instrument="Muted Felt Piano",
        accompaniment_bed="warm double-bass drone and steady timber-wheel pulse",
        atmosphere_space="windswept North Sea coastal dike",
        base_genre="Cổ điển",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Cổ điển",
        bpm_contemplative=66,
        bpm_climax=90,
        cultural_motif="measured mechanical rotation and crisp northern resolve",
    ),
    SonicSoulArchetype(
        archetype_id="venetian_lagoon",
        keywords=(
            "s1e04", "venice", "venetian", "lagoon", "adriatic", "arsenale",
            "mose", "campo", "piles",
        ),
        era_style="Venetian chamber documentary underscore",
        lead_instrument="Chamber Solo Violin and Acoustic Harp",
        solo_instrument="Chamber Solo Violin",
        accompaniment_bed="warm low cello sustain and shimmering tidal pulse",
        atmosphere_space="shimmering Adriatic stone colonnade",
        base_genre="Cổ điển",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Cổ điển",
        bpm_contemplative=66,
        bpm_climax=88,
        cultural_motif="flowing baroque counterpoint over calm lagoon tides",
    ),
    SonicSoulArchetype(
        archetype_id="persian_qanat",
        keywords=(
            "s1e05", "persian", "qanat", "desert", "oasis", "fenjaan",
            "aquifer", "iran", "kariz",
        ),
        era_style="Ancient Persian desert oasis documentary underscore",
        lead_instrument="Persian Oud and Ney Reed Flute",
        solo_instrument="Solo Ney Reed Flute",
        accompaniment_bed="soft Daf frame pulse and warm deep string drone",
        atmosphere_space="starlit desert oasis courtyard",
        base_genre="Tuỳ chỉnh",
        climax_genre="Tuỳ chỉnh",
        outro_genre="Ambient",
        short_genre="Tuỳ chỉnh",
        bpm_contemplative=66,
        bpm_climax=86,
        cultural_motif="desert modal lyricism and cool subterranean stillness",
    ),
    SonicSoulArchetype(
        archetype_id="angkor_monsoon",
        keywords=(
            "s1e06", "angkor", "monsoon", "khmer", "baray", "laterite",
            "sandstone", "cambodia",
        ),
        era_style="Southeast Asian monsoon heritage documentary underscore",
        lead_instrument="Solo Bamboo Flute and Plucked Zither",
        solo_instrument="Solo Bamboo Flute",
        accompaniment_bed="warm bronze resonance and sustained low cello pads",
        atmosphere_space="vast sandstone temple reservoir",
        base_genre="Tuỳ chỉnh",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Tuỳ chỉnh",
        bpm_contemplative=66,
        bpm_climax=88,
        cultural_motif="pentatonic monsoon shimmer and ancient stone tranquility",
    ),
    SonicSoulArchetype(
        archetype_id="tokyo_rail",
        keywords=(
            "s2e01", "tokyo's rail", "shinkansen", "rail hub", "headway",
            "commuter", "metro",
        ),
        era_style="Modern Japanese precision transit documentary underscore",
        lead_instrument="Minimalist Grand Piano and Clean Analog Synth",
        solo_instrument="Minimalist Grand Piano",
        accompaniment_bed="precision sub-bass pulse and airy modular arpeggio",
        atmosphere_space="crystalline Tokyo transit concourse",
        base_genre="Điện tử",
        climax_genre="Điện tử",
        outro_genre="Ambient",
        short_genre="Điện tử",
        bpm_contemplative=74,
        bpm_climax=96,
        cultural_motif="synchronized clockwork intervals and sleek harmonic momentum",
    ),
    SonicSoulArchetype(
        archetype_id="tokyo_flood_cathedral",
        keywords=(
            "s3e06", "flood-control cathedral", "saitama", "edo river",
            "underground flood", "59-pillar",
        ),
        era_style="Monumental subterranean engineering documentary underscore",
        lead_instrument="Minimalist Grand Piano and Deep Solo Cello",
        solo_instrument="Deep Resonant Solo Cello",
        accompaniment_bed="vast sub-bass cavern drone and restrained hybrid pulse",
        atmosphere_space="colossal concrete subterranean hall",
        base_genre="Ambient",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Nhạc điện ảnh",
        bpm_contemplative=64,
        bpm_climax=90,
        cultural_motif="cathedral-scale reverb and deep hydraulic power",
    ),
    SonicSoulArchetype(
        archetype_id="rotterdam_port",
        keywords=(
            "s2e02", "s2e06", "rotterdam", "mega-port", "automated",
            "container", "gantry", "agv", "atlanta", "mega-airport",
            "plane train", "airport", "runway",
        ),
        era_style="Modern automated logistics documentary underscore",
        lead_instrument="Clean Marimba Mallet and Electric Piano",
        solo_instrument="Warm Electric Piano",
        accompaniment_bed="crisp sub-bass groove and subtle modular pulse",
        atmosphere_space="vast twilight harbor logistics terminal",
        base_genre="Lo-fi",
        climax_genre="Điện tử",
        outro_genre="Ambient",
        short_genre="Lo-fi",
        bpm_contemplative=74,
        bpm_climax=92,
        cultural_motif="synchronized crane cadence and nocturnal port rhythm",
    ),
    SonicSoulArchetype(
        archetype_id="alpine_tunnel",
        keywords=("s2e04", "alpine", "alps", "base tunnel", "tbm", "gotthard"),
        era_style="Alpine tunnel engineering documentary underscore",
        lead_instrument="Solo Cello and Grand Piano",
        solo_instrument="Solo Acoustic Cello",
        accompaniment_bed="deep granite sub-bass sustain and crisp rhythmic pulse",
        atmosphere_space="deep granite Alpine mountain bore",
        base_genre="Nhạc điện ảnh",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Nhạc điện ảnh",
        bpm_contemplative=68,
        bpm_climax=92,
        cultural_motif="immense bedrock scale and steady forward bore",
    ),
    SonicSoulArchetype(
        archetype_id="barcelona_amsterdam_urban",
        keywords=(
            "s3e01", "s3e02", "barcelona", "superblock", "cerda", "cerdà",
            "amsterdam", "bike", "cyclist", "modal-filter",
        ),
        era_style="European human-scale urban design documentary underscore",
        lead_instrument="Fingerpicked Acoustic Guitar and Warm Upright Bass",
        solo_instrument="Fingerpicked Acoustic Guitar",
        accompaniment_bed="gentle marimba accents and airy brushed rhythm",
        atmosphere_space="sunlit European tree-lined civic plaza",
        base_genre="Acoustic",
        climax_genre="Lo-fi",
        outro_genre="Ambient",
        short_genre="Acoustic",
        bpm_contemplative=72,
        bpm_climax=88,
        cultural_motif="breezy geometric warmth and calm civic cadence",
    ),
    SonicSoulArchetype(
        archetype_id="london_paris_urban",
        keywords=(
            "s2e05", "s3e05", "london", "underground",
            "paris", "haussmann", "seine", "thames", "victorian",
        ),
        era_style="Historic European civic engineering documentary underscore",
        lead_instrument="Muted Grand Piano and Chamber Cello",
        solo_instrument="Chamber Solo Cello",
        accompaniment_bed="subtle pizzicato strings and crisp mechanical clockwork pulse",
        atmosphere_space="vaulted European stone gallery",
        base_genre="Cổ điển",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Cổ điển",
        bpm_contemplative=68,
        bpm_climax=90,
        cultural_motif="structured neoclassical symmetry and subterranean intrigue",
    ),
    SonicSoulArchetype(
        archetype_id="medieval_watermill",
        keywords=("watermill", "camshaft", "overshot", "trip-hammer", "medieval"),
        era_style="Pre-industrial European workshop documentary underscore",
        lead_instrument="Acoustic Lute and Wooden Flute",
        solo_instrument="Warm Wooden Flute",
        accompaniment_bed="steady wooden waterwheel pulse and warm low cello drone",
        atmosphere_space="mossy timber river millhouse",
        base_genre="Nhạc dân gian",
        climax_genre="Acoustic",
        outro_genre="Ambient",
        short_genre="Nhạc dân gian",
        bpm_contemplative=68,
        bpm_climax=88,
        cultural_motif="rhythmic timber gearwork and flowing mill-race warmth",
    ),
    SonicSoulArchetype(
        archetype_id="power_grid",
        keywords=("s4e02", "power grid", "60hz", "50hz", "50/60hz", "us & european", "interconnect", "frequency", "substation", "pumped-hydro"),
        era_style="Modern electrical grid documentary underscore",
        lead_instrument="Analog Synth Arpeggio and Minimalist Piano",
        solo_instrument="Minimalist Grand Piano",
        accompaniment_bed="harmonic sub-bass hum and crisp rhythmic electronic pulse",
        atmosphere_space="high-precision grid control center",
        base_genre="Điện tử",
        climax_genre="Điện tử",
        outro_genre="Ambient",
        short_genre="Điện tử",
        bpm_contemplative=74,
        bpm_climax=94,
        cultural_motif="phase-locked 60Hz resonance and kinetic energy balance",
    ),
    SonicSoulArchetype(
        archetype_id="suspension_bridge",
        keywords=("s4e03", "golden gate", "san francisco", "100-mph", "art deco", "suspension bridge", "parabolic", "cable", "vortex", "bridge"),
        era_style="Monumental structural physics documentary underscore",
        lead_instrument="Soaring Solo Violin and Grand Piano",
        solo_instrument="Grand Acoustic Piano",
        accompaniment_bed="warm sustained low strings and airy harmonic swells",
        atmosphere_space="windswept steel cable bridge span",
        base_genre="Nhạc điện ảnh",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Nhạc điện ảnh",
        bpm_contemplative=70,
        bpm_climax=94,
        cultural_motif="sweeping parabolic tension and soaring structural poise",
    ),
    SonicSoulArchetype(
        archetype_id="nordic_heating",
        keywords=("s4e04", "nordic", "district heating", "thermal", "scandinavian", "winter"),
        era_style="Nordic minimalist documentary underscore",
        lead_instrument="Nordic Felt Piano and Solo Cello",
        solo_instrument="Nordic Felt Piano",
        accompaniment_bed="warm analog sub pad and serene slow string sustain",
        atmosphere_space="crisp winter Nordic courtyard",
        base_genre="Cổ điển",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Ambient",
        bpm_contemplative=64,
        bpm_climax=84,
        cultural_motif="intimate Scandinavian warmth against crisp northern air",
    ),
    SonicSoulArchetype(
        archetype_id="skyscraper_damper",
        keywords=("s4e05", "skyscraper", "supertall", "damper", "pendulum", "seismic", "high winds", "manhattan", "wind-portal"),
        era_style="Modern high-altitude structural documentary underscore",
        lead_instrument="Minimalist Grand Piano and Deep Cello",
        solo_instrument="Deep Acoustic Cello",
        accompaniment_bed="resonant sub-bass pendulum pulse and clean hybrid strings",
        atmosphere_space="high-altitude glass tower atrium",
        base_genre="Nhạc điện ảnh",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Nhạc điện ảnh",
        bpm_contemplative=72,
        bpm_climax=96,
        cultural_motif="counter-phase pendulum balance and towering altitude",
    ),
    SonicSoulArchetype(
        archetype_id="city_water_cycle",
        keywords=("s4e06", "nyc", "new york", "catskill", "delaware", "rooftop", "water tower", "billion gallons", "water loop", "filtration", "watershed", "tap water"),
        era_style="Modern civic infrastructure documentary underscore",
        lead_instrument="Clean Mallet Marimba and Felt Piano",
        solo_instrument="Muted Felt Piano",
        accompaniment_bed="fluid low-end groove and transparent shimmering pads",
        atmosphere_space="serene modern waterworks basin",
        base_genre="Lo-fi",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Lo-fi",
        bpm_contemplative=70,
        bpm_climax=88,
        cultural_motif="continuous closed-loop circulation and clean rhythmic flow",
    ),
    SonicSoulArchetype(
        archetype_id="us_interstate_interchange",
        keywords=("s2e03", "interstate", "interchange", "stack interchange", "highway", "expressway", "ramp-metering"),
        era_style="Modern American highway transit documentary underscore",
        lead_instrument="Warm Electric Piano and Clean Acoustic Guitar",
        solo_instrument="Warm Electric Piano",
        accompaniment_bed="crisp analog sub-bass pulse and steady rhythmic brushed groove",
        atmosphere_space="sunlit elevated American highway overpass",
        base_genre="Lo-fi",
        climax_genre="Điện tử",
        outro_genre="Ambient",
        short_genre="Lo-fi",
        bpm_contemplative=74,
        bpm_climax=94,
        cultural_motif="sweeping multi-lane momentum and clean modern clarity",
    ),
    SonicSoulArchetype(
        archetype_id="us_civic_megaproject",
        keywords=("s3e03", "s3e04", "chicago", "river reversal", "screw-jack", "wacker", "boston", "big dig", "zakim", "slurry-wall", "immersed harbor"),
        era_style="American urban engineering documentary underscore",
        lead_instrument="Muted Grand Piano and Acoustic Upright Bass",
        solo_instrument="Muted Grand Piano",
        accompaniment_bed="warm low string sustain and measured mechanical percussion pulse",
        atmosphere_space="vaulted brick and steel metropolitan cavern",
        base_genre="Cổ điển",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Cổ điển",
        bpm_contemplative=70,
        bpm_climax=92,
        cultural_motif="industrial American grit and structural precision",
    ),
    SonicSoulArchetype(
        archetype_id="hoover_dam_hydro",
        keywords=("s4e01", "hoover dam", "black canyon", "lake mead", "penstock", "francis", "arch-gravity", "spillway"),
        era_style="Monumental American desert hydroelectric documentary underscore",
        lead_instrument="Resonant Solo Cello and Warm Acoustic Guitar",
        solo_instrument="Resonant Solo Cello",
        accompaniment_bed="deep canyon sub-bass sustain and steady hydraulic turbine pulse",
        atmosphere_space="vast sunlit desert canyon concrete dam",
        base_genre="Nhạc điện ảnh",
        climax_genre="Nhạc điện ảnh",
        outro_genre="Ambient",
        short_genre="Nhạc điện ảnh",
        bpm_contemplative=68,
        bpm_climax=94,
        cultural_motif="colossal canyon acoustics and poised hydroelectric power",
    ),
)

_SERIES_FALLBACKS: dict[str, SonicSoulArchetype] = {
    "s1": SONIC_SOUL_ARCHETYPES[0],
    "s2": SONIC_SOUL_ARCHETYPES[8],
    "s3": SONIC_SOUL_ARCHETYPES[11],
    "s4": SONIC_SOUL_ARCHETYPES[14],
}

_DEFAULT_ARCHETYPE = SonicSoulArchetype(
    archetype_id="folded_systems_default",
    keywords=(),
    era_style="Tactile architectural documentary underscore",
    lead_instrument="Muted Grand Piano and Solo Cello",
    solo_instrument="Solo Acoustic Cello",
    accompaniment_bed="warm sustained low string pads and subtle wooden pulse",
    atmosphere_space="spacious miniature diorama studio",
    base_genre="Cổ điển",
    climax_genre="Nhạc điện ảnh",
    outro_genre="Ambient",
    short_genre="Nhạc điện ảnh",
    bpm_contemplative=68,
    bpm_climax=90,
    cultural_motif="intricate paper-craft geometry and curious discovery",
)


def _find_ffmpeg_pair() -> tuple[str, str]:
    ffmpeg_exe = shutil.which("ffmpeg")
    ffprobe_exe = shutil.which("ffprobe")
    if not ffmpeg_exe:
        raise RuntimeError("[build_music] ffmpeg not found on PATH")
    if not ffprobe_exe:
        raise RuntimeError("[build_music] ffprobe not found on PATH")
    return ffmpeg_exe, ffprobe_exe


def _probe_audio(path: str, ffprobe_exe: str | None = None) -> dict[str, Any]:
    probe = ffprobe_exe or shutil.which("ffprobe")
    if not probe:
        raise RuntimeError("[build_music._probe_audio] ffprobe not found on PATH")
    res = subprocess.run(
        [
            probe,
            "-v",
            "error",
            "-show_entries",
            "format=duration,size",
            "-show_entries",
            "stream=codec_type,codec_name,sample_rate,channels",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"[build_music._probe_audio] ffprobe failed on {path}: {res.stderr.strip()}")
    data = json.loads(res.stdout or "{}")
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})
    return {
        "audio": audio,
        "duration_s": float(fmt.get("duration") or 0.0),
        "size_bytes": int(fmt.get("size") or 0),
    }


def _compute_wav_rms(wav_path: str) -> tuple[float, float, int, int]:
    with wave.open(wav_path, "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)
    if sw != 2 or n_frames == 0 or not raw:
        raise RuntimeError(
            f"[build_music._compute_wav_rms] Invalid PCM WAV {wav_path} "
            f"(channels={ch}, sampwidth={sw}, rate={sr}, frames={n_frames})"
        )
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    rms = float(np.sqrt(np.mean(arr * arr)))
    dur_s = n_frames / max(1, sr)
    return rms, dur_s, sr, ch


def _sanitize_acoustic_phrase(text: str) -> str:
    clean = str(text or "").replace("–", "-").replace("—", "-").strip()
    if not clean:
        return ""
    clean = re.sub(r"\([^)]*\)", "", clean)
    clean = re.sub(
        r"\b[A-G][#b]?(?:m|maj|min|dim|aug|sus\d?)?(?:\d+)?(?:\s*[-→/]\s*[A-G][#b]?(?:m|maj|min|dim|aug|sus\d?)?(?:\d+)?){2,}\b",
        "",
        clean,
    )
    for pattern, repl in _BANNED_KEYWORD_REPLACEMENTS:
        clean = re.sub(pattern, repl, clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s{2,}", " ", clean).strip(" ,.;:-")
    return clean


def validate_genre(genre: str, context: str = "music.genre") -> str:
    if not isinstance(genre, str) or not genre.strip():
        raise ValueError(f"[build_music] {context} must be a non-empty string in VALID_GEMINI_MUSIC_GENRES")
    cleaned = genre.strip()
    if cleaned not in VALID_GEMINI_MUSIC_GENRES:
        raise ValueError(
            f"[build_music] Invalid {context}={cleaned!r}. "
            f"Must be one of VALID_GEMINI_MUSIC_GENRES: {VALID_GEMINI_MUSIC_GENRES}"
        )
    return cleaned


def _ensure_mandatory_suffix(prompt: str) -> str:
    text = str(prompt or "").strip()
    if MANDATORY_VOCAL_HEADROOM_SUFFIX.lower() in text.lower():
        if not text.endswith("."):
            text += "."
        return text
    text = re.sub(
        r"(?:,?\s*scooped\s+mid-frequencies\s+for\s+(?:crystal-clear\s+)?vocal\s+headroom)?(?:,?\s*pure\s+instrumental\s+score)?(?:,?\s*(?:no|zero)\s+vocals)?\.?\s*$",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip(" ,.;")
    if not text:
        return f"Cinematic documentary underscore. {MANDATORY_VOCAL_HEADROOM_SUFFIX}"
    return f"{text}; {MANDATORY_VOCAL_HEADROOM_SUFFIX}"


def compute_checkpoint_key(
    episode: str,
    clip_id: str,
    prompt: str,
    genre: str,
    duration_tier: str,
) -> str:
    payload = json.dumps(
        {
            "episode": str(episode),
            "clip_id": str(clip_id),
            "prompt": str(prompt),
            "genre": str(genre),
            "duration_tier": str(duration_tier),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _find_schedule_path(episode_dir: str, explicit_schedule: str | None = None) -> str | None:
    if explicit_schedule:
        return os.path.abspath(explicit_schedule)
    cur = os.path.abspath(episode_dir)
    for _ in range(5):
        candidate = os.path.join(cur, "schedule.json")
        if os.path.isfile(candidate):
            return candidate
        studio_candidate = os.path.join(cur, "studio", "schedule.json")
        if os.path.isfile(studio_candidate):
            return studio_candidate
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return DEFAULT_SCHEDULE_PATH if os.path.isfile(DEFAULT_SCHEDULE_PATH) else None


def load_episode_inputs(
    episode_dir: str,
    schedule_path: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]:
    """Load required script.json plus optional narration/timing.json and studio/schedule.json."""
    ep_abs = os.path.abspath(episode_dir)
    script_path = os.path.join(ep_abs, "script.json")
    if not os.path.isfile(script_path):
        raise FileNotFoundError(f"[build_music] Missing required script.json at {script_path}")

    with open(script_path, "r", encoding="utf-8") as fh:
        script_spec = json.load(fh)
    if not isinstance(script_spec, dict) or not isinstance(script_spec.get("chapters"), list) or not script_spec["chapters"]:
        raise ValueError(f"[build_music] Invalid script.json (missing non-empty 'chapters'): {script_path}")

    timing: dict[str, Any] | None = None
    timing_path = os.path.join(ep_abs, "narration", "timing.json")
    if os.path.isfile(timing_path):
        with open(timing_path, "r", encoding="utf-8") as fh:
            timing = json.load(fh)

    schedule_entry: dict[str, Any] | None = None
    resolved_schedule = _find_schedule_path(ep_abs, schedule_path)
    if resolved_schedule and os.path.isfile(resolved_schedule):
        with open(resolved_schedule, "r", encoding="utf-8") as fh:
            schedule_data = json.load(fh)
        ep_slug = (script_spec.get("episode") or os.path.basename(ep_abs)).strip()
        series_map = {
            s.get("id"): s.get("title") or s.get("playlist_name")
            for s in schedule_data.get("series", [])
            if isinstance(s, dict) and s.get("id")
        }
        for entry in schedule_data.get("episodes", []):
            if isinstance(entry, dict) and entry.get("id") == ep_slug:
                schedule_entry = dict(entry)
                sid = entry.get("series_id")
                if sid and sid in series_map and "series_title" not in schedule_entry:
                    schedule_entry["series_title"] = series_map[sid]
                break

    return script_spec, timing, schedule_entry


def _validate_music_config_block(music_cfg: Any) -> dict[str, Any]:
    if music_cfg is None:
        return {}
    if not isinstance(music_cfg, dict):
        raise ValueError("[build_music] script.json 'music' block must be a JSON object")

    if "mode" in music_cfg and music_cfg["mode"] is not None:
        if music_cfg["mode"] not in VALID_MODES:
            raise ValueError(
                f"[build_music] Invalid music.mode={music_cfg['mode']!r}; expected one of {VALID_MODES}"
            )
    if "genre" in music_cfg and music_cfg["genre"] is not None:
        validate_genre(music_cfg["genre"], "music.genre")

    sonic_soul = music_cfg.get("sonic_soul")
    if isinstance(sonic_soul, dict) and sonic_soul.get("genre") is not None:
        validate_genre(sonic_soul["genre"], "music.sonic_soul.genre")

    tracks_cfg = music_cfg.get("tracks")
    if tracks_cfg is not None:
        if isinstance(tracks_cfg, dict):
            items = list(tracks_cfg.items())
        elif isinstance(tracks_cfg, list):
            items = [
                (str(t.get("id") or t.get("chapter_id") or f"idx_{i}"), t)
                for i, t in enumerate(tracks_cfg)
                if isinstance(t, dict)
            ]
        else:
            raise ValueError("[build_music] music.tracks must be a dict keyed by chapter/clip ID or a list")

        for key, entry in items:
            if isinstance(entry, str):
                if len(entry.strip()) < 30:
                    raise ValueError(
                        f"[build_music] music.tracks[{key!r}] prompt too short ({len(entry.strip())} < 30 chars)"
                    )
            elif isinstance(entry, dict):
                if "prompt" in entry and entry["prompt"] is not None:
                    p = str(entry["prompt"]).strip()
                    if len(p) < 30:
                        raise ValueError(
                            f"[build_music] music.tracks[{key!r}].prompt too short ({len(p)} < 30 chars)"
                        )
                if "genre" in entry and entry["genre"] is not None:
                    validate_genre(entry["genre"], f"music.tracks[{key!r}].genre")
                if "act_role" in entry and entry["act_role"] is not None:
                    if entry["act_role"] not in VALID_ACT_ROLES:
                        raise ValueError(
                            f"[build_music] Invalid music.tracks[{key!r}].act_role={entry['act_role']!r}"
                        )
            else:
                raise ValueError(f"[build_music] music.tracks[{key!r}] must be a string or dict")

    return music_cfg


def _infer_series_id(episode_slug: str, schedule_entry: dict[str, Any] | None) -> str:
    if schedule_entry and isinstance(schedule_entry.get("series_id"), str):
        return schedule_entry["series_id"].strip()
    m = re.match(r"^(s\d+)e\d+", episode_slug.lower())
    return m.group(1) if m else ""


def resolve_sonic_soul(
    script_spec: dict[str, Any],
    schedule_entry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Derive instrumentation (1-2 leads), atmosphere space, genres, and BPM curve for an episode."""
    music_cfg = _validate_music_config_block(script_spec.get("music"))
    episode_slug = (script_spec.get("episode") or (schedule_entry or {}).get("id") or "episode").strip()
    series_id = _infer_series_id(episode_slug, schedule_entry)

    text_chunks = [
        episode_slug,
        str(script_spec.get("series") or ""),
        str(script_spec.get("title") or ""),
        str((schedule_entry or {}).get("title") or ""),
        " ".join(str(m) for m in ((schedule_entry or {}).get("hero_mechanics") or [])),
    ]
    for ch in script_spec.get("chapters", []):
        if isinstance(ch, dict):
            text_chunks.append(str(ch.get("title") or ""))
            for beat in ch.get("beats", [])[:2]:
                if isinstance(beat, dict):
                    text_chunks.append(str(beat.get("visual_cue") or ""))
                    text_chunks.append(str(beat.get("text") or "")[:160])

    sonic_override = music_cfg.get("sonic_soul")
    if isinstance(sonic_override, str):
        text_chunks.insert(0, sonic_override)
    elif isinstance(sonic_override, dict):
        text_chunks.insert(0, " ".join(str(v) for v in sonic_override.values() if isinstance(v, str)))

    haystack = " ".join(text_chunks).lower()

    best_arch: SonicSoulArchetype | None = None
    best_score = 0
    for arch in SONIC_SOUL_ARCHETYPES:
        score = sum(3 if kw == episode_slug.lower() or kw in episode_slug.lower() else 1 for kw in arch.keywords if kw in haystack)
        if score > best_score:
            best_score = score
            best_arch = arch

    if best_arch is None:
        best_arch = _SERIES_FALLBACKS.get(series_id, _DEFAULT_ARCHETYPE)

    overrides_applied: dict[str, Any] = {}
    lead_instrument = best_arch.lead_instrument
    solo_instrument = best_arch.solo_instrument
    accompaniment_bed = best_arch.accompaniment_bed
    atmosphere_space = best_arch.atmosphere_space
    era_style = best_arch.era_style
    base_genre = best_arch.base_genre
    climax_genre = best_arch.climax_genre
    outro_genre = best_arch.outro_genre
    short_genre = best_arch.short_genre
    cultural_motif = best_arch.cultural_motif

    if isinstance(sonic_override, str) and sonic_override.strip():
        clean_motif = _sanitize_acoustic_phrase(sonic_override)
        if clean_motif:
            cultural_motif = clean_motif[:120]
        overrides_applied["sonic_soul"] = sonic_override.strip()
    elif isinstance(sonic_override, dict):
        if sonic_override.get("lead_instrument"):
            lead_instrument = _sanitize_acoustic_phrase(sonic_override["lead_instrument"]) or lead_instrument
            solo_instrument = lead_instrument.split(" and ")[0].strip()
        if sonic_override.get("atmosphere_space"):
            atmosphere_space = _sanitize_acoustic_phrase(sonic_override["atmosphere_space"]) or atmosphere_space
        if sonic_override.get("era_style"):
            era_style = _sanitize_acoustic_phrase(sonic_override["era_style"]) or era_style
        if sonic_override.get("accompaniment_bed"):
            accompaniment_bed = _sanitize_acoustic_phrase(sonic_override["accompaniment_bed"]) or accompaniment_bed
        if sonic_override.get("genre"):
            base_genre = validate_genre(sonic_override["genre"], "music.sonic_soul.genre")
        overrides_applied["sonic_soul"] = sonic_override

    if music_cfg.get("lead_instrument"):
        clean_lead = _sanitize_acoustic_phrase(music_cfg["lead_instrument"])
        if clean_lead:
            lead_instrument = clean_lead
            solo_instrument = re.split(r"\s+(?:and|&)\s+|,", clean_lead, maxsplit=1)[0].strip()
            overrides_applied["lead_instrument"] = clean_lead

    if music_cfg.get("atmosphere_space"):
        clean_space = _sanitize_acoustic_phrase(music_cfg["atmosphere_space"])
        if clean_space:
            atmosphere_space = clean_space
            overrides_applied["atmosphere_space"] = clean_space

    if music_cfg.get("genre"):
        explicit_genre = validate_genre(music_cfg["genre"], "music.genre")
        base_genre = explicit_genre
        short_genre = explicit_genre
        if explicit_genre in ("Tuỳ chỉnh", "Điện tử", "Nhạc điện ảnh"):
            climax_genre = explicit_genre
        overrides_applied["genre"] = explicit_genre

    return {
        "archetype_id": best_arch.archetype_id,
        "episode_slug": episode_slug,
        "series_id": series_id,
        "era_style": era_style,
        "lead_instrument": lead_instrument,
        "solo_instrument": solo_instrument,
        "accompaniment_bed": accompaniment_bed,
        "atmosphere_space": atmosphere_space,
        "base_genre": base_genre,
        "climax_genre": climax_genre,
        "outro_genre": outro_genre,
        "short_genre": short_genre,
        "bpm_contemplative": best_arch.bpm_contemplative,
        "bpm_climax": best_arch.bpm_climax,
        "cultural_motif": cultural_motif,
        "overrides_applied": overrides_applied,
    }


def _estimate_clip_duration_s(clip_spec: dict[str, Any], default_s: float) -> float:
    if isinstance(clip_spec.get("duration_s"), (int, float)) and clip_spec["duration_s"] > 0:
        return float(clip_spec["duration_s"])
    beats = clip_spec.get("beats") or []
    if not beats:
        return default_s
    total = float(clip_spec.get("intro_pause_s", 1.0))
    for beat in beats:
        if not isinstance(beat, dict):
            continue
        words = len(str(beat.get("text") or "").split())
        total += max(2.5, words / 2.45) + float(beat.get("pause_after_s", 0.9))
    return round(max(12.0, total), 3)


def _lookup_timing_map(timing: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    mapping: dict[str, dict[str, Any]] = {}
    if not timing:
        return mapping
    for section in ("chapters", "shorts"):
        for item in timing.get(section, []):
            if isinstance(item, dict) and item.get("id"):
                mapping[str(item["id"])] = item
    return mapping


def _infer_chapter_act_role(idx: int, total: int, mood: str, title: str) -> str:
    if total <= 1:
        return "dramatic_climax"
    if idx == 0:
        return "opening_hook"
    if idx == total - 1:
        return "reflective_outro"
    if idx == total - 2:
        return "dramatic_climax"
    lower = f"{mood} {title}".lower()
    if idx <= max(1, (total - 1) // 3) and "crisis" not in lower and "rain" not in lower:
        return "curious_explainer"
    if "sunrise" in lower or "turning point" in lower:
        return "dramatic_climax"
    return "rising_conflict"


def _resolve_genre_for_role(sonic_soul: dict[str, Any], act_role: str, mood: str, is_short: bool = False) -> str:
    if is_short:
        genre = sonic_soul["climax_genre"] if act_role == "dramatic_climax" else sonic_soul["short_genre"]
    elif act_role == "reflective_outro":
        genre = sonic_soul["outro_genre"]
    elif act_role == "dramatic_climax":
        genre = sonic_soul["climax_genre"]
    elif act_role == "rising_conflict" and mood == "rainDusk":
        genre = sonic_soul["climax_genre"]
    else:
        genre = sonic_soul["base_genre"]

    if genre in VOICEOVER_DISCOURAGED_GENRES:
        return "Nhạc điện ảnh"
    return genre if genre in VALID_GEMINI_MUSIC_GENRES else "Nhạc điện ảnh"


def _resolve_bpm_for_role(sonic_soul: dict[str, Any], act_role: str, idx: int, total: int, mood: str, is_short: bool = False) -> int:
    low = int(sonic_soul["bpm_contemplative"])
    high = int(sonic_soul["bpm_climax"])
    mid = round((low + high) / 2)

    if is_short:
        return min(96, max(80, high - 2 if act_role == "dramatic_climax" else mid + 4))
    if act_role == "opening_hook":
        return min(76, max(68, low + 4))
    if act_role == "curious_explainer":
        return min(76, max(64, low + (4 if idx >= 2 else 0)))
    if act_role == "rising_conflict":
        if mood == "night":
            return min(78, max(68, low + 4))
        if mood == "rainDusk":
            return min(88, max(80, mid + 6))
        return min(86, max(76, mid))
    if act_role == "dramatic_climax":
        return min(96, max(84, high))
    # reflective_outro
    return max(64, min(72, low - 2))


def _compose_track_prompt(
    sonic_soul: dict[str, Any],
    act_role: str,
    mood: str,
    bpm: int,
    genre: str,
    is_short: bool = False,
) -> str:
    use_solo = act_role == "reflective_outro" or (act_role == "rising_conflict" and mood == "night") or (act_role == "curious_explainer" and mood == "day" and bpm <= 68)
    featured_lead = sonic_soul["solo_instrument"] if use_solo else sonic_soul["lead_instrument"]

    hook_pair = _ACT_HOOK_OVERRIDES.get(act_role) or _GENRE_HOOK_MATRIX.get(genre) or _GENRE_HOOK_MATRIX["Nhạc điện ảnh"]
    if genre in ("Lo-fi", "Ambient", "Tuỳ chỉnh", "Acoustic", "Điện tử", "Nhạc dân gian") and act_role != "dramatic_climax":
        hook_pair = _GENRE_HOOK_MATRIX.get(genre, hook_pair)
    hook_technique, transition_cue = hook_pair

    arc_descriptions = {
        "opening_hook": "Inquisitive rising phrasing with wide architectural poise",
        "curious_explainer": "Transparent phrasing and steady mechanical clarity",
        "rising_conflict": (
            "Hushed nocturnal tension and taut rhythmic pulse"
            if mood == "night"
            else "Tightening ostinato pulse and rising harmonic pressure"
        ),
        "dramatic_climax": "Majestic sweeping swells to a clear kinetic crescendo",
        "reflective_outro": "Serene contemplative reprise tapering into warm stillness",
    }
    arc_clause = arc_descriptions.get(act_role, "Balanced narrative dynamics")
    era_short = re.sub(r"\s+documentary\s+underscore$", " underscore", sonic_soul["era_style"], flags=re.IGNORECASE)

    if is_short:
        prompt = (
            f"{bpm} BPM compact {era_short}. "
            f"Beat-one {featured_lead} hook with {hook_technique}, {transition_cue}. "
            f"{arc_clause} in a {sonic_soul['atmosphere_space']}; {MANDATORY_VOCAL_HEADROOM_SUFFIX}"
        )
    else:
        prompt = (
            f"{bpm} BPM {era_short}. "
            f"Beat-one {featured_lead} hook with {hook_technique}, {transition_cue}. "
            f"{arc_clause} over {sonic_soul['accompaniment_bed']} in a {sonic_soul['atmosphere_space']}; "
            f"{MANDATORY_VOCAL_HEADROOM_SUFFIX}"
        )

    return _ensure_mandatory_suffix(_sanitize_acoustic_phrase(prompt))


def _extract_track_override(music_cfg: dict[str, Any], *candidate_keys: str) -> dict[str, Any] | None:
    tracks_cfg = music_cfg.get("tracks")
    if not tracks_cfg:
        return None
    lookup: dict[str, Any] = {}
    if isinstance(tracks_cfg, dict):
        lookup = tracks_cfg
    elif isinstance(tracks_cfg, list):
        for item in tracks_cfg:
            if isinstance(item, dict):
                key = str(item.get("id") or item.get("chapter_id") or "").strip()
                if key:
                    lookup[key] = item

    for k in candidate_keys:
        if k in lookup and lookup[k] is not None:
            raw = lookup[k]
            if isinstance(raw, str):
                return {"prompt": raw.strip()}
            if isinstance(raw, dict):
                return dict(raw)
    return None


def _group_chapters_into_acts(chapters: list[dict[str, Any]]) -> list[tuple[str, str, str, list[dict[str, Any]]]]:
    """Group episode chapters into 4 narrative acts for quota-saving `act-4` mode."""
    n = len(chapters)
    act_defs = [
        ("act1_open", "opening_hook", "day"),
        ("act2_anatomy", "curious_explainer", "golden"),
        ("act3_crisis", "rising_conflict", "rainDusk"),
        ("act4_climax", "dramatic_climax", "sunrise"),
    ]
    if n == 8:
        slices = [chapters[0:2], chapters[2:4], chapters[4:6], chapters[6:8]]
    else:
        slices = []
        for i in range(4):
            start = (i * n) // 4
            end = ((i + 1) * n) // 4
            if start < end:
                slices.append(chapters[start:end])
        return [
            (act_defs[min(i, 3)][0], act_defs[min(i, 3)][1], act_defs[min(i, 3)][2], grp)
            for i, grp in enumerate(slices)
        ]

    return [
        (act_id, role, mood, grp)
        for (act_id, role, mood), grp in zip(act_defs, slices)
        if grp
    ]


def plan_episode_music(
    script_spec: dict[str, Any],
    timing: dict[str, Any] | None = None,
    schedule_entry: dict[str, Any] | None = None,
    mode: str = "per-chapter",
) -> dict[str, Any]:
    """Build complete Gemini Lyria track plan + per-clip FFmpeg bed plan for an episode."""
    if mode not in VALID_MODES:
        raise ValueError(f"[build_music] Invalid mode={mode!r}; expected one of {VALID_MODES}")

    music_cfg = _validate_music_config_block(script_spec.get("music"))
    sonic_soul = resolve_sonic_soul(script_spec, schedule_entry=schedule_entry)
    episode_slug = sonic_soul["episode_slug"]
    title = str(script_spec.get("title") or (schedule_entry or {}).get("title") or episode_slug)
    timing_map = _lookup_timing_map(timing)

    chapters = [ch for ch in script_spec.get("chapters", []) if isinstance(ch, dict) and ch.get("id")]
    shorts = [sh for sh in script_spec.get("shorts", []) if isinstance(sh, dict) and sh.get("id")]
    if not chapters:
        raise ValueError("[build_music.plan_episode_music] script_spec contains no valid chapters")

    tracks: list[dict[str, Any]] = []
    clip_beds: list[dict[str, Any]] = []

    def _build_track_entry(
        track_id: str,
        kind: str,
        clip_ids: list[str],
        act_role: str,
        mood: str,
        bpm: int,
        duration_tier: str,
        duration_seconds: int,
        override_keys: tuple[str, ...],
        is_short: bool = False,
    ) -> dict[str, Any]:
        genre = _resolve_genre_for_role(sonic_soul, act_role, mood, is_short=is_short)
        prompt = _compose_track_prompt(sonic_soul, act_role, mood, bpm, genre, is_short=is_short)
        source_origin = "auto"

        override = _extract_track_override(music_cfg, *override_keys)
        if override:
            if override.get("act_role"):
                act_role = override["act_role"]
            if override.get("genre"):
                genre = validate_genre(override["genre"], f"music.tracks[{override_keys[0]}].genre")
            if override.get("prompt"):
                raw_override = str(override["prompt"]).strip()
                if len(raw_override) < 30:
                    raise ValueError(f"[build_music] Override prompt for {track_id} is < 30 chars")
                prompt = _ensure_mandatory_suffix(raw_override)
            if isinstance(override.get("bpm"), (int, float)):
                bpm = int(override["bpm"])
            source_origin = "script_override"

        lead = sonic_soul["solo_instrument"] if act_role == "reflective_outro" else sonic_soul["lead_instrument"]
        return {
            "track_id": track_id,
            "kind": kind,
            "clip_ids": clip_ids,
            "act_role": act_role,
            "mood": mood,
            "bpm": bpm,
            "genre": genre,
            "duration_tier": duration_tier,
            "duration_seconds": duration_seconds,
            "vocals": "instrumental",
            "lead_instrument": lead,
            "prompt": prompt,
            "raw_filename": f"{track_id}_raw.wav",
            "checkpoint_key": compute_checkpoint_key(episode_slug, track_id, prompt, genre, duration_tier),
            "source_origin": source_origin,
        }

    def _clip_target_duration(clip_spec: dict[str, Any], default_s: float) -> tuple[float, str]:
        cid = str(clip_spec["id"])
        if cid in timing_map and isinstance(timing_map[cid].get("duration_s"), (int, float)):
            return float(timing_map[cid]["duration_s"]), "timing.json"
        return _estimate_clip_duration_s(clip_spec, default_s), "estimated_from_script"

    if mode == "per-chapter":
        total = len(chapters)
        for idx, ch in enumerate(chapters):
            cid = str(ch["id"])
            mood = str(ch.get("mood") or "day")
            ch_title = str(ch.get("title") or cid)
            act_role = _infer_chapter_act_role(idx, total, mood, ch_title)
            bpm = _resolve_bpm_for_role(sonic_soul, act_role, idx, total, mood, is_short=False)
            tracks.append(
                _build_track_entry(
                    track_id=cid,
                    kind="chapter",
                    clip_ids=[cid],
                    act_role=act_role,
                    mood=mood,
                    bpm=bpm,
                    duration_tier="standard",
                    duration_seconds=STANDARD_TRACK_DURATION_S,
                    override_keys=(cid,),
                )
            )
            dur_s, dur_src = _clip_target_duration(ch, 65.0)
            clip_beds.append({
                "clip_id": cid,
                "kind": "chapter",
                "track_id": cid,
                "act_role": act_role,
                "target_duration_s": round(dur_s, 3),
                "duration_source": dur_src,
                "preserve_intro_hook": True,
                "start_offset_s": 0.0,
                "bed_filename": f"{cid}_bed.wav",
            })
    else:
        acts = _group_chapters_into_acts(chapters)
        for act_idx, (act_id, act_role, default_mood, grp) in enumerate(acts):
            clip_ids = [str(c["id"]) for c in grp]
            mood = str(grp[0].get("mood") or default_mood)
            bpm = _resolve_bpm_for_role(sonic_soul, act_role, act_idx, len(acts), mood, is_short=False)
            tracks.append(
                _build_track_entry(
                    track_id=act_id,
                    kind="act",
                    clip_ids=clip_ids,
                    act_role=act_role,
                    mood=mood,
                    bpm=bpm,
                    duration_tier="standard",
                    duration_seconds=STANDARD_TRACK_DURATION_S,
                    override_keys=(act_id, *clip_ids),
                )
            )
            offset_cursor = 0.0
            for pos, ch in enumerate(grp):
                cid = str(ch["id"])
                dur_s, dur_src = _clip_target_duration(ch, 65.0)
                preserve_hook = pos == 0
                clip_beds.append({
                    "clip_id": cid,
                    "kind": "chapter",
                    "track_id": act_id,
                    "act_role": act_role,
                    "target_duration_s": round(dur_s, 3),
                    "duration_source": dur_src,
                    "preserve_intro_hook": preserve_hook,
                    "start_offset_s": 0.0 if preserve_hook else round(offset_cursor, 3),
                    "bed_filename": f"{cid}_bed.wav",
                })
                offset_cursor += dur_s

    for idx, sh in enumerate(shorts):
        sid = str(sh["id"])
        src_ch = str(sh.get("source_chapter") or "")
        act_role = "dramatic_climax" if (idx == 1 or src_ch == "ch07") else "curious_explainer"
        mood = "sunrise" if act_role == "dramatic_climax" else "day"
        bpm = _resolve_bpm_for_role(sonic_soul, act_role, idx, max(1, len(shorts)), mood, is_short=True)
        tracks.append(
            _build_track_entry(
                track_id=sid,
                kind="short",
                clip_ids=[sid],
                act_role=act_role,
                mood=mood,
                bpm=bpm,
                duration_tier="short",
                duration_seconds=SHORT_TRACK_DURATION_S,
                override_keys=(sid,),
                is_short=True,
            )
        )
        dur_s, dur_src = _clip_target_duration(sh, 40.0)
        clip_beds.append({
            "clip_id": sid,
            "kind": "short",
            "track_id": sid,
            "act_role": act_role,
            "target_duration_s": round(dur_s, 3),
            "duration_source": dur_src,
            "preserve_intro_hook": True,
            "start_offset_s": 0.0,
            "bed_filename": f"{sid}_bed.wav",
        })

    return {
        "episode": episode_slug,
        "title": title,
        "series_id": sonic_soul["series_id"],
        "mode": mode,
        "sonic_soul": sonic_soul,
        "tracks": tracks,
        "clip_beds": clip_beds,
    }


def prepare_clip_music_bed(
    src_audio: str,
    out_wav: str,
    target_duration_s: float,
    preserve_intro_hook: bool = True,
    mid_scoop_eq: bool = True,
    start_offset_s: float | None = None,
) -> dict[str, Any]:
    """Prepare a 48kHz stereo PCM WAV bed trimmed/crossfade-looped to exact target_duration_s.

    - Preserves 0.0s intro hook when `preserve_intro_hook=True`.
    - Crossfade-loops (`acrossfade=d=2.5`) when source audio is shorter than `target_duration_s`.
    - Trims cleanly to exact `target_duration_s` with smooth 1.8s `afade=t=out`.
    - Applies gentle mid-scoop vocal-headroom EQ (`highpass=f=35,equalizer=f=2200:t=q:w=0.9:g=-2.5`).
    - Fails fast on missing input, ffmpeg errors, invalid format/duration, or near-silent RMS.
    """
    if not os.path.isfile(src_audio):
        raise FileNotFoundError(f"[build_music.prepare_clip_music_bed] Missing source audio: {src_audio}")
    if not math.isfinite(target_duration_s) or target_duration_s <= 0.2:
        raise ValueError(f"[build_music.prepare_clip_music_bed] Invalid target_duration_s={target_duration_s!r}")

    ffmpeg_exe, ffprobe_exe = _find_ffmpeg_pair()
    src_info = _probe_audio(src_audio, ffprobe_exe=ffprobe_exe)
    src_dur = float(src_info["duration_s"])
    if not src_info["audio"] or src_dur <= 0.25:
        raise RuntimeError(
            f"[build_music.prepare_clip_music_bed] Unreadable or too-short audio stream in {src_audio} (dur={src_dur:.3f}s)"
        )

    effective_offset = 0.0
    if not preserve_intro_hook:
        if start_offset_s is not None and start_offset_s > 0.0:
            if src_dur - start_offset_s >= max(3.0, min(target_duration_s, src_dur * 0.4)):
                effective_offset = float(start_offset_s)
        elif src_dur > target_duration_s + 8.0:
            effective_offset = min(src_dur * 0.25, max(0.0, src_dur - target_duration_s - 5.0))

    avail_dur = max(0.0, src_dur - effective_offset)
    if avail_dur < 0.5:
        effective_offset = 0.0
        avail_dur = src_dur

    eq_filter = ",highpass=f=35,equalizer=f=2200:t=q:w=0.9:g=-2.5" if mid_scoop_eq else ""
    fade_out_d = min(FADEOUT_DURATION_S, max(0.2, target_duration_s * 0.25))
    fade_out_st = max(0.0, target_duration_s - fade_out_d)
    micro_in = ",afade=t=in:st=0:d=0.35" if effective_offset > 0.05 else ""

    looped = avail_dur < target_duration_s
    xfade_d = 0.0
    if not looped:
        trim_end = effective_offset + target_duration_s
        fc = (
            f"[0:a]aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo,"
            f"atrim=start={effective_offset:.6f}:end={trim_end:.6f},asetpts=PTS-STARTPTS"
            f"{micro_in}{eq_filter},afade=t=out:st={fade_out_st:.6f}:d={fade_out_d:.6f}[aout]"
        )
    else:
        xfade_d = min(LOOP_CROSSFADE_S, max(0.2, src_dur * 0.4))
        step_dur = max(0.25, src_dur - xfade_d)
        needed = target_duration_s + 0.15 - avail_dur
        copies = max(2, 1 + math.ceil(max(0.0, needed) / step_dur))

        split_labels = "".join(f"[s{i}]" for i in range(copies))
        filters = [
            f"[0:a]aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo,asetpts=PTS-STARTPTS,asplit={copies}{split_labels}"
        ]
        if effective_offset > 0.05:
            filters.append(f"[s0]atrim=start={effective_offset:.6f},asetpts=PTS-STARTPTS{micro_in}[c0]")
            prev_label = "c0"
        else:
            prev_label = "s0"

        for i in range(1, copies):
            nxt_label = f"x{i}"
            filters.append(f"[{prev_label}][s{i}]acrossfade=d={xfade_d:.3f}:c1=tri:c2=tri[{nxt_label}]")
            prev_label = nxt_label

        filters.append(
            f"[{prev_label}]atrim=0:{target_duration_s:.6f},asetpts=PTS-STARTPTS"
            f"{eq_filter},afade=t=out:st={fade_out_st:.6f}:d={fade_out_d:.6f}[aout]"
        )
        fc = ";".join(filters)

    out_abs = os.path.abspath(out_wav)
    os.makedirs(os.path.dirname(out_abs), exist_ok=True)
    tmp_wav = f"{out_abs}.{os.getpid()}.tmp.wav"
    try:
        cmd = [
            ffmpeg_exe,
            "-y",
            "-loglevel",
            "error",
            "-i",
            src_audio,
            "-filter_complex",
            fc,
            "-map",
            "[aout]",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            str(CHANNELS),
            "-c:a",
            "pcm_s16le",
            tmp_wav,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not os.path.isfile(tmp_wav):
            raise RuntimeError(
                f"[build_music.prepare_clip_music_bed] ffmpeg failed for {out_abs}: {res.stderr.strip()}"
            )

        rms, actual_dur, sr, ch = _compute_wav_rms(tmp_wav)
        if sr != SAMPLE_RATE or ch != CHANNELS:
            raise RuntimeError(
                f"[build_music.prepare_clip_music_bed] Unexpected WAV format {sr}Hz {ch}ch for {out_abs}"
            )
        if abs(actual_dur - target_duration_s) > 0.15:
            raise RuntimeError(
                f"[build_music.prepare_clip_music_bed] Duration mismatch for {out_abs}: "
                f"expected {target_duration_s:.3f}s, got {actual_dur:.3f}s"
            )
        if rms < MIN_AUDIO_RMS:
            raise RuntimeError(
                f"[build_music.prepare_clip_music_bed] Near-silent WAV RMS={rms:.6f} for {out_abs}"
            )
        size_bytes = os.path.getsize(tmp_wav)
        os.replace(tmp_wav, out_abs)
    finally:
        if os.path.isfile(tmp_wav):
            os.remove(tmp_wav)

    return {
        "output_path": out_abs,
        "duration_s": round(actual_dur, 3),
        "sample_rate": sr,
        "channels": ch,
        "rms": round(rms, 6),
        "size_bytes": size_bytes,
        "looped": looped,
        "crossfade_s": round(xfade_d, 3),
        "start_offset_s": round(effective_offset, 3),
        "preserve_intro_hook": preserve_intro_hook,
        "mid_scoop_eq": mid_scoop_eq,
    }


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _write_json_atomic(path: str, payload: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.tmp.json"
    try:
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp_path, path)
    finally:
        if os.path.isfile(tmp_path):
            os.remove(tmp_path)


def _is_valid_raw_audio(path: str, ffprobe_exe: str) -> tuple[bool, float, int]:
    if not os.path.isfile(path):
        return False, 0.0, 0
    size_bytes = os.path.getsize(path)
    if size_bytes < MIN_VALID_AUDIO_BYTES:
        return False, 0.0, size_bytes
    try:
        info = _probe_audio(path, ffprobe_exe=ffprobe_exe)
        dur = float(info["duration_s"])
        if not info["audio"] or dur <= 0.5:
            return False, dur, size_bytes
        if path.lower().endswith(".wav"):
            rms, _, _, _ = _compute_wav_rms(path)
            if rms < MIN_AUDIO_RMS:
                return False, dur, size_bytes
        return True, dur, size_bytes
    except Exception:
        return False, 0.0, size_bytes


def build_episode_music(
    episode_dir: str,
    mode: str | None = None,
    chapters_filter: list[str] | None = None,
    concurrency: int = 3,
    stagger_s: float = 15.0,
    profile: str = "life",
    port: int = 9225,
    force: bool = False,
    schedule_path: str | None = None,
) -> dict[str, Any]:
    """Generate/reuse raw Gemini Lyria tracks via SHA-256 checkpoints and prepare clip bed WAVs."""
    ep_abs = os.path.abspath(episode_dir)
    script_spec, timing, schedule_entry = load_episode_inputs(ep_abs, schedule_path=schedule_path)
    music_cfg = _validate_music_config_block(script_spec.get("music"))
    resolved_mode = mode or music_cfg.get("mode") or "per-chapter"
    plan = plan_episode_music(script_spec, timing=timing, schedule_entry=schedule_entry, mode=resolved_mode)

    music_dir = os.path.join(ep_abs, "music")
    raw_dir = os.path.join(music_dir, "raw")
    os.makedirs(raw_dir, exist_ok=True)
    manifest_path = os.path.join(music_dir, "music_manifest.json")

    existing_manifest: dict[str, Any] = {}
    if os.path.isfile(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict):
            existing_manifest = loaded

    existing_tracks = existing_manifest.get("tracks") if isinstance(existing_manifest.get("tracks"), dict) else {}
    existing_beds = existing_manifest.get("beds") if isinstance(existing_manifest.get("beds"), dict) else {}

    sel_clips = set(chapters_filter) if chapters_filter else None
    selected_beds = [
        b for b in plan["clip_beds"]
        if not sel_clips or b["clip_id"] in sel_clips
    ]
    if not selected_beds:
        raise ValueError(f"[build_music] --chapters matched zero clips in episode {plan['episode']}")

    needed_track_ids = {b["track_id"] for b in selected_beds}
    selected_tracks = [t for t in plan["tracks"] if t["track_id"] in needed_track_ids]

    _, ffprobe_exe = _find_ffmpeg_pair()

    merged_tracks: dict[str, Any] = dict(existing_tracks)
    jobs_to_generate: list[dict[str, Any]] = []
    reused_count = 0

    for track in selected_tracks:
        tid = track["track_id"]
        raw_rel = f"music/raw/{track['raw_filename']}"
        raw_abs = os.path.join(ep_abs, raw_rel)
        prev = existing_tracks.get(tid) if isinstance(existing_tracks.get(tid), dict) else None
        key_matches = bool(
            prev
            and prev.get("status") == "completed"
            and prev.get("checkpoint_key") == track["checkpoint_key"]
        )
        valid_raw, raw_dur, raw_size = _is_valid_raw_audio(raw_abs, ffprobe_exe)

        if not force and key_matches and valid_raw:
            reused_count += 1
            merged_tracks[tid] = {
                **track,
                "raw_path": raw_rel,
                "status": "completed",
                "actual_duration_s": round(raw_dur, 3),
                "size_bytes": raw_size,
                "reused": True,
                "updated_at": prev.get("updated_at") or _now_iso(),
            }
            continue

        jobs_to_generate.append({
            "id": tid,
            "track_id": tid,
            "prompt": track["prompt"],
            "genre": track["genre"],
            "duration": track["duration_tier"],
            "duration_tier": track["duration_tier"],
            "duration_seconds": track["duration_seconds"],
            "video_type": "short" if track["duration_tier"] == "short" else "long",
            "vocals": track["vocals"],
            "audio_format": "wav",
            "lead_instrument": track["lead_instrument"],
            "bpm": str(track["bpm"]),
            "out": raw_abs,
            "out_path": raw_abs,
            "output_path": raw_abs,
            "_track": track,
            "_raw_rel": raw_rel,
        })

    if jobs_to_generate:
        if REPO_ROOT not in sys.path:
            sys.path.insert(0, REPO_ROOT)
        # Lazy import so --plan-only, bed building, and cached runs never touch browser/Playwright.
        from tools.gemini_music import generate_tracks_batch

        batch_jobs = [
            {k: v for k, v in job.items() if not k.startswith("_")}
            for job in jobs_to_generate
        ]
        results = generate_tracks_batch(
            batch_jobs,
            profile=profile,
            port=port,
            concurrency=max(1, int(concurrency)),
            stagger_s=max(0.0, float(stagger_s)),
        )
        results_by_id: dict[str, Any] = {}
        if isinstance(results, dict):
            results_by_id = results
        elif isinstance(results, list):
            for idx, item in enumerate(results):
                if isinstance(item, dict):
                    rid = str(
                        item.get("id")
                        or item.get("track_id")
                        or (jobs_to_generate[idx]["track_id"] if idx < len(jobs_to_generate) else f"idx_{idx}")
                    )
                    results_by_id[rid] = item

        for job in jobs_to_generate:
            track = job["_track"]
            tid = track["track_id"]
            raw_rel = job["_raw_rel"]
            raw_abs = job["out_path"]
            valid_raw, raw_dur, raw_size = _is_valid_raw_audio(raw_abs, ffprobe_exe)
            if not valid_raw:
                raise RuntimeError(
                    f"[build_music] Gemini music generation did not produce a valid audio file for "
                    f"track '{tid}' at {raw_abs} (size={raw_size}, dur={raw_dur:.3f}s)"
                )
            gen_meta = results_by_id.get(tid) if isinstance(results_by_id.get(tid), dict) else {}
            merged_tracks[tid] = {
                **track,
                "raw_path": raw_rel,
                "status": "completed",
                "actual_duration_s": round(raw_dur, 3),
                "size_bytes": raw_size,
                "reused": False,
                "generation_meta": gen_meta,
                "updated_at": _now_iso(),
            }

    merged_beds: dict[str, Any] = dict(existing_beds)

    def _build_one_bed(bed_spec: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        cid = bed_spec["clip_id"]
        tid = bed_spec["track_id"]
        track_entry = merged_tracks.get(tid)
        if not track_entry:
            raise RuntimeError(f"[build_music] Missing track entry '{tid}' for clip '{cid}'")
        raw_abs = os.path.join(ep_abs, track_entry["raw_path"])
        bed_rel = f"music/{bed_spec['bed_filename']}"
        bed_abs = os.path.join(ep_abs, bed_rel)
        target_s = float(bed_spec["target_duration_s"])

        prev_bed = existing_beds.get(cid) if isinstance(existing_beds.get(cid), dict) else None
        if (
            not force
            and prev_bed
            and prev_bed.get("track_checkpoint_key") == track_entry["checkpoint_key"]
            and abs(float(prev_bed.get("target_duration_s") or -1.0) - target_s) < 0.005
            and os.path.isfile(bed_abs)
            and os.path.getsize(bed_abs) >= MIN_VALID_AUDIO_BYTES
        ):
            return cid, {**prev_bed, "reused": True}

        prep = prepare_clip_music_bed(
            src_audio=raw_abs,
            out_wav=bed_abs,
            target_duration_s=target_s,
            preserve_intro_hook=bool(bed_spec["preserve_intro_hook"]),
            mid_scoop_eq=True,
            start_offset_s=float(bed_spec.get("start_offset_s") or 0.0),
        )
        return cid, {
            "clip_id": cid,
            "kind": bed_spec["kind"],
            "track_id": tid,
            "bed_wav": bed_rel,
            "target_duration_s": target_s,
            "actual_duration_s": prep["duration_s"],
            "preserve_intro_hook": bed_spec["preserve_intro_hook"],
            "mid_scoop_eq": True,
            "start_offset_s": prep["start_offset_s"],
            "looped": prep["looped"],
            "crossfade_s": prep["crossfade_s"],
            "rms": prep["rms"],
            "size_bytes": prep["size_bytes"],
            "track_checkpoint_key": track_entry["checkpoint_key"],
            "reused": False,
            "updated_at": _now_iso(),
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, max(1, len(selected_beds)))) as pool:
        futures = [pool.submit(_build_one_bed, bed_spec) for bed_spec in selected_beds]
        for fut in concurrent.futures.as_completed(futures):
            cid, bed_meta = fut.result()
            merged_beds[cid] = bed_meta

    all_track_ids = {t["track_id"] for t in plan["tracks"]}
    all_bed_ids = {b["clip_id"] for b in plan["clip_beds"]}
    all_complete = (
        all(merged_tracks.get(tid, {}).get("status") == "completed" for tid in all_track_ids)
        and all(
            cid in merged_beds and os.path.isfile(os.path.join(ep_abs, merged_beds[cid].get("bed_wav", "")))
            for cid in all_bed_ids
        )
    )

    manifest = {
        "version": 1,
        "episode": plan["episode"],
        "title": plan["title"],
        "series_id": plan["series_id"],
        "mode": plan["mode"],
        "status": "completed" if all_complete else "partial",
        "updated_at": _now_iso(),
        "sonic_soul": plan["sonic_soul"],
        "tracks": merged_tracks,
        "beds": merged_beds,
    }
    _write_json_atomic(manifest_path, manifest)

    return {
        "manifest_path": manifest_path,
        "episode": plan["episode"],
        "mode": plan["mode"],
        "status": manifest["status"],
        "tracks_reused": reused_count,
        "tracks_generated": len(jobs_to_generate),
        "beds_prepared": len(selected_beds),
        "manifest": manifest,
    }


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected integer >= 1, got {value!r}") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError(f"Expected integer >= 1, got {parsed}")
    return parsed


def _non_negative_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected float >= 0, got {value!r}") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError(f"Expected float >= 0, got {parsed}")
    return parsed


def _print_plan_human(plan: dict[str, Any]) -> None:
    soul = plan["sonic_soul"]
    print(f"=== FOLDED SYSTEMS MUSIC PLAN: {plan['episode']} ({plan['mode']}) ===")
    print(f"Title       : {plan['title']}")
    print(f"Archetype   : {soul['archetype_id']} (series={soul['series_id'] or 'auto'})")
    print(f"Sonic Soul  : {soul['era_style']}")
    print(f"Instruments : {soul['lead_instrument']} (solo={soul['solo_instrument']})")
    print(f"Space       : {soul['atmosphere_space']}")
    print(f"BPM Arc     : {soul['bpm_contemplative']} -> {soul['bpm_climax']} BPM")
    print(f"\nTracks ({len(plan['tracks'])} Gemini Lyria requests):")
    for t in plan["tracks"]:
        print(
            f"  [{t['track_id']}] {t['duration_tier']} | {t['genre']} | {t['bpm']} BPM | "
            f"{t['act_role']} -> clips={','.join(t['clip_ids'])} ({len(t['prompt'])} chars)"
        )
        print(f"      prompt: {t['prompt']}")
    print(f"\nClip Beds ({len(plan['clip_beds'])} FFmpeg WAV beds):")
    for b in plan["clip_beds"]:
        print(
            f"  [{b['clip_id']}] <- {b['track_id']} | {b['target_duration_s']:.2f}s ({b['duration_source']}) | "
            f"intro_hook={b['preserve_intro_hook']} | offset={b['start_offset_s']}s"
        )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--episode-dir", required=True, help="Episode directory containing script.json")
    ap.add_argument("--plan-only", action="store_true", help="Resolve Sonic Soul & prompts without generating audio")
    ap.add_argument("--mode", choices=VALID_MODES, default=None, help="Track mapping mode (default: script.json music.mode or per-chapter)")
    ap.add_argument("--json", action="store_true", dest="json_output", help="Emit JSON output")
    ap.add_argument("--concurrency", type=_positive_int, default=3, help="Parallel Gemini tabs (default: 3)")
    ap.add_argument("--stagger", type=_non_negative_float, default=15.0, help="Seconds between staggered tab starts (default: 15)")
    ap.add_argument("--chapters", nargs="*", help="Subset of chapter/short IDs to process")
    ap.add_argument("--profile", default="life", help="Chrome profile directory under .profiles/ (default: life)")
    ap.add_argument("--port", type=_positive_int, default=9225, help="Chrome CDP debugging port (default: 9225)")
    ap.add_argument("--force", action="store_true", help="Ignore checkpoints and regenerate all selected tracks/beds")
    ap.add_argument("--schedule", default=None, help="Optional path to studio/schedule.json")
    args = ap.parse_args()

    ep_abs = os.path.abspath(args.episode_dir)
    if args.plan_only:
        script_spec, timing, schedule_entry = load_episode_inputs(ep_abs, schedule_path=args.schedule)
        music_cfg = _validate_music_config_block(script_spec.get("music"))
        resolved_mode = args.mode or music_cfg.get("mode") or "per-chapter"
        plan = plan_episode_music(script_spec, timing=timing, schedule_entry=schedule_entry, mode=resolved_mode)
        if args.chapters:
            sel = set(args.chapters)
            plan["clip_beds"] = [b for b in plan["clip_beds"] if b["clip_id"] in sel]
            needed = {b["track_id"] for b in plan["clip_beds"]}
            plan["tracks"] = [t for t in plan["tracks"] if t["track_id"] in needed]
        if args.json_output:
            print(json.dumps(plan, indent=2, ensure_ascii=False))
        else:
            _print_plan_human(plan)
        return

    summary = build_episode_music(
        episode_dir=ep_abs,
        mode=args.mode,
        chapters_filter=args.chapters,
        concurrency=args.concurrency,
        stagger_s=args.stagger,
        profile=args.profile,
        port=args.port,
        force=args.force,
        schedule_path=args.schedule,
    )
    if args.json_output:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(
            f"Music build complete for {summary['episode']} ({summary['mode']}): "
            f"reused={summary['tracks_reused']}, generated={summary['tracks_generated']}, "
            f"beds={summary['beds_prepared']} -> {summary['manifest_path']}"
        )


if __name__ == "__main__":
    main()
