"""Frendo — deterministic, paste-ready prompt packs for AI music tools.

Frendo turns the measured DNA into the four fields those tools actually read:
Style, Exclude, Title and a lyrics/structure skeleton. It generates *text only*:
it never calls a music service, never uploads audio, and never names an artist,
band, singer or the reference track (see prompt_safety.py).

Style prompts are deterministic for a given DNA so the test suite can assert on
them, and they are ordered genre-first because later tags lose influence.
"""

import prompt_safety as safety

# Field budgets. Limits are the platforms' hard caps; the target is the
# 8-15 tag / 150-300 character band where style prompts work best.
STYLE_HARD_LIMIT = 1000
STYLE_TARGET_CHARS = 300
EXCLUDE_HARD_LIMIT = 1000
LYRICS_HARD_LIMIT = 5000
TITLE_HARD_LIMIT = 100

FIELDS = ("style", "exclude", "title", "lyrics")

DISCLAIMER = (
    "Frendo formats plain-text prompts for AI music tools. It does not generate, "
    "upload or host audio, and it is not affiliated with, endorsed by or sponsored by any "
    "music platform. Rights to anything you generate depend on your own plan and that "
    "platform's terms. Prompts describe genre, instrumentation and mood only — never a "
    "named artist or an existing recording."
)

# Genre vocabulary keyed on the analyzer's tempo_feel wording. Ordered: the
# first two matches become the leading (highest-influence) style descriptors.
_GENRE_BY_FEEL = (
    ("afro-soul", ("afro-soul",)),
    ("island reggae-pop", ("island reggae",)),
    ("afrobeats", ("afrobeats",)),
    ("afro-house", ("afro-house",)),
    ("tropical house", ("tropical house",)),
    ("synthwave", ("synthwave",)),
    ("uptempo dance", ("dance",)),
    ("soul-pop", ("ballad", "chill", "laid-back")),
)

# Stem-name keywords -> instrumentation descriptors. Only these controlled
# descriptors are emitted; raw stem filenames never reach a prompt.
_STEM_KEYWORDS = (
    (("kick", "drum", "perc", "rim", "shaker", "conga", "bongo", "hat"), "live percussion"),
    (("guitar", "uke", "strum"), "acoustic guitar"),
    (("pad", "key", "piano", "rhodes", "wurli", "organ"), "electric piano"),
    (("pluck", "synth", "arp", "stab"), "bright plucks"),
    (("string", "violin", "cello"), "soft strings"),
    (("horn", "brass", "sax", "trumpet"), "warm horn stabs"),
)

# Mood descriptors per idea (non-vocal; vocals are added separately so an
# instrumental track never gets singer tags).
_IDEA_MOOD = {
    "idea_a": ("wide harmonies", "analog warmth"),
    "idea_b": ("sparse arrangement", "deep reverb"),
    "idea_c": ("driving groove", "festival energy"),
}

_IDEA_VOCAL = {
    "idea_a": "intimate lead vocal",
    "idea_b": "airy falsetto lead",
    "idea_c": "bright pop lead",
}

_IDEA_TITLE = {
    "idea_a": "Island Sister Groove",
    "idea_b": "Contrast Shift",
    "idea_c": "Upbeat Crossover",
}

_IDEA_SECTIONS = {
    "idea_a": (
        "[Intro | Sparse | Guitar Only]",
        "[Verse 1 | Intimate | Close Mic]",
        "[Pre-Chorus | Build | Shaker 16ths]",
        "[Chorus | Anthemic | Full Band | Wide Harmonies]",
        "[Verse 2 | Add Percussion]",
        "[Bridge | Half-Time | Strip Back]",
        "[Final Chorus | Double Vocals]",
        "[Outro | Fade | Guitar Motif]",
    ),
    "idea_b": (
        "[Intro | Ambient Pad]",
        "[Verse 1 | Airy | Sparse]",
        "[Pre-Chorus | Rising Pad]",
        "[Chorus | Wide | Lush Harmonies]",
        "[Bridge | Half-Time | Deep Reverb]",
        "[Final Chorus | Full]",
        "[Outro | Sustain]",
    ),
    "idea_c": (
        "[Intro | Bright Pluck Riff]",
        "[Verse 1 | Driving]",
        "[Pre-Chorus | Build | Four-on-Floor]",
        "[Chorus | Festival | Full Band]",
        "[Verse 2 | Add Synth Stabs]",
        "[Bridge | Breakdown | Handclaps]",
        "[Final Chorus | Double Energy]",
        "[Outro | Fade]",
    ),
}

