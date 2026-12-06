# SEEBAH DNA — User Manual

**Version 1.1.2** · Windows desktop app (Python/Tkinter) · MIT licensed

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
10. [Frendo — AI music prompt pack](#10-frendo--ai-music-prompt-pack)
11. [Installing an AI backend ("the API")](#11-installing-an-ai-backend-the-api)
12. [Settings reference](#12-settings-reference)
13. [Privacy](#13-privacy)
14. [Troubleshooting](#14-troubleshooting)
15. [FAQ](#15-faq)
16. [What's new in 1.1.2](#16-whats-new-in-112)
17. [What's new in 1.0.1](#17-whats-new-in-101)
18. [Uninstall](#18-uninstall)
19. [License](#19-license)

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
6. Want an AI-generated version elsewhere? Press **Copy Frendo Prompt** and paste it into your music
   service — see [section 10](#10-frendo--ai-music-prompt-pack).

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
| **Frendo bar** | **Copy Frendo Prompt** and **Export Frendo .md** for the selected idea — text only, no audio generated. |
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
| **Copy Frendo Prompt** | The selected idea's Style / Exclude / Title / Structure block on the clipboard. |
| **Export Frendo .md** | That same block as a Markdown file for reference or sharing. |
| **Export Session Pack** | A folder `Seebah_DNA_<idea>_<bpm>bpm` with five files (below). |

**Session pack contents**

```
01_Idea_A_Sister_Groove_Chords_106bpm.mid
02_Idea_A_Sister_Groove_Pad_Sketch_106bpm.wav
03_Idea_A_Sister_Groove_Session_Sheet.md
04_Idea_A_Sister_Groove_Full_Blueprint.txt
05_Idea_A_Sister_Groove_Frendo_Prompts.md
```

The session sheet contains tempo, key, chord map, arrangement map, a track checklist (your detected stems
when available) and your producer notes. The Frendo file holds the paste-ready prompt pack for that idea.

If the target folder already contains files, the app asks before overwriting. Export errors (permissions,
disk full, no chords) are reported in a dialog instead of failing silently.

---

## 10. Frendo — AI music prompt pack

**Frendo** is the app's prompt builder. It converts the selected idea into four plain-text fields that
hosted AI music generators accept, so you can paste them instead of typing tags from scratch.

Frendo produces **text only**. It does not call, automate, or scrape any music service, does not log in
anywhere, and never uploads your audio. You copy the text and paste it into whatever service you use.

### The four fields

| Field | App limit | What goes in it |
| :--- | :--- | :--- |
| **Style** | 1,000 characters (target ≈300) | 8–15 comma-separated attribute tags: genre first, then key, tempo, low end, groove, instrumentation, vocal type, production. |
| **Exclude** | 1,000 characters | Bare nouns for things you do not want — `trap, EDM drops, distorted guitars, heavy autotune`. |
| **Title** | 100 characters | A short neutral working title built from the idea. Your source filename is stripped out. |
| **Lyrics / Structure** | 5,000 characters | Section tags only — `[Intro]`, `[Verse 1 | Lead Vocal]`, `[Chorus | Wide Harmonies]`. No lyric lines are written, so nothing imitates an existing song. |

A pack is shown for **Idea A / B / C** using the selected tempo offset, and section 3 of the blueprint
contains the same block inline.

### Copying and exporting

| Button | What happens |
| :--- | :--- |
| **Copy Frendo Prompt** | Puts the selected idea's Style / Exclude / Title / Structure block on the clipboard. |
| **Export Frendo .md** | Saves the block as `Frendo_Prompts_<idea>.md` (a `.txt` name works too). |
| **Export Session Pack** | Adds `05_<idea>_<bpm>bpm_Frendo_Prompts.md` next to the MIDI, WAV, sheet and blueprint. |

### How to use a pack

1. Analyze a track and pick an idea.
2. Press **Copy Frendo Prompt** (or export the file).
3. Paste each field into the matching box on your chosen service: Style → style prompt, Exclude → the
   negative/exclude field, Title → title, Lyrics → the lyrics or structure box.
4. Generate there, then bring the result back to your DAW. Seebah DNA does not receive or store it.

Keep the chord progression from the blueprint for your own playing — Frendo describes harmony, not a
melody, so nothing is transcribed from the reference track.

### What Frendo filters out

Every tag passes through a safety layer before it is printed:

- **Artist, band and producer names** from a built-in blocklist are dropped.
- **Imitation phrasing** ("in the style of", "sounds like", "… type beat") is dropped.
- **Your reference filename** and audio extensions are stripped, so a prompt never cites the source track.
- **Duplicate tags** are collapsed, and descriptors are always neutral attributes (genre, instrument,
  texture, production), never a person or a catalogue.
- **No voice cloning** and no lyric imitation: the lyrics field is section tags only.

If a tag you expected is missing, it was filtered as unsafe or as a duplicate — that is the safety layer
working, not a bug.

### Ownership and fair use

Whether you own, may monetise, or may distribute anything an AI music service generates is decided by
**that service's terms and your plan** — some tiers assign rights, others are personal-use only, and
remixes often stay non-commercial on every tier. Check the terms before you publish. Seebah DNA is not
affiliated with any AI music service; see [`NOTICE.md`](NOTICE.md) for the full statement.

---

## 11. Installing an AI backend ("the API")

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

## 12. Settings reference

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

## 13. Privacy

| Backend | What leaves your machine |
| :--- | :--- |
| Offline engine | Nothing |
| Local model (Ollama/LM Studio) | Nothing; the model runs on your PC |
| Gemini / remote endpoint | (Frendo never leaves the app — prompts are generated locally and only go where you paste them.) A text prompt: filename, mode, BPM, key, related keys, groove/balance/dynamics, band percentages, chord names, detected track names, and your producer notes. **Never the audio itself.** |

The app writes only: the `.env` file (settings), and files you explicitly export.

---

## 14. Troubleshooting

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
| App closes instantly with `TclError: bad screen distance` | A layout option was passed to a widget instead of `.pack()`; fixed in 1.1.2 — use the current release. |
| Bottom of the window is cut off | Fixed in 1.1.2 — the window clamps to your screen size now. |
| **Copy Frendo Prompt** says "No Analysis Yet" | Analyze a track first — Frendo builds from the current DNA. |
| A tag is missing from the Frendo prompt | It was filtered as an artist name, imitation phrasing, or duplicate. |

---

## 15. FAQ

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

**Is Frendo connected to Suno (or any other AI music service)?**
No. Frendo only writes text. It has no API integration, no login, and no automation of any music service,
and Seebah DNA is not affiliated with or endorsed by any of them — see [`NOTICE.md`](NOTICE.md).

**Can Frendo make a prompt that sounds like a specific artist?**
No, by design. Artist, band and producer names and imitation phrasing ("in the style of", "sounds like")
are filtered out, and the lyrics field is section tags only. Describe genre, instrumentation, mood and
production instead.

**Will Frendo write my lyrics?**
No. It writes the *structure* (section tags), which you fill with your own words.

**Does Frendo send my audio anywhere?**
No. Prompt generation is fully local and deterministic; nothing leaves the machine unless you paste it
somewhere yourself.

---

## 16. What's new in 1.1.2

**Fixes a crash on launch that affected every build since v1.0.1.**

- **Startup crash fixed** — one row of the AI controls passed `pady=(6, 0)` to the widget constructor
  instead of to `.pack()`. Tk reads that as the screen distance `"6 0"` and aborts with
  `TclError: bad screen distance "6 0"` before the window appears. The padding moved to the layout call.
- **Static GUI guards** — the test suite now parses `app.py` for layout options passed to widget
  constructors, so this class of crash fails CI instead of reaching a release.
- **Window fits small screens** — the window now clamps to the actual screen (with a 720×520 floor)
  instead of a fixed 980×880, so the export row is not hidden under the taskbar on 768 px-tall laptops.
- **GUI smoke test** — when a display is available the suite builds the real window, so a broken UI
  fails the build.

### 1.1.1

- **Prompt wording** — the optional AI co-producer prompt asks for *"Two Ready-to-Paste Prompt Sketches"*
  instead of a platform-branded section, so AI-written blueprints stay tool-neutral.
- **Docs accuracy** — test counts corrected.

### 1.1.0 — Frendo

- **New: Frendo — AI music prompt pack.** Every idea now comes with a paste-ready Style / Exclude / Title
  / Structure block, available via **Copy Frendo Prompt**, **Export Frendo .md**, the session pack, and
  section 3 of the blueprint.
- **Safety layer.** Artist blocklist, imitation-phrase filtering, reference-filename stripping, tag
  de-duplication and hard character limits run on every prompt (`prompt_safety.py`).
- **Instrumental-aware prompts.** When no vocal stems are detected the Style field drops singer tags, the
  Exclude field adds `vocals, singing`, and the structure becomes `[Intro | Instrumental]`.
- **Session packs are now five files** — the Frendo prompt pack ships alongside the MIDI, WAV, session
  sheet and blueprint.
- **Clear scope notice.** New [`NOTICE.md`](NOTICE.md) covers independence, trademarks, the no-API policy,
  ownership of AI output and the limits of the safety layer.
- **Local AI prompt guard.** The optional AI co-producer prompt now forbids naming or imitating real
  artists and songs.
- **Tests** grew from 78 to 98, including prompt-safety, limits, determinism and instrumental branches.

---

## 17. What's new in 1.0.1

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

## 18. Uninstall

1. Delete `SeebahDNA.exe` (and its folder).
2. Delete the `.env` file next to it if you saved an API key there.
3. If you used Ollama and no longer want it: uninstall Ollama, then delete the models
   (`%USERPROFILE%\.ollama\models` on Windows, `~/.ollama/models` elsewhere).

No registry entries, services, or background processes are installed by this app.

---

## 19. License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 hegamesibonaseri-arch.

Third-party components keep their own licenses: librosa (ISC), NumPy/SciPy/soundfile (BSD-3-Clause),
google-genai (Apache-2.0). The packaged `.exe` bundles them via PyInstaller.
