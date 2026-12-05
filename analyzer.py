import os
import numpy as np
import librosa
from studio_one_reader import read_studio_one_song
from midi_audio_exporter import build_chord_progression

KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def estimate_key(chroma_mean: np.ndarray) -> str:
    clean = np.nan_to_num(np.asarray(chroma_mean, dtype=np.float64), nan=0.0, posinf=0.0, neginf=0.0)
    if clean.shape[0] != 12 or float(np.std(clean)) < 1e-8:
        return "A Minor"

    best_corr = -2.0
    best_key = "A Minor"
    for i in range(12):
        maj_c = float(np.corrcoef(clean, np.roll(MAJOR_PROFILE, i))[0, 1])
        min_c = float(np.corrcoef(clean, np.roll(MINOR_PROFILE, i))[0, 1])
        if np.isfinite(maj_c) and maj_c > best_corr:
            best_corr = maj_c
            best_key = f"{KEY_NAMES[i]} Major"
        if np.isfinite(min_c) and min_c > best_corr:
            best_corr = min_c
            best_key = f"{KEY_NAMES[i]} Minor"
    return best_key


def get_related_keys(key_str: str) -> list[str]:
    parts = key_str.split()
    root = parts[0] if parts else "A"
    mode = parts[1] if len(parts) > 1 else "Minor"
    idx = KEY_NAMES.index(root) if root in KEY_NAMES else 9

    if mode.lower().startswith("maj"):
        return [
            KEY_NAMES[(idx - 3) % 12] + " Minor",
            KEY_NAMES[(idx + 7) % 12] + " Major",
            KEY_NAMES[(idx + 5) % 12] + " Major",
        ]
    return [
        KEY_NAMES[(idx + 3) % 12] + " Major",
        KEY_NAMES[(idx + 7) % 12] + " Minor",
        KEY_NAMES[(idx + 5) % 12] + " Minor",
    ]


def _find_nearby_audio_files(song_path: str) -> list[str]:
    supported_audio = (".wav", ".mp3", ".flac", ".aiff", ".ogg")
    parent_dir = os.path.dirname(os.path.abspath(song_path))
    candidates: list[str] = []

    for search_dir in (parent_dir, os.path.join(parent_dir, "Media")):
        if os.path.isdir(search_dir):
            for fname in sorted(os.listdir(search_dir)):
                full_p = os.path.join(search_dir, fname)
                if os.path.isfile(full_p) and fname.lower().endswith(supported_audio):
                    candidates.append(full_p)
    return candidates