_INSTRUMENTAL_SECTIONS = (
    "[Intro | Instrumental]",
    "[Theme A | Instrumental]",
    "[Theme A Variation | Instrumental]",
    "[Bridge | Instrumental | Strip Back]",
    "[Theme B | Instrumental]",
    "[Outro | Instrumental | Fade]",
)

_INSTRUMENTAL_EXCLUDES = ("vocals", "singing", "vocal chops", "choir")


def _tempo_word(bpm: float) -> str:
    if bpm < 88:
        return "downtempo"
    if bpm <= 112:
        return "mid-tempo"
    if bpm <= 128:
        return "uptempo"
    return "high-energy"


def _genres(dna: dict) -> list[str]:
    feel = str(dna.get("tempo_feel", "")).lower()
    genres = [genre for genre, keys in _GENRE_BY_FEEL if any(k in feel for k in keys)]
    return genres[:2] or ["afro-soul", "soul-pop"]


def _instrumentation(dna: dict) -> list[str]:
    stems = " ".join(str(s).lower() for s in (dna.get("stems_detected") or []))
    found: list[str] = []
    for keywords, descriptor in _STEM_KEYWORDS:
        if any(k in stems for k in keywords) and descriptor not in found:
            found.append(descriptor)
    if not found:
        found = ["warm sub-bass", "electric piano", "live percussion"]
    # Cap instrumentation so the style box keeps room for mood/production.
    return found[:4]


def _has_vocals(dna: dict) -> bool:
    stems = " ".join(str(s).lower() for s in (dna.get("stems_detected") or []))
    if not stems:
        return True  # a single-file master is usually a song, assume vocals
    return any(k in stems for k in ("vox", "vocal", "voice", "choir", "harmon", "lead"))


def _groove_descriptor(dna: dict) -> str:
    try:
        sync = float(dna.get("syncopation_index", 1.2))
    except (TypeError, ValueError):
        sync = 1.2
    if sync > 1.45:
        return "syncopated rimshot groove"
    if sync > 1.15:
        return "balanced swing"
    return "straight four-on-the-floor"


def _low_end(dna: dict) -> str:
    sub = (dna.get("bands") or {}).get("Sub (20-90Hz)", 0.0) or 0.0
    return "warm sub-bass" if sub > 35 else "tight low end"


def _production(dna: dict) -> str:
    try:
        crest = float(dna.get("crest_db", 10.0))
    except (TypeError, ValueError):
        crest = 10.0
    return "punchy transients" if crest > 12 else "analog warmth"


def _idea_values(dna: dict, idea_key: str) -> tuple[float, str]:
    prog = (dna.get("progressions") or {}).get(idea_key) or {}
    try:
        bpm = float(prog.get("bpm") or dna.get("bpm") or 104.0)
    except (TypeError, ValueError):
        bpm = 104.0
    key = str(prog.get("key") or dna.get("key") or "A Minor")
    return bpm, key


def build_style(dna: dict, idea_key: str = "idea_a") -> str:
    """Build a front-loaded, budget-aware style prompt for one idea."""
    bpm, key = _idea_values(dna, idea_key)
    mood_tags = list(_IDEA_MOOD.get(idea_key, _IDEA_MOOD["idea_a"]))
    descriptors: list[str] = []
    descriptors.extend(_genres(dna)[:2])
    descriptors.append(key)
    descriptors.append(f"{_tempo_word(bpm)} {int(round(bpm))} BPM")
    descriptors.append(_low_end(dna))
    descriptors.append(_groove_descriptor(dna))
    descriptors.extend(_instrumentation(dna))
    if _has_vocals(dna):
        descriptors.append(_IDEA_VOCAL.get(idea_key, "lead vocal"))
        descriptors.extend(mood_tags)
    else:
        descriptors.append("instrumental")
    descriptors.append(_production(dna))

    safe = safety.sanitize_descriptors(descriptors)
    # Trim from the tail (least important tags last) until the target is met.
    while safe and len(", ".join(safe)) > STYLE_TARGET_CHARS:
        safe.pop()
    return safety.enforce_limit(", ".join(safe), STYLE_HARD_LIMIT)


