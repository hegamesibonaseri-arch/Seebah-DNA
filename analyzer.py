import os
import numpy as np
import librosa
from studio_one_reader import read_studio_one_song
from midi_audio_exporter import build_chord_progression, parse_key, uses_flats

KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
KEY_NAMES_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Single source of truth for these constants (uses fixed pitch classes, not names).
SUPPORTED_AUDIO_EXTS = (".wav", ".mp3", ".flac", ".aiff", ".ogg")
DAW_PROJECT_EXTS = (".song", ".dawproject")
FALLBACK_BPM = 104.0
FALLBACK_KEY = "A Minor"
MIN_ANALYZABLE_DURATION_SEC = 2.0
# Tempo/key/mix metrics do not change meaningfully past this point, and loading a
# 3-hour file would exhaust RAM. Analysis uses the first N seconds instead.
MAX_ANALYSIS_SECONDS = 180.0

MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def estimate_key(chroma_mean: np.ndarray) -> str:
    """Estimate the key from a 12-bin chroma profile.

    Returns the shared A Minor fallback when the profile is the wrong shape or
    has no usable energy. Ties are broken in favour of Minor, matching the
    documented default rather than the Major-first iteration order.
    """
    clean = np.nan_to_num(np.asarray(chroma_mean, dtype=np.float64), nan=0.0, posinf=0.0, neginf=0.0)
    if clean.ndim != 1 or clean.shape[0] != 12 or float(np.std(clean)) < 1e-8:
        return FALLBACK_KEY

    best_corr = -2.0
    best_key = FALLBACK_KEY
    for i in range(12):
        maj_c = float(np.corrcoef(clean, np.roll(MAJOR_PROFILE, i))[0, 1])
        min_c = float(np.corrcoef(clean, np.roll(MINOR_PROFILE, i))[0, 1])
        # Check Minor first so an exact tie resolves to Minor (>= wins the tie).
        if np.isfinite(min_c) and min_c >= best_corr:
            best_corr = min_c
            best_key = f"{KEY_NAMES[i]} Minor"
        if np.isfinite(maj_c) and maj_c > best_corr:
            best_corr = maj_c
            best_key = f"{KEY_NAMES[i]} Major"
    return best_key


def get_related_keys(key_str: str) -> list[str]:
    """Return three sibling keys for a key string.

    Accepts flat spellings ("Bb Major", "Ebm") by going through the shared
    parse_key() in midi_audio_exporter, so relatives always agree with the
    chords that build_chord_progression() produces for the same key. Names use
    the key's own spelling, so "Bb Major" yields "G Minor, F Major, Eb Major"
    and "D Minor" yields "F Major, A Minor, C Minor" rather than enharmonic sharps.
    """
    idx, is_minor = parse_key(key_str)
    names = KEY_NAMES_FLAT if uses_flats(key_str) else KEY_NAMES

    if is_minor:
        degrees = [(idx + 3, "Major"), (idx + 7, "Minor"), (idx + 5, "Minor")]
    else:
        degrees = [(idx - 3, "Minor"), (idx + 7, "Major"), (idx + 5, "Major")]
    return [f"{names[pc % 12]} {mode}" for pc, mode in degrees]


def _find_nearby_audio_files(song_path: str) -> list[str]:
    """Return candidate audio files next to a DAW project, best match first.

    Ranks filenames that look like a bounce/mixdown above arbitrary stems so a
    click track or a single stem is not analysed as the master.
    """
    parent_dir = os.path.dirname(os.path.abspath(song_path))
    project_stem = os.path.splitext(os.path.basename(song_path))[0].lower()
    candidates: list[str] = []

    for search_dir in (parent_dir, os.path.join(parent_dir, "Media")):
        if os.path.isdir(search_dir):
            for fname in sorted(os.listdir(search_dir)):
                full_p = os.path.join(search_dir, fname)
                if os.path.isfile(full_p) and fname.lower().endswith(SUPPORTED_AUDIO_EXTS):
                    candidates.append(full_p)

    bounce_tokens = ("master", "mixdown", "bounce", "final", "mix")

    def rank(path: str) -> tuple:
        name = os.path.splitext(os.path.basename(path))[0].lower()
        is_bounce = any(tok in name for tok in bounce_tokens)
        matches_project = bool(project_stem) and project_stem in name
        is_click = "click" in name or "count" in name or "countin" in name
        return (not is_bounce, is_click, not matches_project, name)

    return sorted(candidates, key=rank)


