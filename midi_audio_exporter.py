import os
import struct
from datetime import datetime
import numpy as np
import soundfile as sf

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


def parse_key(key_str: str) -> tuple[int, bool]:
    parts = key_str.strip().upper().split()
    root_token = parts[0] if parts else "C"
    is_minor = any("MIN" in p for p in parts[1:])
    pc = NOTE_TO_PC.get(root_token, 0)
    return pc, is_minor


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

    chords = []
    base_midi = 48 + root_pc
    for deg_offset, intervals in degrees:
        chord_root = base_midi + deg_offset
        if chord_root > 64:
            chord_root -= 12
        midi_notes = [chord_root + iv for iv in intervals]
        chord_label = f"{NOTE_NAMES_SHARP[(root_pc + deg_offset) % 12]}{'m7' if intervals[1] == 3 else 'maj7'}"
        chords.append({"name": chord_label, "midi_notes": midi_notes})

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
    tpb = 480
    tempo_us = int(round(60_000_000 / max(40.0, min(240.0, bpm))))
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
    sec_per_beat = 60.0 / max(40.0, min(240.0, bpm))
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

    peak = np.max(np.abs(stereo))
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
    bpm = prog["bpm"]
    key_name = prog["key"]
    chords = prog["chords"]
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
**Reference Source:** `{dna['filename']}`  
**Blueprint Direction:** `{slug.replace('_', ' ')}`

---

## 1. Studio One Setup Parameters
| Parameter | Value |
| :--- | :--- |
| **Target Tempo** | **{bpm} BPM** |
| **Target Key** | **{key_name}** (Reference Key: {dna['key']}) |
| **Time Signature** | 4/4 |
| **Groove Feel** | {dna['pocket_desc']} |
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

    return {
        "mid": mid_path,
        "wav": wav_path,
        "md": md_path,
        "txt": txt_path,
    }
