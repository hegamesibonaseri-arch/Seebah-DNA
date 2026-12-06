# SEEBAH DNA

Audio DNA Extractor, Studio One `.song` Metadata Reader, Chord MIDI/WAV Sketcher & Next-Song Creative Engine.

Point it at a master, a stem folder, or a PreSonus Studio One project and it returns tempo, key, groove and
mix-balance DNA plus three fresh song directions with chord progressions you can export as MIDI, a warm pad
WAV, or a full session pack (`.mid` + `.wav` + session sheet `.md` + blueprint `.txt` + Frendo prompt pack).

**Frendo** turns each idea into a paste-ready prompt pack — Style, Exclude, Title and a structure skeleton —
for whatever hosted AI music generator you use. Text only: no API, no automation, no uploads.

📖 **[User manual → USER_MANUAL.md](USER_MANUAL.md)** — install, screen walkthrough, reading results, exports,
AI backend setup (Ollama / Gemini), settings and troubleshooting.

## Requirements

- Python 3.10+ (CI builds and tests on 3.11)
- Tkinter (`python3-tk` on Debian/Ubuntu; bundled with the python.org installers on Windows/macOS)

```powershell
pip install -r requirements.txt
```

Dependencies are pinned in `requirements.txt` for reproducible release builds. Bump them deliberately and
re-run the tests.

## Run the app

```powershell
python app.py
```

1. **Select Audio / .song** picks a single file, **Select Stems Folder** picks a directory.
2. Optional: type creative notes and/or a Gemini API key.
3. **ANALYZE & GENERATE IDEAS**.
4. Pick Idea A/B/C and a tempo offset, then export `.MID`, Pad `.WAV`, `.TXT`, or a complete Session Pack.

### Supported inputs

| Input | Notes |
| :--- | :--- |
| WAV, MP3, FLAC, AIFF, OGG | Single track or master. Only the first **180 s** are analyzed (long files are noted in the output). |
| Stems folder | Scanned **recursively**; every audio file is analyzed and one unreadable stem is skipped, not fatal. |
| Studio One `.song` / `.dawproject` | ZIP+XML metadata: tempo, key hint, time signature, sample rate, track names. |

For a project file the app looks for nearby audio in the project folder and its `Media/` subfolder, preferring
files named master/mixdown/bounce/final/mix and ignoring click/count-in files. When audio is found it is
analyzed; the project's tempo still wins. With no audio the app falls back to a metadata-only profile.

### Reading the results

- If a file is silent, shorter than 2 s, or its tempo is undetectable, the app uses reference values
  (104 BPM / A Minor / even frequency bands). Those runs are flagged with
  `!! HEADS-UP — SOME VALUES ARE ESTIMATES, NOT MEASUREMENTS !!` at the top of the blueprint and the
  status bar. The same flag appears for metadata-only project profiles.
- `approx_lufs` is an **RMS-based level estimate in dBFS**, not a BS.1770 LUFS measurement. The UI and the
  Gemini prompt label it as such.
- Keys are spelled to match the key signature: `Bb Major` produces `Bbmaj7`, `F7`, `Gm7`, `Ebmaj7`.
  Dominant sevenths are named `7`, not `maj7`.

## Frendo — AI music prompt pack

Frendo is the built-in prompt builder. It takes the same idea the rest of the app uses (tempo offset, key,
chords, detected stems) and renders four plain-text fields:

| Field | Limit | Content |
| :--- | :--- | :--- |
| **Style** | 1,000 chars (target ~300) | 8–15 comma-separated attribute tags: genre, key, tempo, low end, groove, instrumentation, vocal type, production |
| **Exclude** | 1,000 chars | Bare nouns you do not want (`trap, EDM drops, heavy autotune`) |
| **Title** | 100 chars | A short, neutral working title (the source filename is stripped) |
| **Lyrics / Structure** | 5,000 chars | Section tags only (`[Intro]`, `[Verse 1 | Lead Vocal]`, …) — no lyric lines |