def analyze_audio_file(filepath: str) -> dict:
    y, sr = librosa.load(filepath, sr=22050, mono=True)
    duration_sec = round(float(len(y)) / float(sr), 1) if len(y) > 0 else 0.0

    rms = float(np.sqrt(np.mean(y ** 2))) if len(y) > 0 else 0.0
    peak = float(np.max(np.abs(y))) if len(y) > 0 else 0.0
    is_silent = (len(y) == 0) or (rms < 1e-6) or (peak < 1e-6)

    if is_silent or duration_sec < 2.0:
        bpm = 104.0
        groove_syncopation = 1.0
        harmonic_ratio = 50.0
        percussive_ratio = 50.0
        detected_key = "A Minor"
        crest_db = 0.0
        approx_lufs = -70.0
        bands = {
            "Sub (20-90Hz)": 25.0,
            "Low-Mid Warmth (90-400Hz)": 25.0,
            "Mid/Vocal Presence (400Hz-4kHz)": 25.0,
            "Highs/Air (4kHz+)": 25.0,
        }
    else:
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        bpm_raw = float(np.atleast_1d(tempo)[0])
        bpm = bpm_raw if (np.isfinite(bpm_raw) and 40.0 <= bpm_raw <= 260.0) else 104.0

        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        onset_mean = float(np.mean(onset_env))
        groove_syncopation = float(np.std(onset_env) / onset_mean) if onset_mean > 1e-6 else 1.0

        y_harm, y_perc = librosa.effects.hpss(y)
        harm_energy = float(np.mean(y_harm ** 2))
        perc_energy = float(np.mean(y_perc ** 2))
        total_hp = harm_energy + perc_energy + 1e-12
        harmonic_ratio = round((harm_energy / total_hp) * 100, 1)
        percussive_ratio = round(100.0 - harmonic_ratio, 1)

        chroma = librosa.feature.chroma_cqt(y=y_harm, sr=sr)
        detected_key = estimate_key(np.mean(chroma, axis=1))

        crest_db = round(float(20.0 * np.log10(peak / max(rms, 1e-9))), 1)
        approx_lufs = round(float(20.0 * np.log10(max(rms, 1e-9)) - 0.691), 1)

        S = np.abs(librosa.stft(y)) ** 2
        freqs = librosa.fft_frequencies(sr=sr)
        total_spec = float(np.sum(S)) + 1e-12

        def band_pct(low, high):
            mask = (freqs >= low) & (freqs < high)
            return round(float(np.sum(S[mask, :])) / total_spec * 100.0, 1)

        bands = {
            "Sub (20-90Hz)": band_pct(20, 90),
            "Low-Mid Warmth (90-400Hz)": band_pct(90, 400),
            "Mid/Vocal Presence (400Hz-4kHz)": band_pct(400, 4000),
            "Highs/Air (4kHz+)": band_pct(4000, 11025),
        }

    if bpm < 88:
        tempo_feel = "Laid-back / Half-time / Ballad or Chill Dub"
    elif bpm <= 112:
        tempo_feel = "Mid-tempo Pocket (Afrobeats / Afro-Soul / Island Reggae Groove)"
    elif bpm <= 128:
        tempo_feel = "Upbeat Dance / Afro-House / Tropical House Bounce"
    else:
        tempo_feel = "High-Energy / Driving EDM / Synthwave / Uptempo"

    if groove_syncopation > 1.45:
        pocket_desc = "Highly Syncopated / Bouncy Off-Beat Groove"
    elif groove_syncopation > 1.15:
        pocket_desc = "Balanced Rhythmic Swing with Clear Transient Pocket"
    else:
        pocket_desc = "Steady, Straight-Ahead Pulse / Smooth Sustained Flow"

    rel_keys = get_related_keys(detected_key)
    chords_a = build_chord_progression(rel_keys[0], "sister")
    chords_b = build_chord_progression(rel_keys[1], "contrast")
    chords_c = build_chord_progression(rel_keys[2], "upbeat")

    return {
        "filename": os.path.basename(filepath),
        "duration_sec": duration_sec,
        "bpm": round(bpm, 1),
        "key": detected_key,
        "related_keys": rel_keys,
        "tempo_feel": tempo_feel,
        "pocket_desc": pocket_desc,
        "syncopation_index": round(groove_syncopation, 2),
        "harmonic_pct": harmonic_ratio,
        "percussive_pct": percussive_ratio,
        "crest_db": crest_db,
        "approx_lufs": approx_lufs,
        "bands": bands,
        "progressions": {
            "idea_a": {"bpm": round(bpm + 2, 1), "key": rel_keys[0], "chords": chords_a},
            "idea_b": {"bpm": round(max(72.0, bpm - 6), 1), "key": rel_keys[1], "chords": chords_b},
            "idea_c": {"bpm": round(bpm + 6, 1), "key": rel_keys[2], "chords": chords_c},
        },
    }