def _key_is_unreliable(chroma: np.ndarray) -> bool:
    """True when the chroma profile carries no usable tonal information."""
    try:
        profile = np.mean(np.asarray(chroma, dtype=np.float64), axis=1)
    except (ValueError, TypeError):
        return True
    profile = np.nan_to_num(profile, nan=0.0, posinf=0.0, neginf=0.0)
    return profile.ndim != 1 or profile.shape[0] != 12 or float(np.std(profile)) < 1e-8


def analyze_audio_file(filepath: str) -> dict:
    """Analyze one audio file.

    Only the first MAX_ANALYSIS_SECONDS are loaded (noted in analysis_notes).
    "approx_lufs" is an RMS-based level estimate in dBFS, not a true BS.1770
    LUFS measurement; the UI labels it as such.

    Short or silent files no longer masquerade as a real analysis: the returned
    dict carries is_fallback=True plus human-readable fallback_reasons, and the
    CLI/GUI surface those so a fabricated 104 BPM / A Minor is never mistaken
    for a measurement.
    """
    analysis_notes: list[str] = []
    y, sr = librosa.load(filepath, sr=22050, mono=True, duration=MAX_ANALYSIS_SECONDS)
    duration_sec = round(float(len(y)) / float(sr), 1) if len(y) > 0 else 0.0
    if duration_sec >= MAX_ANALYSIS_SECONDS - 0.1:
        analysis_notes.append(
            f"Only the first {MAX_ANALYSIS_SECONDS:.0f}s were analyzed (tempo/key are stable over longer files)."
        )

    rms = float(np.sqrt(np.mean(y ** 2))) if len(y) > 0 else 0.0
    peak = float(np.max(np.abs(y))) if len(y) > 0 else 0.0
    is_silent = (len(y) == 0) or (rms < 1e-6) or (peak < 1e-6)

    fallback_reasons: list[str] = []
    if is_silent:
        fallback_reasons.append("Audio is silent or empty; using generic reference values.")
    elif duration_sec < MIN_ANALYZABLE_DURATION_SEC:
        fallback_reasons.append(
            f"Audio is only {duration_sec}s (< {MIN_ANALYZABLE_DURATION_SEC:.0f}s); "
            "too short for reliable tempo/key detection, using generic reference values."
        )

    if is_silent or duration_sec < MIN_ANALYZABLE_DURATION_SEC:
        bpm = FALLBACK_BPM
        groove_syncopation = 1.0
        harmonic_ratio = 50.0
        percussive_ratio = 50.0
        detected_key = FALLBACK_KEY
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
        if np.isfinite(bpm_raw) and 40.0 <= bpm_raw <= 260.0:
            bpm = bpm_raw
        else:
            bpm = FALLBACK_BPM
            fallback_reasons.append(
                f"Tempo detection was unreliable (raw value {bpm_raw:.2f}); using {FALLBACK_BPM:.0f} BPM."
            )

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
        if detected_key == FALLBACK_KEY and _key_is_unreliable(chroma):
            fallback_reasons.append(
                "Chroma profile was flat/unusable; key reported as the generic A Minor reference."
            )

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
        "is_fallback": bool(fallback_reasons),
        "fallback_reasons": fallback_reasons,
        "analysis_notes": analysis_notes,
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
    """Analyzes a single audio file, a Studio One .song/.dawproject file, or a folder of stems.

    Raises ValueError with an actionable message (instead of leaking
    EOFError/NotADirectoryError) when the path or its contents are unusable.
    """
    if not path:
        raise ValueError("No file or folder selected.")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Path does not exist: {path}")

    if os.path.isfile(path):
        ext = os.path.splitext(path)[1].lower()
        if ext in DAW_PROJECT_EXTS:
            return _analyze_daw_project(path)
        if ext in SUPPORTED_AUDIO_EXTS:
            data = analyze_audio_file(path)
            data["mode"] = "Single Track / Master"
            data["stems_detected"] = []
            data["studio_one_meta"] = None
            return data
        raise ValueError(
            f"Unsupported file type '{ext or os.path.basename(path)}'. "
            f"Supported: {', '.join(SUPPORTED_AUDIO_EXTS + DAW_PROJECT_EXTS)}."
        )

    audio_files: list[str] = []
    project_files: list[str] = []
    for root, _dirs, files in os.walk(path):
        for fname in sorted(files):
            full_p = os.path.join(root, fname)
            lower = fname.lower()
            if lower.endswith(SUPPORTED_AUDIO_EXTS):
                audio_files.append(full_p)
            elif lower.endswith(DAW_PROJECT_EXTS):
                project_files.append(full_p)

    if not audio_files and not project_files:
        raise ValueError(
            f"No supported files found in '{os.path.basename(path) or path}' "
            f"(searched subfolders). Supported: {', '.join(SUPPORTED_AUDIO_EXTS + DAW_PROJECT_EXTS)}."
        )
    if not audio_files:
        if len(project_files) == 1:
            return _analyze_daw_project(project_files[0])
        raise ValueError(
            f"Folder contains {len(project_files)} Studio One projects but no audio stems; "
            "select a single .song/.dawproject file instead."
        )

    stem_results: list[dict] = []
    failures: list[str] = []
    for f in audio_files:
        try:
            stem_results.append(analyze_audio_file(f))
        except Exception as exc:  # one corrupt stem must not abort the folder
            failures.append(f"{os.path.basename(f)} ({type(exc).__name__}: {exc})")

    if not stem_results:
        raise ValueError(
            "None of the audio files could be analyzed:\n  - " + "\n  - ".join(failures)
        )

    avg_bpm = round(float(np.mean([s["bpm"] for s in stem_results])), 1)
    most_harmonic = max(stem_results, key=lambda x: x["harmonic_pct"])
    avg_crest = round(float(np.mean([s["crest_db"] for s in stem_results])), 1)
    avg_harm = round(float(np.mean([s["harmonic_pct"] for s in stem_results])), 1)
    fallback_reasons = [
        f"{s['filename']}: {reason}" for s in stem_results for reason in s.get("fallback_reasons", [])
    ]
    fallback_reasons.extend(f"Skipped unreadable file: {f}" for f in failures)

    return {
        "filename": os.path.basename(path) + f" ({len(stem_results)} stems)",
        "mode": "Multi-Stem Project Folder",
        "duration_sec": max(s["duration_sec"] for s in stem_results),
        "is_fallback": bool(fallback_reasons),
        "fallback_reasons": fallback_reasons,
        "analysis_notes": [n for s in stem_results for n in s.get("analysis_notes", [])],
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


def build_all_progressions(bpm: float, rel_keys: list[str]) -> dict:
    """Build the three idea progressions for a tempo and three related keys."""
    return {
        "idea_a": {"bpm": round(bpm + 2, 1), "key": rel_keys[0], "chords": build_chord_progression(rel_keys[0], "sister")},
        "idea_b": {"bpm": round(max(72.0, bpm - 6), 1), "key": rel_keys[1], "chords": build_chord_progression(rel_keys[1], "contrast")},
        "idea_c": {"bpm": round(bpm + 6, 1), "key": rel_keys[2], "chords": build_chord_progression(rel_keys[2], "upbeat")},
    }


def _session_profile(bpm_val: float, key_val: str) -> dict:
    """Placeholder DNA for a project file with no audio available.

    Marked is_fallback so callers can tell this apart from a measured result:
    only tempo/key come from the session file, every mix metric is generic.
    """
    rel_keys = get_related_keys(key_val)
    return {
        "duration_sec": 0.0,
        "is_fallback": True,
        "fallback_reasons": [
            "No audio found next to the project file; mix metrics (bands, crest, balance) "
            "are generic reference values, only tempo/key come from the session metadata."
        ],
        "analysis_notes": [],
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
        "progressions": build_all_progressions(bpm_val, rel_keys),
    }


def _analyze_daw_project(path: str) -> dict:
    """Analyze a Studio One .song/.dawproject file, using nearby audio when present."""
    s1_meta = read_studio_one_song(path)
    nearby_audio = _find_nearby_audio_files(path)
    session_bpm = s1_meta.get("bpm")

    if nearby_audio:
        base = analyze_audio_file(nearby_audio[0])
        base["filename"] = f"{os.path.basename(path)} + {os.path.basename(nearby_audio[0])}"
        if session_bpm:
            # Session tempo is authoritative; rebuild the ideas on that tempo so
            # the displayed BPM and the exported MIDI/WAV agree.
            base["bpm"] = session_bpm
            base["progressions"] = build_all_progressions(session_bpm, base["related_keys"])
        else:
            base.setdefault("fallback_reasons", []).append(
                "No tempo found in the project file; tempo came from the nearby audio only."
            )
            base["is_fallback"] = True
    else:
        bpm_val = session_bpm if session_bpm else FALLBACK_BPM
        key_val = s1_meta.get("key_hint") or FALLBACK_KEY
        base = _session_profile(bpm_val, key_val)
        base["filename"] = os.path.basename(path)
        if not session_bpm:
            base["fallback_reasons"].append(
                f"No tempo in the project file; using {FALLBACK_BPM:.0f} BPM reference."
            )
        if not s1_meta.get("key_hint"):
            base["fallback_reasons"].append(f"No key in the project file; using {FALLBACK_KEY} reference.")
        if s1_meta.get("raw_notes"):
            base["fallback_reasons"].extend(s1_meta["raw_notes"])

    base["mode"] = "Studio One .song Session"
    base["stems_detected"] = s1_meta["tracks"]
    base["studio_one_meta"] = s1_meta
    base["key"] = str(base["key"])
    return base

def _safe_progressions(dna: dict) -> dict:
    """Return a complete idea_a/idea_b/idea_c map, rebuilding anything missing.

    Keeps generate_offline_ideas() usable with partial DNA dicts (mockups, old
    saved sessions, or a caller that only knows tempo and key) instead of
    raising KeyError.
    """
    bpm = float(dna.get("bpm") or FALLBACK_BPM)
    rel_keys = dna.get("related_keys") or get_related_keys(dna.get("key") or FALLBACK_KEY)
    defaults = build_all_progressions(bpm, rel_keys)
    given = dna.get("progressions") or {}
    merged = {}
    for idea_key, default in defaults.items():
        candidate = given.get(idea_key) or {}
        merged[idea_key] = {
            "bpm": candidate.get("bpm", default["bpm"]),
            "key": candidate.get("key", default["key"]),
            "chords": candidate.get("chords") or default["chords"],
        }
    return merged


def generate_offline_ideas(dna: dict, user_notes: str = "") -> str:
    bpm = dna.get("bpm") or FALLBACK_BPM
    key = dna.get("key") or FALLBACK_KEY
    rel_keys = dna.get("related_keys") or get_related_keys(key)
    sub = (dna.get("bands") or {}).get("Sub (20-90Hz)", 0.0)
    harm = dna.get("harmonic_pct", 50.0)
    progressions = _safe_progressions(dna)
    prog_a = progressions["idea_a"]
    prog_b = progressions["idea_b"]
    prog_c = progressions["idea_c"]

    chords_a_str = " -> ".join(c["name"] for c in prog_a["chords"])
    chords_b_str = " -> ".join(c["name"] for c in prog_b["chords"])
    chords_c_str = " -> ".join(c["name"] for c in prog_c["chords"])

    s1_line = ""
    if dna.get("studio_one_meta"):
        s1 = dna["studio_one_meta"]
        s1_tracks = s1.get("tracks") or []
        tracks_preview = ", ".join(s1_tracks[:10]) if s1_tracks else "None detected in XML"
        s1_line = (
            f"• Studio One Session: {s1.get('song_file', 'project')} | Sample Rate: {s1.get('sample_rate') or 'N/A'} Hz "
            f"| Time Sig: {s1.get('time_signature') or '4/4'}\n"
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
Source Analyzed: {dna.get('filename', 'Unknown source')}
====================================================================
{notes_line}
1. SONIC & SESSION DNA
• Tempo & Groove: {bpm} BPM — {dna.get('tempo_feel', 'n/a')}
• Rhythmic Pocket: {dna.get('pocket_desc', 'n/a')} (Syncopation Index: {dna.get('syncopation_index', 'n/a')})
• Key Center: {key} (Next-Song Keys: {', '.join(rel_keys)})
• Mix Balance: {harm}% Harmonic / {dna.get('percussive_pct', 50.0)}% Percussive | Crest Factor: {dna.get('crest_db', 'n/a')} dB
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
