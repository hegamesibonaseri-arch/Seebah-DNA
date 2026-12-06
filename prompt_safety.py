"""Guard rails for AI music prompt text.

The app formats prompts for third-party AI music tools. It must not help anyone
clone a specific artist, band, singer or copyrighted recording, and it must not
name the reference track. Everything Frendo emits passes through these helpers,
and the test suite enforces them.
"""

import re

# A best-effort list of well-known artists/producers. It is deliberately short,
# documented as non-exhaustive, and matched case-insensitively on word
# boundaries. Add to it when a report comes in; never rely on it as the only
# defence (the regex checks below catch the phrasing patterns too).
ARTIST_BLOCKLIST = frozenset(
    {
        # Pop / R&B / soul
        "adele", "ariana grande", "beyonce", "beyoncé", "billie eilish", "bruno mars",
        "drake", "frank ocean", "harry styles", "h.e.r.", "john legend",
        "lizzo", "rihanna", "sza", "the weeknd", "usher", "whitney houston",
        # Hip-hop
        "cardi b", "dababy", "eminem", "jay-z", "j. cole", "kanye west", "kendrick lamar",
        "lil wayne", "megan thee stallion", "nas", "nicki minaj", "travis scott", "tyler the creator",
        # Rock / indie
        "arctic monkeys", "coldplay", "foo fighters", "nirvana", "radiohead", "red hot chili peppers",
        "tame impala", "the beatles", "the rolling stones",
        # Afro / dance / electronic
        "burna boy", "daft punk", "davido", "fela kuti", "wizkid", "tiesto", "skrillex",
        "calvin harris", "fred again..", "avicii", "black coffee",
        # Reggae / island / Pacific neighbours
        "bob marley", "damian marley", "ziggy marley", "peter tosh", "bunny wailer", "jimmy cliff",
        "sean paul", "shaggy", "chronixx", "popcaan", "koffee", "sizzla", "buju banton",
        "morgan heritage", "ub40", "steel pulse", "inner circle", "toots", "lauryn hill",
        # Neo-soul / Afropop wave
        "erykah badu", "d'angelo", "anderson .paak", "silk sonic", "doja cat", "post malone",
        "rema", "asake", "omah lay", "tems", "ayra starr", "fireboy dml", "ckay", "joeboy",
        "sarkodie", "stonebwoy", "shatta wale", "master kg", "nomcebo",
        # Producers
        "dr. dre", "metro boomin", "pharrell williams", "quincy jones", "rick rubin", "timbaland",
        # Latin / K-pop / country
        "bad bunny", "bts", "karol g", "shakira", "taylor swift", "beyoncé knowles",
    }
)

# Phrasings that ask a model to imitate a named act or a specific recording.
_IMITATION_PATTERNS = (
    r"\bin the (?:style|vein|manner) of\b",
    r"\bsounds? (?:like|similar to)\b",
    r"\bjust like\b",
    r"\bcover(?:s|ed|ing)? of\b",
    r"\bclones?\b",
    r"\bimitati?on\b",
    r"\bimitating\b",
    r"\bknock-?off\b",
    r"\bà la\b",
    r"\bala\b",
    r"\bfeat\.?\b",
    r"\bft\.?\b",
    r"\bremix of\b",
    r"\bunreleased\b",
    r"\bleaked\b",
)
_IMITATION_RE = re.compile("|".join(_IMITATION_PATTERNS), re.IGNORECASE)

# Filenames/extensions are stripped so the reference track identity never leaks
# into a prompt.
# No spaces in the character class: a match must be a single path/filename token,
# otherwise ordinary words in front of the filename get eaten with it.
_AUDIO_EXT_RE = re.compile(
    r"[\w\-.()/\\:]{1,200}\.(?:wav|wave|mp3|flac|aiff|aif|ogg|m4a|aac|song|dawproject)\b",
    re.IGNORECASE,
)

MAX_PROMPT_CHARS = 1000


def find_artist_mentions(text: str) -> list[str]:
    """Return blocklisted artist names found in `text` (sorted, de-duplicated)."""
    lowered = (text or "").lower()
    found = set()
    for name in ARTIST_BLOCKLIST:
        if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", lowered):
            found.add(name)
    return sorted(found)


def find_imitation_phrases(text: str) -> list[str]:
    """Return imitation phrases such as "in the style of" found in `text`."""
    return sorted({m.group(0).lower() for m in _IMITATION_RE.finditer(text or "")})


def is_safe(text: str) -> bool:
    """True when `text` contains no artist name and no imitation phrasing."""
    return not find_artist_mentions(text) and not find_imitation_phrases(text)


def strip_source_identity(text: str, source_name: str = "") -> str:
    """Remove the reference track's filename/name so prompts never cite it."""
    cleaned = text or ""
    if source_name:
        stem = source_name.rsplit(".", 1)[0]
        variants = {source_name, stem, source_name.replace("_", " "), stem.replace("_", " ")}
        for variant in sorted(variants, key=len, reverse=True):
            if len(variant) >= 4:
                cleaned = re.sub(re.escape(variant), "", cleaned, flags=re.IGNORECASE)
    cleaned = _AUDIO_EXT_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+([,;])", r"\1", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip(" ,;-")


def sanitize_descriptors(items: list[str]) -> list[str]:
    """Drop unsafe descriptor strings, de-duplicate, and keep input order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        text = re.sub(r"\s+", " ", str(item)).strip(" ,;")
        # A descriptor that carries a filename or path is a reference track, not an
        # attribute — drop it whole rather than leaving orphaned words behind.
        if not text or not is_safe(text) or _AUDIO_EXT_RE.search(text) or re.search(r"[\\/]", text):
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def enforce_limit(text: str, limit: int = MAX_PROMPT_CHARS) -> str:
    """Hard-truncate at `limit`, cutting on a word boundary where possible."""
    text = text or ""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;-")
