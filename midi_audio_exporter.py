import math
import os
import re
import struct
from datetime import datetime
import numpy as np
import soundfile as sf

import prompt_pack

NOTE_TO_PC = {
    "C": 0, "C#": 1, "DB": 1,
    "D": 2, "D#": 3, "EB": 3,
    "E": 4, "FB": 4,
    "F": 5, "F#": 6, "GB": 6,
    "G": 7, "G#": 8, "AB": 8,
    "A": 9, "A#": 10, "BB": 10,
    "B": 11, "CB": 11,
}

NOTE_NAMES_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_NAMES_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Exportable tempo window. The GUI slider, the MIDI tempo event, and the WAV
# render all use these two constants so the exported file always matches the
# tempo shown on screen.
MIN_BPM = 40.0
MAX_BPM = 240.0

# Default when a key string is empty/unparseable. Matches analyzer.py's
# "A Minor" fallback so both modules agree instead of C Major vs A Minor.
DEFAULT_PC = 9  # A
DEFAULT_IS_MINOR = True

_KEY_PARSE_RE = re.compile(r"^\s*([A-Ga-g][#b]?)\s*(.*)$")


def parse_key(key_str: str) -> tuple[int, bool]:
    """Parse a key string to (pitch_class, is_minor).

    Accepts spaced and compact forms: "A Minor", "Bb Major", "Eb Minor",
    "F#m", "Ebm", "Amin", "C maj", "Bb". Flats are enharmonically
    normalised to pitch classes (Bb -> A# = 10). Empty/unparseable
    input returns the shared A Minor default (9, True).
    """
    if not key_str:
        return DEFAULT_PC, DEFAULT_IS_MINOR
    m = _KEY_PARSE_RE.match(str(key_str).strip())
    if not m:
        return DEFAULT_PC, DEFAULT_IS_MINOR
    root_token = m.group(1).upper()
    if root_token not in NOTE_TO_PC:
        return DEFAULT_PC, DEFAULT_IS_MINOR
    rest = m.group(2).upper().replace(" ", "")
    if rest == "" or rest.startswith("MAJ"):
        is_minor = False
    elif rest == "M" or rest.startswith("MIN"):
        is_minor = True
    else:
        # Trailing junk ("Garbage", "A Minor Extra") is not a key.
        return DEFAULT_PC, DEFAULT_IS_MINOR
    return NOTE_TO_PC[root_token], is_minor


# Pitch classes whose key signatures are conventionally written with flats.
_FLAT_MAJOR_PCS = {5, 10, 3, 8, 1, 6, 11}   # F Bb Eb Ab Db Gb Cb
_FLAT_MINOR_PCS = {2, 7, 0, 5, 10, 3, 8}    # D G C F Bb Eb Ab


def uses_flats(key_str: str) -> bool:
    """True when this key should be spelled with flats.

    An explicit accidental in the input wins ("Bb Major"); otherwise the key
    signature decides, so D Minor yields "Bbmaj7" rather than "A#maj7".
    """
    text = str(key_str or "").lower()
    if "flat" in text:
        return True
    m = _KEY_PARSE_RE.match(text)
    if m and m.group(1).endswith("b"):
        return True
    pc, is_minor = parse_key(key_str)
    return pc in (_FLAT_MINOR_PCS if is_minor else _FLAT_MAJOR_PCS)


def _validate_bpm(bpm: float) -> float:
    try:
        val = float(bpm)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid BPM value: {bpm!r}") from exc
    if not math.isfinite(val) or val <= 0:
        raise ValueError(f"Invalid BPM value: {bpm!r} (must be a positive finite number)")
    return max(MIN_BPM, min(MAX_BPM, val))


def _validate_chords(chords: list[dict]) -> list[dict]:
    if not chords:
        raise ValueError("Cannot export an empty chord progression (no chords provided).")
    for ch in chords:
        if not isinstance(ch, dict) or not ch.get("midi_notes"):
            raise ValueError(f"Invalid chord entry (missing midi_notes): {ch!r}")
    return chords


def _chord_suffix(intervals: list[int]) -> str:
    """Name a seventh chord from its intervals (root, third, fifth, seventh).

    V7 in a major key and the bVII7 in a minor key are dominant sevenths
    (major third + minor seventh), not major sevenths.
    """
    third, seventh = intervals[1], intervals[3]
    if third == 3:
        return "m7"
    if seventh == 10:
        return "7"
    return "maj7"