def build_exclude(dna: dict, idea_key: str = "idea_a") -> str:
    """Build a short Exclude Styles list (bare nouns, never "no X")."""
    terms = ["trap", "EDM drops", "distorted guitars", "heavy autotune"]
    if not _has_vocals(dna):
        terms = list(_INSTRUMENTAL_EXCLUDES[:2]) + terms[:2]
    return safety.enforce_limit(", ".join(safety.sanitize_descriptors(terms)), EXCLUDE_HARD_LIMIT)


def build_title(dna: dict, idea_key: str = "idea_a") -> str:
    """A neutral working title (never the reference track's name)."""
    title = _IDEA_TITLE.get(idea_key, "New Direction")
    if idea_key == "idea_a":
        genre = _genres(dna)[0].replace("-", " ").title()
        title = f"{genre} Sister Groove"
    return safety.enforce_limit(safety.strip_source_identity(title, dna.get("filename", "")), TITLE_HARD_LIMIT)


def build_lyrics_skeleton(dna: dict, idea_key: str = "idea_a") -> str:
    """Structure tags only (no lyric lines, so nothing is imitated)."""
    if not _has_vocals(dna):
        return "\n".join(_INSTRUMENTAL_SECTIONS)
    return "\n".join(_IDEA_SECTIONS.get(idea_key, _IDEA_SECTIONS["idea_a"]))


def build_idea_pack(dna: dict, idea_key: str = "idea_a") -> dict:
    """All four fields for one idea, ready to paste."""
    bpm, key = _idea_values(dna, idea_key)
    prog = (dna.get("progressions") or {}).get(idea_key) or {}
    chords = " · ".join(c["name"] if isinstance(c, dict) else str(c) for c in prog.get("chords", []))
    return {
        "idea": idea_key,
        "label": _IDEA_TITLE.get(idea_key, "New Direction"),
        "bpm": bpm,
        "key": key,
        "chords": chords,
        "style": build_style(dna, idea_key),
        "exclude": build_exclude(dna, idea_key),
        "title": build_title(dna, idea_key),
        "lyrics": build_lyrics_skeleton(dna, idea_key),
    }


def build_pack(dna: dict) -> dict:
    """Prompt packs for all three ideas (only the ones present in the DNA)."""
    ideas = (dna.get("progressions") or {}).keys() or ("idea_a",)
    return {idea: build_idea_pack(dna, idea) for idea in ("idea_a", "idea_b", "idea_c") if idea in ideas}


def format_field_block(pack: dict, with_disclaimer: bool = True) -> str:
    """Render one idea as an aligned, paste-ready block."""
    lines = [
        f"FRENDO · {pack['idea'].replace('_', ' ').upper()} — {pack['label']}",
        f"{pack['bpm']:.0f} BPM · {pack['key']} · {pack['chords']}",
        "",
        f"STYLE ({len(pack['style'])} chars)",
        pack["style"],
        "",
        f"EXCLUDE ({len(pack['exclude'])} chars)",
        pack["exclude"],
        "",
        "TITLE",
        pack["title"],
        "",
        "LYRICS / STRUCTURE",
        pack["lyrics"],
    ]
    text = "\n".join(lines)
    if with_disclaimer:
        text = f"{text}\n\n— {DISCLAIMER}"
    return safety.enforce_limit(text, LYRICS_HARD_LIMIT + STYLE_HARD_LIMIT + TITLE_HARD_LIMIT)


def format_pack_text(dna: dict, with_disclaimer: bool = True) -> str:
    """Render every idea in the pack."""
    pack = build_pack(dna)
    blocks = [format_field_block(block, with_disclaimer=False) for block in pack.values()]
    text = ("\n\n" + "─" * 68 + "\n\n").join(blocks)
    if with_disclaimer:
        text = f"{text}\n\n— {DISCLAIMER}"
    return text