Use **Copy Frendo Prompt** for the selected idea, or **Export Frendo .md**. Every session pack also gets a
`05_…_Frendo_Prompts.md` file. The blueprint's section 3 shows the same pack inline.

Safety layer (`prompt_safety.py`): real artist/band/producer names from a built-in blocklist and imitation
phrasing ("in the style of", "sounds like") are stripped, reference filenames are removed, duplicate tags
are collapsed, and limits are enforced. The generator is deterministic and fully offline.

Frendo does **not** call, automate, or scrape any music service — there is no API integration and no
unofficial wrapper. What you paste is your choice, and ownership of anything a service generates is set by
that service's terms and your plan. Read [`NOTICE.md`](NOTICE.md) before publishing AI-generated material.

## AI assistant (optional)

Without any AI backend the app uses the built-in **offline blueprint engine** — everything still works.
With a backend configured it writes the co-producer blueprint with a real model and falls back to the
offline engine on any error, so the app never hard-fails.

`SEEBAH_AI_BACKEND` selects the backend:

| Value | Behaviour |
| :--- | :--- |
| `auto` (default) | a reachable local server wins, then a Gemini key, then offline |
| `local` | any OpenAI-compatible endpoint — Ollama, LM Studio, llama.cpp, vLLM, OpenRouter |
| `gemini` | Google Gemini via `google-genai` |
| `offline` | never touch the network |

### Local model (free, offline) — recommended

```powershell
ollama pull llama3.2:3b        # ~2 GB, comfortable on CPU
ollama serve                   # serves http://127.0.0.1:11434
```

The app detects `http://127.0.0.1:11434/v1` automatically in `auto` mode and, when several models are
installed, prefers a small one (`llama3.2:3b`, `qwen2.5:3b`, `phi3`, ...) so CPU inference stays usable. Use **Test AI** in the app to
verify the endpoint and list available models, or set it explicitly:

```powershell
set SEEBAH_AI_BASE_URL=http://127.0.0.1:11434/v1
set SEEBAH_AI_MODEL=llama3.2:3b       # optional; auto-detected when blank
set SEEBAH_AI_TIMEOUT=300             # seconds; CPU inference is slow (default 300)
```

LM Studio, llama.cpp server, vLLM and OpenRouter all work the same way; remote endpoints may need
`SEEBAH_AI_API_KEY` (sent as a bearer token). Both OpenAI (`/v1/chat/completions`) and Ollama-native
(`/api/chat`) URLs are accepted.

### Gemini key

Resolution order: `GEMINI_API_KEY` environment variable → `.env` → `build_secrets.py` bundled key
(the shipped workflow provides none). **Save AI Settings** writes the key, endpoint and model to that
`.env` with `0600` permissions where the OS supports it. The key is stored in **plain text**.

### Settings files

Anything in `.env` next to `app.py` (or next to `SeebahDNA.exe`) is used, but **environment variables win**:

```ini
GEMINI_API_KEY=...
SEEBAH_AI_BACKEND=auto
SEEBAH_AI_BASE_URL=http://127.0.0.1:11434/v1
SEEBAH_AI_MODEL=llama3.2:3b
SEEBAH_AI_TIMEOUT=300
```

## Mock-ups

- `mockup_seebah_dna.py` — Tkinter preview with preset sample data; uses the same progression code as the app.
- `seebah-dna-mockup.html` — dependency-free browser demo with Web Audio playback; its preset chords are
  generated from the same chord logic.

## Tests

```powershell
python -m unittest test_seebah_dna.py -v
python -m compileall analyzer.py app.py ai_producer.py midi_audio_exporter.py settings.py studio_one_reader.py prompt_pack.py prompt_safety.py
```

