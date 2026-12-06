# SEEBAH DNA — User Manual

**Version 1.0.1** · Windows desktop app (Python/Tkinter) · MIT licensed

This manual is for people *using* the app. For build and contribution details see [README.md](README.md).

---

## Contents

1. [What Seebah DNA does](#1-what-seebah-dna-does)
2. [System requirements](#2-system-requirements)
3. [Install](#3-install)
4. [Quick start](#4-quick-start)
5. [The screen, top to bottom](#5-the-screen-top-to-bottom)
6. [Analyzing your music](#6-analyzing-your-music)
7. [Reading your results](#7-reading-your-results)
8. [The three ideas and the tempo offset](#8-the-three-ideas-and-the-tempo-offset)
9. [Exporting](#9-exporting)
10. [Installing an AI backend ("the API")](#10-installing-an-ai-backend-the-api)
11. [Settings reference](#11-settings-reference)
12. [Privacy](#12-privacy)
13. [Troubleshooting](#13-troubleshooting)
14. [FAQ](#14-faq)
15. [What's new in 1.0.1](#15-whats-new-in-101)
16. [Uninstall](#16-uninstall)
17. [License](#17-license)

---

## 1. What Seebah DNA does

You give it a finished song, a folder of stems, or a PreSonus Studio One project. It measures the musical
DNA — tempo, key, groove feel, harmonic/percussive balance, dynamics, frequency balance — and then proposes
**three new song directions** with ready-to-use chord progressions. Every direction can be exported as MIDI,
as a pad-audio sketch, or as a complete Studio One session pack.

Think of it as a "next-song" generator: it keeps the sonic identity of your reference track but pushes you
somewhere new instead of repeating yourself.

It works fully offline. An AI model (local or Google Gemini) is optional and only improves the written
blueprint.

---

## 2. System requirements

| | Minimum | Notes |
| :--- | :--- | :--- |
| OS | Windows 10/11 (64-bit) | Runs on macOS/Linux from source |
| RAM | 4 GB | 8 GB recommended when analyzing long files |
| Disk | ~150 MB | The release `.exe` is ~122 MB |
| Audio | Any WAV/MP3/FLAC/AIFF/OGG | Studio One `.song` / `.dawproject` files |
| AI (optional) | Ollama **or** a Gemini API key | Neither is required |

No internet connection is needed unless you choose the Gemini backend or use a remote model endpoint.

---

## 3. Install

### 3.1 Windows (recommended)

1. Open the [latest release](https://github.com/hegamesibonaseri-arch/Seebah-DNA/releases/latest).
2. Download `SeebahDNA.exe` (~122 MB).
3. Put it in a folder you can write to — **`Documents\SeebahDNA`** or similar.

   > ⚠️ **Do not run it from `C:\Program Files`.** The app saves your AI settings in a `.env` file next to
   > the `.exe`; Windows blocks writes there, and saving will fail with an error dialog.

4. Double-click `SeebahDNA.exe`.

**Windows SmartScreen:** the exe is not code-signed, so the first run may show *"Windows protected your PC"*.
Click **More info → Run anyway**. If that is unacceptable for you, run from source instead (§3.2).

> The `.exe` contains no API key and no personal data. It is self-contained: no Python install required.

### 3.2 From source (any OS)

Requires Python 3.10+ with Tkinter.

```powershell
git clone https://github.com/hegamesibonaseri-arch/Seebah-DNA.git
cd Seebah-DNA
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

On Debian/Ubuntu, install Tkinter first: `sudo apt install python3-tk`.

macOS/Linux users can also try the browser demo `seebah-dna-mockup.html` (sample data only, no analysis).

### 3.3 First run

The window opens with the message box populated and the status bar reading *"Ready"*. At the bottom of the
options card you will see the AI line, for example:

```
AI: Offline engine · no network
```

That is normal and fully functional — it means no AI backend was detected yet. See §10 to add one.

---

## 4. Quick start

1. Click **Select Audio / .song** (or **Select Stems Folder**).
2. Leave the creative-notes field as-is or type your own direction (e.g. *"more congas, less reverb"*).
3. Click **ANALYZE & GENERATE IDEAS**.
4. Read the blueprint in the big text panel.
5. Pick **Idea A / B / C**, optionally nudge the **Tempo Offset** slider, then export
   `.MID`, Pad `.WAV`, `.TXT`, or **Export Session Pack**.

Analysis of a 3–4 minute track typically takes a few seconds; a local AI model adds 10–60 s on CPU.

---

## 5. The screen, top to bottom

| Area | What it does |
| :--- | :--- |
| **Header** | App name and description |
| **1. Select audio file, Studio One .song file, or stems folder** | **Select Audio / .song** opens a file picker; **Select Stems Folder** opens a folder picker. The chosen path appears to the right. |
| **2. Creative notes & AI assistant** | Free-text notes used in the blueprint prompt; **Gemini API Key** field (masked) + **Save AI Settings**; **Local AI endpoint** and **Model** fields; **Test AI** button; the AI status line. |
| **Action bar** | **ANALYZE & GENERATE IDEAS** (also re-enables after a run) and **Copy Blueprint** (clipboard). |
| **Export bar** | Idea selector (A/B/C), **Export .MID**, **Export Pad .WAV**, **Export .TXT**, **Export Session Pack**. |
| **Tempo bar** | **Tempo Offset** slider (−10…+10 BPM), live readout, **Reset 0**. |
| **Blueprint panel** | The full generated text; editable, selectable, copyable. |
| **Status bar** | Current activity, active idea/tempo/chords, and the AI source of the last run. |

---

## 6. Analyzing your music

### 6.1 Single audio file

Supported: **WAV, MP3, FLAC, AIFF, OGG** — a master, a bounce, or a single stem.

- Only the **first 180 seconds** are analyzed. Tempo, key and mix balance are stable over longer files;
  the output states when this happened (*"Only the first 180s were analyzed…"*).
- Files **shorter than 2 seconds** or **silent** cannot be measured reliably. The app then reports
  reference values (104 BPM, A Minor, flat frequency bands) and flags them (§6.4).

### 6.2 Stems folder

Select any folder — subfolders are searched **recursively**.

- Every audio file found becomes a "stem" and is analyzed.
- The folder summary averages tempo, balance and dynamics, and takes the key from the most harmonic stem.
- **A corrupt or unreadable stem is skipped**, not fatal; it is listed in the heads-up banner.
- If a folder contains Studio One projects and no audio, a single project is read directly; several
  projects require you to pick one.

### 6.3 Studio One `.song` / `.dawproject`

The app reads the project archive for **tempo, key, time signature, sample rate and track names**.

It also looks for audio to measure, in the project folder and its `Media\` subfolder, preferring names
containing *master, mixdown, bounce, final, mix* and ignoring *click* / *count-in*. The project's own tempo
always wins; the ideas are rebuilt on that tempo so the screen, MIDI and WAV all match.

With no audio available, you get a **metadata-only profile**: real tempo/key from the project, generic mix
metrics, clearly flagged.

### 6.4 What "estimates" means

When measurement is impossible or unreliable, the app still produces a usable result — but it labels it.
The blueprint starts with:

```
!! HEADS-UP — SOME VALUES ARE ESTIMATES, NOT MEASUREMENTS !!
  - Audio is only 1.9s (< 2s); too short for reliable tempo/key detection, using generic reference values.
```

Triggers: silent/empty audio, files under 2 s, undetectable tempo, a flat chroma profile, no audio next to a
project file, or an unreadable stem. The status bar also says *"with estimated values"*.

---

## 7. Reading your results

| Line in the blueprint | Meaning |
| :--- | :--- |
| **Source analyzed** | File, project + audio, or folder and stem count |
| **Tempo** | Detected BPM, plus a tempo-feel label (ballad / mid-tempo / upbeat / driving) |
| **Rhythmic pocket** | Syncopation index: >1.45 highly syncopated, >1.15 balanced swing, else straight |
| **Key center** | Detected key + three related keys used for the ideas |
| **Mix balance** | % harmonic vs % percussive energy |
| **Crest factor** | Peak-to-RMS in dB — higher means more transient punch |
| **Approx RMS level** | Loudness estimate in **dBFS**. This is RMS-based, **not** a BS.1770 LUFS measurement |
| **Frequency bands** | Energy split: Sub 20–90 Hz, Low-mid 90–400 Hz, Presence 400 Hz–4 kHz, Air 4 kHz+ |
| **Studio One session** | Project file, sample rate, time signature, detected tracks |
| **Mix / arrangement insight** | Two short suggestions derived from sub-bass weight and harmonic balance |

Since 1.0.1, chord names follow the key signature and distinguish chord quality:
`Cmaj7` (major 7th), `Am7` (minor 7th), `G7` (dominant 7th). Flat keys are spelled with flats
(`Bb Major` → `Bbmaj7, F7, Gm7, Ebmaj7`).

---

## 8. The three ideas and the tempo offset

| Idea | Intent | Tempo |
| :--- | :--- | :--- |
| **A — Sister Groove** | Same pocket, fresh key and hook | base + 2 BPM |
| **B — Contrast Shift** | Deeper emotion, more space, half-time feel | base − 6 BPM (min 72) |
| **C — Upbeat Crossover** | Radio/lift energy, four-on-the-floor | base + 6 BPM |

Each idea has its own key and a four-bar seventh-chord progression.

**Tempo Offset** shifts whichever idea is selected by −10…+10 BPM. The readout and status bar show the
result immediately, and the exported MIDI tempo event, the WAV render and the session sheet all use that
same value. The final tempo is clamped to **40–240 BPM**.

---

## 9. Exporting

Select an idea first; exports use the selected idea and the current tempo offset.

| Button | Output |
| :--- | :--- |
| **Export .MID** | 4-bar chord MIDI, 4 beats per chord, 480 PPQ, tempo baked in. Opens in any DAW. |
| **Export Pad .WAV** | 44.1 kHz stereo pad sketch of the progression, soft attack/release, peak-limited to 0.85 so it never clips. |
| **Export .TXT** | The blueprint text exactly as displayed (Markdown also allowed by the file dialog). |
| **Export Session Pack** | A folder `Seebah_DNA_<idea>_<bpm>bpm` with four files (below). |

**Session pack contents**

```
01_Idea_A_Sister_Groove_Chords_106bpm.mid
02_Idea_A_Sister_Groove_Pad_Sketch_106bpm.wav
03_Idea_A_Sister_Groove_Session_Sheet.md
04_Idea_A_Sister_Groove_Full_Blueprint.txt
```

The session sheet contains tempo, key, chord map, arrangement map, a track checklist (your detected stems
when available) and your producer notes.

If the target folder already contains files, the app asks before overwriting. Export errors (permissions,
disk full, no chords) are reported in a dialog instead of failing silently.

---

## 10. Installing an AI backend ("the API")

The app works without any AI. An AI backend only rewrites the blueprint with a real language model.
There are four options — pick one:

| Option | Cost | Internet | Privacy | Setup time |
| :--- | :--- | :--- | :--- | :--- |
| **A. Local model (Ollama)** — recommended | Free | No | Nothing leaves your PC | ~10 min |
| **B. Google Gemini API key** | Free tier / paid | Yes | Prompt is sent to Google | ~2 min |
| **C. Other OpenAI-compatible server** | Depends | Depends | Depends | ~5 min |
| **D. None (offline engine)** | Free | No | Local only | 0 min |

The app picks a backend automatically (`SEEBAH_AI_BACKEND=auto`): **reachable local server → Gemini key →
offline engine**. You never have to choose explicitly unless you want to.

---

### 10.1 Option A — Local model with Ollama (free, offline)

**Step 1 — Install Ollama**

- Windows / macOS: download from <https://ollama.com/download> and run the installer.
- Linux: `curl -fsSL https://ollama.com/install.sh | sh`

On Windows and macOS, Ollama starts automatically and listens on `http://127.0.0.1:11434`.

**Step 2 — Download a model** (one-time, ~2 GB)

```powershell
ollama pull llama3.2:3b
```

Small models that work well on CPU: `llama3.2:3b`, `llama3.2:1b`, `qwen2.5:3b`, `gemma2:2b`, `phi3`.
Larger models give nicer prose but are much slower without a GPU.

**Step 3 — Check the server is running**

```powershell
ollama list
curl http://127.0.0.1:11434/v1/models
```

The second command must return JSON listing your model. If it does not, run `ollama serve` in a terminal and
leave it open.

**Step 4 — Connect the app**

1. Open Seebah DNA.
2. In **Local AI endpoint** you should already see `http://127.0.0.1:11434/v1`.
3. Leave **Model** empty (auto-detect) or type `llama3.2:3b`.
4. Click **Test AI**. You should see a list of installed models.
5. Click **Save AI Settings** so the app remembers your endpoint/model.

Now **ANALYZE & GENERATE IDEAS** uses the local model. The status bar shows
*"Analysis complete via local model (llama3.2:3b)"*.

> Slow first response is normal: the model has to load into RAM. If a run times out, raise the timeout
> (§11) or use a smaller model.

---

### 10.2 Option B — Google Gemini API key

**Step 1 — Create a key**

1. Go to <https://aistudio.google.com/apikey> and sign in with a Google account.
2. Click **Create API key** (a free tier is available; quotas apply).
3. Copy the key — it looks like `AIza…`.

**Step 2 — Give it to the app**

*In the app (easiest):*

1. Paste the key into **Gemini API Key**.
2. Click **Save AI Settings**.

The key is written to a `.env` file next to the app (or next to `SeebahDNA.exe`), readable only by your
user account where the OS supports it. It is stored in **plain text** — treat that file as a secret.

*Or with an environment variable (overrides `.env`):*

```powershell
setx GEMINI_API_KEY "AIza...your-key..."
```

Close and reopen the app afterwards (`setx` only affects new processes).

**Step 3 — Verify**

Click **Test AI**. For Gemini the app confirms a key is present; the key itself is validated on the first
real request. If it is wrong you will see an `[AI Note: … — Using Offline Engine]` header in the blueprint
and the reason in the status bar.

**Optional — force Gemini:** `setx SEEBAH_AI_BACKEND gemini`

> Note: released builds contain **no** API key. The key is always yours.

---

### 10.3 Option C — Other OpenAI-compatible servers

Anything speaking the OpenAI chat-completions API works. Examples:

| Server | Endpoint to enter |
| :--- | :--- |
| LM Studio (Start Server) | `http://127.0.0.1:1234/v1` |
| llama.cpp `server` | `http://127.0.0.1:8080/v1` |
| vLLM | `http://127.0.0.1:8000/v1` |
| OpenRouter (cloud) | `https://openrouter.ai/api/v1` |

1. Type the endpoint in **Local AI endpoint**, and the model name in **Model**.
2. For services that require a token, set `SEEBAH_AI_API_KEY` (sent as `Authorization: Bearer …`).
3. Click **Test AI**, then **Save AI Settings**.

Both `/v1/chat/completions` (OpenAI style) and Ollama's native `/api/chat` URLs are accepted; if you omit a
path, `/v1` is appended automatically.

> Remote endpoints receive your track's metadata (filename, BPM, key, stems, notes). Nothing else — no audio
> is uploaded.

---

### 10.4 Option D — No AI

Do nothing. The built-in **offline engine** writes the blueprint from the measured DNA with fixed
templates. To pin it explicitly:

```powershell
setx SEEBAH_AI_BACKEND offline
```

---

### 10.5 Choosing and troubleshooting the backend

Inside the app, the **AI status line** always tells you what will happen:

```
AI: Local model · llama3.2:3b · http://127.0.0.1:11434/v1   |  last run: local model (llama3.2:3b)
AI: Offline engine · no network                            |  last run: offline engine
AI: Local model · auto-detect · http://127.0.0.1:9/v1      |  last run: offline engine  |  AI unavailable: Could not reach …
```

**Test AI** results:

| Message | Meaning |
| :--- | :--- |
| *Connected to … Available models: …* | Local server is reachable and lists models |
| *Nothing is listening at …* | Server not running, or wrong port |
| *Gemini key found…* | Key present; validated on first request |
| *Offline engine is always available* | No backend detected; app still works |

---

## 11. Settings reference

Settings are read from **environment variables first**, then the `.env` file next to the app, then defaults.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini key |
| `SEEBAH_AI_BACKEND` | `auto` | `auto` \| `local` \| `gemini` \| `offline` |
| `SEEBAH_AI_BASE_URL` | `http://127.0.0.1:11434/v1` | Local/OpenAI-compatible endpoint |
| `SEEBAH_AI_MODEL` | *(auto-detect)* | Model name; blank = ask the server |
| `SEEBAH_AI_API_KEY` | *(empty)* | Bearer token for remote OpenAI-compatible servers |
| `SEEBAH_AI_TIMEOUT` | `300` (local) / `90` (Gemini) | Seconds before giving up |

Example `.env`:

```ini
GEMINI_API_KEY=AIza...
SEEBAH_AI_BACKEND=auto
SEEBAH_AI_BASE_URL=http://127.0.0.1:11434/v1
SEEBAH_AI_MODEL=llama3.2:3b
SEEBAH_AI_TIMEOUT=300
```

Where the file lives:

- Running from source: next to `app.py`
- Running the exe: next to `SeebahDNA.exe`
- Saving an endpoint identical to the default is not written, so auto-detection keeps working
- Clearing a field and saving removes that entry from `.env`
- Environment variables always override the file — if a saved value seems ignored, check `setx`/`$env:`

---

## 12. Privacy

| Backend | What leaves your machine |
| :--- | :--- |
| Offline engine | Nothing |
| Local model (Ollama/LM Studio) | Nothing; the model runs on your PC |
| Gemini / remote endpoint | A text prompt: filename, mode, BPM, key, related keys, groove/balance/dynamics, band percentages, chord names, detected track names, and your producer notes. **Never the audio itself.** |

The app writes only: the `.env` file (settings), and files you explicitly export.

---

## 13. Troubleshooting

| Symptom | Cause and fix |
| :--- | :--- |
| `Windows protected your PC` | Unsigned exe. **More info → Run anyway**, or run from source. |
| *"Could not save .env file"* / Save Error | The app cannot write next to the exe (e.g. `C:\Program Files`). Move it to Documents, or use `setx`. |
| Values look generic (104 BPM / A Minor) | Silent, very short, or metadata-only input. See the heads-up banner — this is intentional, not a crash. |
| *"No supported files found in …"* | No WAV/MP3/FLAC/AIFF/OGG and no `.song`/`.dawproject` in that folder or its subfolders. |
| *"No file or folder selected"* / *"Path does not exist"* | Re-select the file; it may have moved or been renamed. |
| *"Unsupported file type '.m4a'"* | Convert to WAV/MP3/FLAC/AIFF/OGG first. |
| *"None of the audio files could be analyzed"* | Every stem was unreadable; the dialog lists each file and reason. |
| Exported tempo looks different from another DAW | The MIDI tempo event is authoritative; some DAWs display project tempo instead. Both come from the same value here. |
| `AI Note: … Using Offline Engine` | Backend failed (not running, bad key, timeout). The blueprint is still usable; see the status line for the reason. |
| *"Nothing is listening at …"* | Start the server (`ollama serve`) or use the correct port. |
| Local model is very slow / times out | Use `llama3.2:3b`, close other apps, or raise `SEEBAH_AI_TIMEOUT`. |
| `ModuleNotFoundError: No module named 'tkinter'` | Linux: `sudo apt install python3-tk`. |
| App starts but analysis seems stuck | Long stems folders take a while; the status bar shows progress state. Files over 180 s are truncated by design. |

---

## 14. FAQ

**Does it need an internet connection?**
No. Only the Gemini/remote-AI options need one.

**Can it write my chords into my DAW directly?**
No — it exports MIDI you drag into Studio One (or any DAW). The session sheet lists the chords and MIDI
note numbers for manual entry too.

**Why 104 BPM and A Minor sometimes?**
Those are the neutral reference values used when a file is too short, silent, or has no detectable tempo/key.
They are always flagged in the output.

**Is "approx RMS level" real LUFS?**
No. It is an RMS-based dBFS estimate, labelled as such. Do not use it for streaming loudness compliance.

**Does it analyze the whole song?**
The first 180 seconds. That is enough for tempo, key and balance; the output says when truncation occurred.

**Can I edit the blueprint before exporting?**
Yes — the text panel is editable, and **Export .TXT** / **Export Session Pack** use what is on screen.

**Can I use it on macOS/Linux?**
Yes, from source (§3.2). The packaged exe is Windows-only.

**Where do my files go?**
Nowhere automatically. You choose every export location.

---

## 15. What's new in 1.0.1

- **Correct flat-key handling** — `Bb Major`, `Eb Minor`, `Db Major` now produce the right related keys and
  chords instead of silently falling back to A Minor.
- **Accurate chord names** — dominant sevenths show as `7`, minor sevenths as `m7`; flat keys are spelled
  with flats (`Bbmaj7`, not `A#maj7`).
- **Honest estimates** — short/silent/metadata-only analyses are flagged instead of looking measured.
- **Smarter input handling** — recursive stem folders, `.song` files inside folders, corrupt stems skipped
  individually, bounce/master preferred over click tracks, project tempo respected everywhere.
- **Safer exports** — invalid tempo/empty chords rejected with a message; overwrite confirmation; errors
  shown in dialogs; one tempo clamp (40–240) across UI, MIDI and WAV.
- **Stabler UI** — background work no longer touches Tkinter directly; stale results are discarded.
- **Hardened `.song` reader** — size/count/depth limits, namespaced XML, junk tags no longer counted as tracks.
- **New: local AI backend** — Ollama/LM Studio/any OpenAI-compatible server, with Gemini and offline as
  fallbacks, model auto-detection and an in-app **Test AI**.
- **No key in the binary** — the release contains no API key; bring your own or stay offline.
- **Docs, tests, CI** — this manual, 78 automated tests, lint gate, PR checks.

---

## 16. Uninstall

1. Delete `SeebahDNA.exe` (and its folder).
2. Delete the `.env` file next to it if you saved an API key there.
3. If you used Ollama and no longer want it: uninstall Ollama, then delete the models
   (`%USERPROFILE%\.ollama\models` on Windows, `~/.ollama/models` elsewhere).

No registry entries, services, or background processes are installed by this app.

---

## 17. License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 hegamesibonaseri-arch.

Third-party components keep their own licenses: librosa (ISC), NumPy/SciPy/soundfile (BSD-3-Clause),
google-genai (Apache-2.0). The packaged `.exe` bundles them via PyInstaller.