def analyze_target(path: str) -> dict:
    """Analyzes a single audio file, a Studio One .song/.dawproject file, or a folder of stems."""
    ext = os.path.splitext(path)[1].lower()
    if os.path.isfile(path) and ext in (".song", ".dawproject"):
        s1_meta = read_studio_one_song(path)
        nearby_audio = _find_nearby_audio_files(path)

        if nearby_audio:
            base = analyze_audio_file(nearby_audio[0])
            base["filename"] = f"{os.path.basename(path)} + {os.path.basename(nearby_audio[0])}"
        else:
            bpm_val = s1_meta["bpm"] if s1_meta["bpm"] else 104.0
            key_val = s1_meta["key_hint"] if s1_meta["key_hint"] else "A Minor"
            rel_keys = get_related_keys(key_val)
            base = {
                "filename": os.path.basename(path),
                "duration_sec": 0.0,
                "bpm": bpm_val,
                "key": key_val,
                "related_keys": rel_keys,
                "tempo_feel": "Studio One Session Metadata Profile",
                "pocket_desc": "Session Tempo / Track Structure Profile",
                "syncopation_index": 1.25,
                "harmonic_pct": 55.0,
                "percussive_pct": 45.0,
                "crest_db": 10.0,
                "approx_lufs": -14.0,
                "bands": {
                    "Sub (20-90Hz)": 28.0,
                    "Low-Mid Warmth (90-400Hz)": 26.0,
                    "Mid/Vocal Presence (400Hz-4kHz)": 32.0,
                    "Highs/Air (4kHz+)": 14.0,
                },
                "progressions": {
                    "idea_a": {"bpm": round(bpm_val + 2, 1), "key": rel_keys[0], "chords": build_chord_progression(rel_keys[0], "sister")},
                    "idea_b": {"bpm": round(max(72.0, bpm_val - 6), 1), "key": rel_keys[1], "chords": build_chord_progression(rel_keys[1], "contrast")},
                    "idea_c": {"bpm": round(bpm_val + 6, 1), "key": rel_keys[2], "chords": build_chord_progression(rel_keys[2], "upbeat")},
                },
            }

        if s1_meta["bpm"]:
            base["bpm"] = s1_meta["bpm"]
        base["mode"] = "Studio One .song Session"
        base["stems_detected"] = s1_meta["tracks"]
        base["studio_one_meta"] = s1_meta
        return base

    if os.path.isfile(path):
        data = analyze_audio_file(path)
        data["mode"] = "Single Track / Master"
        data["stems_detected"] = []
        data["studio_one_meta"] = None
        return data

    supported = (".wav", ".mp3", ".flac", ".aiff", ".ogg")
    files = [
        os.path.join(path, f)
        for f in sorted(os.listdir(path))
        if f.lower().endswith(supported)
    ]
    if not files:
        raise ValueError("No WAV, MP3, FLAC, AIFF, or Studio One .song files found.")

    stem_results = [analyze_audio_file(f) for f in files]
    avg_bpm = round(float(np.mean([s["bpm"] for s in stem_results])), 1)
    most_harmonic = max(stem_results, key=lambda x: x["harmonic_pct"])
    avg_crest = round(float(np.mean([s["crest_db"] for s in stem_results])), 1)
    avg_harm = round(float(np.mean([s["harmonic_pct"] for s in stem_results])), 1)

    return {
        "filename": os.path.basename(path) + f" ({len(files)} stems)",
        "mode": "Multi-Stem Project Folder",
        "duration_sec": max(s["duration_sec"] for s in stem_results),
        "bpm": avg_bpm,
        "key": most_harmonic["key"],
        "related_keys": most_harmonic["related_keys"],
        "tempo_feel": most_harmonic["tempo_feel"],
        "pocket_desc": most_harmonic["pocket_desc"],
        "syncopation_index": round(float(np.mean([s["syncopation_index"] for s in stem_results])), 2),
        "harmonic_pct": avg_harm,
        "percussive_pct": round(100.0 - avg_harm, 1),
        "crest_db": avg_crest,
        "approx_lufs": most_harmonic["approx_lufs"],
        "bands": most_harmonic["bands"],
        "progressions": most_harmonic["progressions"],
        "stems_detected": [s["filename"] for s in stem_results],
        "studio_one_meta": None,
    }


