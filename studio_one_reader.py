import os
import re
import zipfile
import xml.etree.ElementTree as ET

_KEY_RE = re.compile(r"^[A-Ga-g][#b]?(?:\s*(?:maj|major|min|minor|m))?$", re.IGNORECASE)


def _parse_valid_bpm(raw_val) -> float | None:
    try:
        val = float(str(raw_val).strip())
        if 40.0 <= val <= 260.0:
            return round(val, 1)
    except (TypeError, ValueError):
        pass
    return None


def _parse_valid_sample_rate(raw_val) -> int | None:
    try:
        sr = int(float(str(raw_val).strip()))
        if 8000 <= sr <= 192000:
            return sr
    except (TypeError, ValueError):
        pass
    return None


def _parse_valid_key(raw_val) -> str | None:
    if not raw_val:
        return None
    cleaned = " ".join(str(raw_val).strip().split())
    if len(cleaned) > 16 or not _KEY_RE.match(cleaned):
        return None
    return cleaned


def read_studio_one_song(song_path: str) -> dict:
    """Extracts tempo, key hints, sample rate, and track names from a Studio One .song file."""
    meta = {
        "song_file": os.path.basename(song_path),
        "bpm": None,
        "time_signature": None,
        "sample_rate": None,
        "key_hint": None,
        "tracks": [],
        "raw_notes": [],
    }

    if not zipfile.is_zipfile(song_path):
        meta["raw_notes"].append("File is not a standard ZIP archive; skipping XML parse.")
        return meta

    with zipfile.ZipFile(song_path, "r") as zf:
        xml_names = [n for n in zf.namelist() if n.lower().endswith(".xml")]
        xml_names.sort(key=lambda n: (0 if os.path.basename(n).lower() == "document.xml" else 1, n.lower()))

        doc_xml_text = ""
        for name in xml_names:
            try:
                raw_bytes = zf.read(name)
                if os.path.basename(name).lower() == "document.xml":
                    doc_xml_text = raw_bytes.decode("utf-8", errors="ignore")
                root = ET.fromstring(raw_bytes)
                _inspect_xml_element(root, meta)
            except Exception:
                continue

        if doc_xml_text:
            if meta["bpm"] is None:
                m_tempo = re.search(
                    r'\b(?:tempo|bpm)\s*=\s*["\']?([0-9]{2,3}(?:\.[0-9]+)?)["\']?',
                    doc_xml_text,
                    re.IGNORECASE,
                )
                if m_tempo:
                    meta["bpm"] = _parse_valid_bpm(m_tempo.group(1))

            if meta["sample_rate"] is None:
                m_sr = re.search(
                    r'\bsamplerate\s*=\s*["\']?(44100|48000|88200|96000)["\']?',
                    doc_xml_text,
                    re.IGNORECASE,
                )
                if m_sr:
                    meta["sample_rate"] = _parse_valid_sample_rate(m_sr.group(1))

    seen = set()
    clean_tracks = []
    for t in meta["tracks"]:
        t_clean = " ".join(str(t).split())
        if t_clean and t_clean not in seen and len(t_clean) < 80:
            seen.add(t_clean)
            clean_tracks.append(t_clean)
    meta["tracks"] = clean_tracks[:24]
    return meta


def _inspect_xml_element(elem: ET.Element, meta: dict):
    tag_low = elem.tag.lower()
    attribs = {k.lower(): v for k, v in elem.attrib.items()}

    if meta["bpm"] is None:
        for attr_name in ("tempo", "bpm"):
            if attr_name in attribs:
                parsed = _parse_valid_bpm(attribs[attr_name])
                if parsed is not None:
                    meta["bpm"] = parsed
                    break

    if meta["sample_rate"] is None and "samplerate" in attribs:
        meta["sample_rate"] = _parse_valid_sample_rate(attribs["samplerate"])

    if meta["time_signature"] is None:
        if "timesignature" in attribs and attribs["timesignature"].strip():
            meta["time_signature"] = attribs["timesignature"].strip()
        elif "numerator" in attribs and "denominator" in attribs:
            meta["time_signature"] = f"{attribs['numerator'].strip()}/{attribs['denominator'].strip()}"

    if meta["key_hint"] is None:
        for key_attr in ("key", "root", "scalekey"):
            if key_attr in attribs:
                parsed_key = _parse_valid_key(attribs[key_attr])
                if parsed_key is not None:
                    meta["key_hint"] = parsed_key
                    break

    if any(tok in tag_low for tok in ("track", "audiotrack", "instrumenttrack")):
        for name_key in ("name", "title"):
            if name_key in attribs and attribs[name_key].strip():
                meta["tracks"].append(attribs[name_key].strip())

    for child in elem:
        _inspect_xml_element(child, meta)