def build_chord_progression(key_str: str, style: str = "sister") -> list[dict]:
    root_pc, is_minor = parse_key(key_str)

    if is_minor:
        degrees = [
            (0, [0, 3, 7, 10]),
            (8, [0, 4, 7, 11]),
            (3, [0, 4, 7, 11]),
            (10, [0, 4, 7, 10]),
        ]
    else:
        degrees = [
            (0, [0, 4, 7, 11]),
            (7, [0, 4, 7, 10]),
            (9, [0, 3, 7, 10]),
            (5, [0, 4, 7, 11]),
        ]

    if style == "contrast":
        degrees = [degrees[2], degrees[3], degrees[0], degrees[1]]
    elif style == "upbeat":
        degrees = [degrees[0], degrees[3], degrees[1], degrees[2]]

    names = NOTE_NAMES_FLAT if uses_flats(key_str) else NOTE_NAMES_SHARP
    chords = []
    for deg_offset, intervals in degrees:
        # Keep every chord root inside the same C3-B3 octave so the loop does
        # not lurch between registers; the old "> 64 then -12" check left some
        # roots an octave above their neighbours.
        chord_root = 48 + ((root_pc + deg_offset) % 12)
        midi_notes = [chord_root + iv for iv in intervals]
        chords.append({"name": f"{names[(root_pc + deg_offset) % 12]}{_chord_suffix(intervals)}", "midi_notes": midi_notes})

    return chords


def _vlq(value: int) -> bytes:
    val = max(0, int(value))
    out = bytearray([val & 0x7F])
    val >>= 7
    while val > 0:
        out.insert(0, (val & 0x7F) | 0x80)
        val >>= 7
    return bytes(out)


def export_progression_midi(chords: list[dict], bpm: float, out_mid_path: str, beats_per_chord: int = 4):
    chords = _validate_chords(chords)
    bpm = _validate_bpm(bpm)
    tpb = 480
    tempo_us = int(round(60_000_000 / bpm))
    events: list[tuple[int, bytes]] = []

    events.append((0, b"\xff\x51\x03" + struct.pack(">I", tempo_us)[1:]))

    cursor_tick = 0
    dur_ticks = beats_per_chord * tpb

    for ch in chords:
        for idx, note in enumerate(ch["midi_notes"]):
            n = max(24, min(108, int(note)))
            vel = 84 if idx == 0 else 72
            events.append((cursor_tick, bytes([0x90, n, vel])))
        for note in ch["midi_notes"]:
            n = max(24, min(108, int(note)))
            events.append((cursor_tick + dur_ticks, bytes([0x80, n, 0])))
        cursor_tick += dur_ticks

    events.sort(key=lambda x: x[0])

    track_data = bytearray()
    last_tick = 0
    for tick, msg in events:
        delta = max(0, tick - last_tick)
        track_data.extend(_vlq(delta))
        track_data.extend(msg)
        last_tick = tick

    track_data.extend(_vlq(0))
    track_data.extend(b"\xff\x2f\x00")

    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, tpb)
    track_chunk = b"MTrk" + struct.pack(">I", len(track_data)) + bytes(track_data)

    os.makedirs(os.path.dirname(os.path.abspath(out_mid_path)), exist_ok=True)
    with open(out_mid_path, "wb") as f:
        f.write(header + track_chunk)


def export_progression_preview_wav(chords: list[dict], bpm: float, out_wav_path: str, beats_per_chord: int = 4, sr: int = 44100):
    chords = _validate_chords(chords)
    bpm = _validate_bpm(bpm)
    sec_per_beat = 60.0 / bpm
    chord_sec = beats_per_chord * sec_per_beat
    total_samples = int(round(len(chords) * chord_sec * sr))
    stereo = np.zeros((total_samples, 2), dtype=np.float64)

    for idx, ch in enumerate(chords):
        start_idx = int(round(idx * chord_sec * sr))
        end_idx = min(total_samples, start_idx + int(round(chord_sec * sr)))
        n_samp = end_idx - start_idx
        if n_samp <= 0:
            continue

        t = np.arange(n_samp, dtype=np.float64) / sr
        att = min(n_samp, int(0.08 * sr))
        rel = min(n_samp, int(0.15 * sr))
        env = np.ones(n_samp, dtype=np.float64)
        if att > 0:
            env[:att] = np.linspace(0.0, 1.0, att)
        if rel > 0:
            env[-rel:] = np.linspace(1.0, 0.0, rel)

        pad_l = np.zeros(n_samp, dtype=np.float64)
        pad_r = np.zeros(n_samp, dtype=np.float64)
        for n_idx, midi_note in enumerate(ch["midi_notes"]):
            freq = 440.0 * (2.0 ** ((midi_note - 69) / 12.0))
            gain = 0.22 if n_idx == 0 else 0.14
            wave = 0.75 * np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(2 * np.pi * freq * 2.0 * t)
            pan = ((n_idx % 3) - 1) * 0.35
            pad_l += gain * wave * (1.0 - max(0.0, pan))
            pad_r += gain * wave * (1.0 + min(0.0, pan))

        stereo[start_idx:end_idx, 0] += pad_l * env
        stereo[start_idx:end_idx, 1] += pad_r * env

    peak = float(np.max(np.abs(stereo))) if stereo.size else 0.0
    if peak > 0.85:
        stereo = stereo * (0.85 / peak)

    os.makedirs(os.path.dirname(os.path.abspath(out_wav_path)), exist_ok=True)
    sf.write(out_wav_path, stereo.astype(np.float32), sr)