def generate_offline_ideas(dna: dict, user_notes: str = "") -> str:
    bpm = dna["bpm"]
    key = dna["key"]
    rel_keys = dna["related_keys"]
    sub = dna["bands"]["Sub (20-90Hz)"]
    harm = dna["harmonic_pct"]
    prog_a = dna["progressions"]["idea_a"]
    prog_b = dna["progressions"]["idea_b"]
    prog_c = dna["progressions"]["idea_c"]

    chords_a_str = " -> ".join(c["name"] for c in prog_a["chords"])
    chords_b_str = " -> ".join(c["name"] for c in prog_b["chords"])
    chords_c_str = " -> ".join(c["name"] for c in prog_c["chords"])

    s1_line = ""
    if dna.get("studio_one_meta"):
        s1 = dna["studio_one_meta"]
        tracks_preview = ", ".join(s1["tracks"][:10]) if s1["tracks"] else "None detected in XML"
        s1_line = (
            f"• Studio One Session: {s1['song_file']} | Sample Rate: {s1['sample_rate'] or 'N/A'} Hz "
            f"| Time Sig: {s1['time_signature'] or '4/4'}\n"
            f"• Detected Tracks/Layers: {tracks_preview}\n"
        )

    sub_advice = (
        "Sub-bass weight is strong—keep that low-end anchor and carve 250–350 Hz slightly on pads for vocal/kick clarity."
        if sub > 35
        else "Mix is clean and midrange-forward—add a warm sustained sub-bass line under the next chorus for extra weight."
    )

    balance_advice = (
        "Melody/harmony-led mix—open the next track with a bare percussive drum-and-bass groove for 16 bars before chords enter."
        if harm >= 55
        else "Groove/drum-led mix—open the next track with a warm acoustic/ukulele or electric-piano motif before drums drop."
    )

    notes_line = f'\nProducer Focus Note: "{user_notes.strip()}"\n' if user_notes.strip() else ""

    return f"""====================================================================
SEEBAH DNA — CREATIVE PRODUCTION BLUEPRINT
Source Analyzed: {dna['filename']}
====================================================================
{notes_line}
1. SONIC & SESSION DNA
• Tempo & Groove: {bpm} BPM — {dna['tempo_feel']}
• Rhythmic Pocket: {dna['pocket_desc']} (Syncopation Index: {dna['syncopation_index']})
• Key Center: {key} (Next-Song Keys: {', '.join(rel_keys)})
• Mix Balance: {dna['harmonic_pct']}% Harmonic / {dna['percussive_pct']}% Percussive | Crest Factor: {dna['crest_db']} dB
{s1_line}• Mix Insight: {sub_advice}
• Arrangement Insight: {balance_advice}

--------------------------------------------------------------------
2. THREE NEW SONG DIRECTIONS + CHORD PROGRESSIONS
--------------------------------------------------------------------

IDEA A: "THE SISTER GROOVE" (Same Pocket, Fresh Key & Hook)
• Target Tempo & Key: {prog_a['bpm']} BPM in {prog_a['key']}
• Chord Progression: {chords_a_str}
• Rhythmic Twist: Keep the rhythmic pocket and add syncopated island/Afro rimshot accents and shaker sixteenths on hooks.
• Structure: Intro (8 bars) -> Verse 1 (sub + rimshot) -> Pre-Chorus (pad lift) -> Chorus (full sub + harmonies).

IDEA B: "THE CONTRAST SHIFT" (Deeper Emotion & Space)
• Target Tempo & Key: {prog_b['bpm']} BPM in {prog_b['key']}
• Chord Progression: {chords_b_str}
• Rhythmic Twist: Half-time verse feel with spacious kick placement, opening into a lush rolling hook.

IDEA C: "THE UPBEAT CROSSOVER" (Radio / Lift Energy)
• Target Tempo & Key: {prog_c['bpm']} BPM in {prog_c['key']}
• Chord Progression: {chords_c_str}
• Rhythmic Twist: Four-on-the-floor pulse paired with syncopated vocal/melodic phrasing and bright plucks.

--------------------------------------------------------------------
3. READY-TO-PASTE SUNO / SKETCH PROMPT
--------------------------------------------------------------------
"{prog_a['bpm']} BPM, {prog_a['key']}, chords {chords_a_str}, warm Afro-Soul and island groove, deep sub-bass, syncopated percussion, warm pads and acoustic/guitar layers, emotional vocals, raw groove"
"""