104 tests cover key parsing/spelling for all 24 keys, chord voicing and naming, key estimation, input
dispatch (missing/unsupported/corrupt/nested/recursive folders), exporter validation and MIDI structure,
`.song` reader hardening, session-pack overwrite reporting, `.env` round-trips and permissions, offline
blueprint robustness, Gemini model fallback, and the local AI backend exercised against a real
OpenAI-compatible HTTP server (endpoint normalisation, model auto-detection, bearer auth, Ollama-native
responses, error messages, backend precedence, and offline fallback). The Frendo suite covers the artist
blocklist and imitation regexes, filename stripping, tag sanitising, character limits, instrumental vs
vocal branches, determinism, and the pack's presence in both the blueprint and the session pack.
GUI guards parse the Tk source for options that crash on a real display (a tuple passed to `padx`/`pady`
becomes the invalid screen distance `"6 0"`), and a smoke test builds the window when a display exists.

## Releases (`v*` version tags)

CI (`.github/workflows/build-windows.yml`) runs on every pull request (compile check + full test suite) and
on `main`/tags. Tag pushes additionally build `SeebahDNA.exe` with PyInstaller and publish it to a GitHub
Release:

```powershell
git tag -a v1.0.1 -m "Seebah DNA v1.0.1"
git push origin main --tags
```

## Project layout

| File | Purpose |
| :--- | :--- |
| `app.py` | Tkinter UI, background analysis thread, export buttons |
| `analyzer.py` | Audio analysis, key estimation, input dispatch, offline blueprint text |
| `midi_audio_exporter.py` | Key parsing, chord building, MIDI/WAV writers, session pack |
| `studio_one_reader.py` | Defensive ZIP/XML reader for `.song` / `.dawproject` |
| `settings.py` | AI backend/endpoint/key resolution and `.env` storage (no Tkinter, so it is testable) |
| `ai_producer.py` | Prompt, local OpenAI-compatible client, Gemini client, backend selection, offline fallback |
| `prompt_pack.py` | Frendo: style/exclude/title/lyrics builders, pack rendering, limits |
| `prompt_safety.py` | Artist blocklist, imitation regexes, filename stripping, tag sanitising, hard limits |
| `test_seebah_dna.py` | Unit tests |

## Troubleshooting

| Symptom | Cause / fix |
| :--- | :--- |
| `ModuleNotFoundError: No module named 'tkinter'` | Install `python3-tk` (Linux) or use the python.org installer. |
| `No supported files found in '...'` | The folder (including subfolders) has no WAV/MP3/FLAC/AIFF/OGG or `.song`/`.dawproject`. |
| Values look generic (104 BPM / A Minor) | Expected for silent, very short, or metadata-only inputs — see the heads-up banner. |
| `AI Note: ... Using Offline Engine` | The selected backend failed (server not running, no key, timeout); the offline engine was used instead — see **Test AI**. |
| `Nothing is listening at ...` | Start the model server (`ollama serve`) or change the endpoint. |
| Local model is very slow | Use a smaller model (`llama3.2:3b`) or raise `SEEBAH_AI_TIMEOUT`. |
| Exported tempo differs from screen | Should not happen: the GUI, MIDI tempo event, and WAV render share one clamp window (40–240 BPM). |
| **Copy Frendo Prompt** says "No Analysis Yet" | Run **ANALYZE & GENERATE IDEAS** first; Frendo builds from the current DNA. |
| A tag you typed is missing from the prompt | It was filtered as unsafe (real artist name or imitation phrasing) or duplicated. |

## License

MIT — see [`LICENSE`](LICENSE). Copyright (c) 2026 hegamesibonaseri-arch.

Independence, trademark, and AI-service terms: see [`NOTICE.md`](NOTICE.md).

Bundled third-party dependencies keep their own licenses (librosa ISC, NumPy BSD-3-Clause, SciPy BSD-3-Clause,
soundfile BSD-3-Clause, google-genai Apache-2.0). The Windows build packages them with
PyInstaller, so redistribute the resulting `.exe` with those notices intact.