def export_session_pack(
    dna: dict,
    idea_key: str,
    full_blueprint_text: str,
    user_notes: str,
    out_dir: str,
) -> dict:
    prog = dna["progressions"][idea_key]
    bpm = _validate_bpm(prog["bpm"])
    chords = _validate_chords(prog["chords"])
    key_name = prog["key"]
    chord_str = " -> ".join(c["name"] for c in chords)

    idea_labels = {
        "idea_a": "Idea_A_Sister_Groove",
        "idea_b": "Idea_B_Contrast_Shift",
        "idea_c": "Idea_C_Upbeat_Crossover",
    }
    slug = idea_labels.get(idea_key, idea_key)
    bpm_tag = f"{int(round(bpm))}bpm"

    os.makedirs(out_dir, exist_ok=True)

    mid_path = os.path.join(out_dir, f"01_{slug}_Chords_{bpm_tag}.mid")
    wav_path = os.path.join(out_dir, f"02_{slug}_Pad_Sketch_{bpm_tag}.wav")
    md_path = os.path.join(out_dir, f"03_{slug}_Session_Sheet.md")
    txt_path = os.path.join(out_dir, f"04_{slug}_Full_Blueprint.txt")
    frendo_path = os.path.join(out_dir, f"05_{slug}_Frendo_Prompts.md")

    clobbered = [p for p in (mid_path, wav_path, md_path, txt_path, frendo_path) if os.path.exists(p)]

    export_progression_midi(chords, bpm, mid_path)
    export_progression_preview_wav(chords, bpm, wav_path)

    detected_tracks = dna.get("stems_detected") or [
        "Kick & Sub Anchor",
        "Percussion / Rimshot Groove",
        "Bass (MODO BASS 2 / Sub)",
        "Acoustic Guitar / Ukulele",
        "Warm Pad / Keys",
        "Lead Vocal",
        "Harmonies / Ad-Libs",
    ]
    tracks_md = "\n".join(f"- [ ] {t}" for t in detected_tracks)
    chord_rows = "\n".join(
        f"| Bar {i + 1} | **{c['name']}** | {', '.join(str(n) for n in c['midi_notes'])} |"
        for i, c in enumerate(chords)
    )

    session_md = f"""# SEEBAH DNA — Studio One Session Sheet
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}  
**Reference Source:** `{dna.get('filename', 'Unknown source')}`  
**Blueprint Direction:** `{slug.replace('_', ' ')}`

---

## 1. Studio One Setup Parameters
| Parameter | Value |
| :--- | :--- |
| **Target Tempo** | **{bpm} BPM** |
| **Target Key** | **{key_name}** (Reference Key: {dna.get('key', 'n/a')}) |
| **Time Signature** | 4/4 |
| **Groove Feel** | {dna.get('pocket_desc', 'n/a')} |
| **Chord Loop** | `{chord_str}` |
| **MIDI File** | `{os.path.basename(mid_path)}` |
| **Pad Sketch WAV** | `{os.path.basename(wav_path)}` |

---

## 2. 4-Bar Chord Progression Map
| Bar | Chord | MIDI Note Numbers |
| :--- | :--- | :--- |
{chord_rows}

---

## 3. Recommended Arrangement Map
| Section | Bars | Production Focus |
| :--- | :--- | :--- |
| **Intro** | 1–8 | Atmospheric pad swell + filtered guitar/ukulele motif |
| **Verse 1** | 9–24 | Sub-bass + syncopated rimshot pocket, intimate lead vocal |
| **Pre-Chorus** | 25–32 | Strip percussion back for 4 bars, build vocal tension |
| **Chorus / Hook** | 33–48 | Full sub-anchor, wide stereo harmonies, main counter-melody |
| **Verse 2** | 49–64 | Add shaker sixteenths and subtle percussive fills |
| **Bridge / Drop** | 65–72 | Half-time groove or stripped vocal-and-pad breakdown |
| **Final Chorus & Outro** | 73–96 | Full energy lift, ad-libs, fade on pad + acoustic motif |

---

## 4. Suggested Studio One Track Checklist
{tracks_md}

---

## 5. Producer Notes
> {user_notes.strip() if user_notes.strip() else 'Keep raw emotion, pocket, and warm low-end weight.'}
"""

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(session_md)

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(full_blueprint_text.strip() + "\n")

    frendo_text = prompt_pack.format_field_block(prompt_pack.build_idea_pack(dna, idea_key))
    with open(frendo_path, "w", encoding="utf-8") as f:
        f.write("# FRENDO — AI Music Prompt Pack\n\n" + frendo_text + "\n")

    return {
        "mid": mid_path,
        "wav": wav_path,
        "md": md_path,
        "txt": txt_path,
        "frendo": frendo_path,
        "overwritten": clobbered,
    }
