import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
from analyzer import analyze_target, generate_offline_ideas
from midi_audio_exporter import (
    export_progression_midi,
    export_progression_preview_wav,
    export_session_pack,
)

try:
    from build_secrets import BUNDLED_GEMINI_API_KEY
except ImportError:
    BUNDLED_GEMINI_API_KEY = ""


def _app_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _env_file_path() -> str:
    return os.path.join(_app_base_dir(), ".env")


def load_saved_api_key() -> str:
    env_path = _env_file_path()
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    stripped = line.strip()
                    if stripped.startswith("GEMINI_API_KEY="):
                        val = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                        if val:
                            return val
        except OSError:
            pass
    return os.environ.get("GEMINI_API_KEY", "") or BUNDLED_GEMINI_API_KEY


def save_api_key_to_env(key: str) -> str:
    clean_key = key.strip().replace("\r", "").replace("\n", "")
    env_path = _env_file_path()
    with open(env_path, "w", encoding="utf-8") as f:
        f.write(f"GEMINI_API_KEY={repr(clean_key)}\n")
    return env_path


def call_gemini_producer(dna: dict, user_notes: str, api_key: str) -> str:
    from google import genai

    client = genai.Client(api_key=api_key.strip())
    stems_info = (
        f"Detected Stems/Tracks: {', '.join(dna['stems_detected'])}"
        if dna.get("stems_detected")
        else "Mode: Full Stereo Mix / Master"
    )
    prog_summary = {
        k: {
            "bpm": v["bpm"],
            "key": v["key"],
            "chords": [c["name"] for c in v["chords"]],
        }
        for k, v in dna.get("progressions", {}).items()
    }

    prompt = f"""
You are a music producer and creative director. Analyze the extracted DNA of my song and give me
3 fresh, concrete song creation blueprints in a similar genre and sonic universe so I can produce
my next track without repeating myself.

EXTRACTED DNA:
- Source: {dna['filename']} ({dna.get('mode', '')})
- {stems_info}
- Tempo: {dna['bpm']} BPM ({dna['tempo_feel']})
- Key: {dna['key']} (Related keys: {', '.join(dna['related_keys'])})
- Groove: {dna['pocket_desc']} (Syncopation Index: {dna['syncopation_index']})
- Balance: {dna['harmonic_pct']}% Harmonic / {dna['percussive_pct']}% Percussive
- Dynamics: Crest {dna['crest_db']} dB | Approx Loudness {dna['approx_lufs']} LUFS
- Frequency Bands: {dna['bands']}
- Suggested Chord Progressions: {prog_summary}

PRODUCER NOTES:
{user_notes if user_notes.strip() else "Keep raw emotion, groove, and swag; suggest fresh rhythms, chords, and layers."}

Provide:
1. Quick Diagnosis of Signature Sound
2. Three New Song Blueprints (Title idea, BPM & Key, Drum/Groove twist, Instruments/VST layers, Chord Progression, Section Arrangement)
3. Vocal Melody & Lyrical Cadence Ideas
4. Two Ready-to-Paste Suno / Sketch Prompts
"""
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    return response.text


class SeebahDNAApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("SEEBAH DNA — Song Analyzer & Creative Studio")
        self.root.geometry("980x830")
        self.root.minsize(780, 640)
        self.root.configure(bg="#0D1117")

        self.current_dna = None
        self.base_blueprint_text = ""
        self.selected_path = tk.StringVar(value="No audio file, Studio One .song, or stems folder selected")
        self.idea_choice_var = tk.StringVar(value="idea_a")
        self.tempo_offset_var = tk.IntVar(value=0)
        self.tempo_readout_var = tk.StringVar(value="Offset: 0 BPM")
        self.api_key_var = tk.StringVar(value=load_saved_api_key())
        self.status_var = tk.StringVar(value="Ready — Select a WAV/MP3, Studio One .song, or stems folder.")

        self._build_ui()

    def _build_ui(self):
        BG_DARK = "#0D1117"
        BG_CARD = "#161B22"
        GOLD = "#D4AF37"
        TEXT_MAIN = "#F0F6FC"
        TEXT_MUTED = "#8B949E"

        header = tk.Frame(self.root, bg=BG_DARK, pady=12, padx=20)
        header.pack(fill="x")

        tk.Label(header, text="SEEBAH DNA", font=("Courier New", 22, "bold"), fg=GOLD, bg=BG_DARK).pack(side="left")
        tk.Label(
            header,
            text="  |  Audio DNA, Studio One .song Reader & MIDI/WAV Sketch Exporter",
            font=("Segoe UI", 10),
            fg=TEXT_MUTED,
            bg=BG_DARK,
        ).pack(side="left", pady=(7, 0))

        file_card = tk.Frame(self.root, bg=BG_CARD, padx=16, pady=10, highlightbackground="#30363D", highlightthickness=1)
        file_card.pack(fill="x", padx=20, pady=(0, 8))

        tk.Label(
            file_card,
            text="1. SELECT AUDIO FILE, STUDIO ONE .SONG FILE, OR STEMS FOLDER",
            font=("Segoe UI", 9, "bold"),
            fg=GOLD,
            bg=BG_CARD,
        ).pack(anchor="w")

        btn_row = tk.Frame(file_card, bg=BG_CARD, pady=6)
        btn_row.pack(fill="x")

        tk.Button(
            btn_row,
            text="Select Audio / .song",
            command=self.pick_file,
            bg=GOLD,
            fg="#0D1117",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            btn_row,
            text="Select Stems Folder",
            command=self.pick_folder,
            bg="#21262D",
            fg=TEXT_MAIN,
            font=("Segoe UI", 9),
            relief="flat",
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(side="left", padx=(0, 12))

        tk.Label(btn_row, textvariable=self.selected_path, font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_CARD).pack(side="left")

        opts_card = tk.Frame(self.root, bg=BG_CARD, padx=16, pady=10, highlightbackground="#30363D", highlightthickness=1)
        opts_card.pack(fill="x", padx=20, pady=(0, 8))

        tk.Label(opts_card, text="2. CREATIVE NOTES & OPTIONAL GEMINI API KEY", font=("Segoe UI", 9, "bold"), fg=GOLD, bg=BG_CARD).pack(anchor="w")

        self.notes_entry = tk.Entry(opts_card, bg="#0D1117", fg=TEXT_MAIN, insertbackground=GOLD, font=("Segoe UI", 10), relief="flat")
        self.notes_entry.pack(fill="x", pady=(4, 8), ipady=4)
        self.notes_entry.insert(0, "Keep the warm sub-bass and pocket, suggest fresh island/Afro-soul rhythms and chords")

        api_row = tk.Frame(opts_card, bg=BG_CARD)
        api_row.pack(fill="x")

        tk.Label(api_row, text="Gemini API Key (Optional):", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_CARD).pack(side="left")
        tk.Entry(api_row, textvariable=self.api_key_var, show="*", bg="#0D1117", fg=TEXT_MAIN, insertbackground=GOLD, font=("Segoe UI", 9), width=32, relief="flat").pack(side="left", padx=8, ipady=3)
        tk.Button(api_row, text="Save Key", command=self.save_key, bg="#21262D", fg=GOLD, font=("Segoe UI", 8, "bold"), relief="flat", padx=10, pady=3, cursor="hand2").pack(side="left")

        action_bar = tk.Frame(self.root, bg=BG_DARK, padx=20, pady=4)
        action_bar.pack(fill="x")

        self.analyze_btn = tk.Button(
            action_bar,
            text="ANALYZE & GENERATE IDEAS",
            command=self.run_analysis,
            bg=GOLD,
            fg="#0D1117",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=16,
            pady=7,
            cursor="hand2",
        )
        self.analyze_btn.pack(side="left")

        tk.Button(
            action_bar,
            text="Copy Blueprint",
            command=self.copy_blueprint,
            bg="#21262D",
            fg=TEXT_MAIN,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=12,
            pady=7,
            cursor="hand2",
        ).pack(side="right")

        export_bar = tk.Frame(self.root, bg=BG_CARD, padx=14, pady=6, highlightbackground="#30363D", highlightthickness=1)
        export_bar.pack(fill="x", padx=20, pady=(4, 4))

        tk.Label(export_bar, text="Blueprint:", font=("Segoe UI", 9, "bold"), fg=GOLD, bg=BG_CARD).pack(side="left", padx=(0, 4))
        for val, lbl in [("idea_a", "Idea A"), ("idea_b", "Idea B"), ("idea_c", "Idea C")]:
            tk.Radiobutton(
                export_bar,
                text=lbl,
                variable=self.idea_choice_var,
                value=val,
                command=self._on_tempo_change,
                bg=BG_CARD,
                fg=TEXT_MAIN,
                selectcolor="#0D1117",
                activebackground=BG_CARD,
                activeforeground=GOLD,
                font=("Segoe UI", 9),
            ).pack(side="left", padx=3)

        tk.Button(export_bar, text="Export Session Pack", command=self.export_pack, bg=GOLD, fg="#0D1117", font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5, cursor="hand2").pack(side="right")
        tk.Button(export_bar, text="Export .TXT", command=self.export_blueprint, bg="#21262D", fg=TEXT_MAIN, font=("Segoe UI", 9), relief="flat", padx=10, pady=5, cursor="hand2").pack(side="right", padx=(0, 4))
        tk.Button(export_bar, text="Export Pad .WAV", command=self.export_wav, bg="#21262D", fg=TEXT_MAIN, font=("Segoe UI", 9), relief="flat", padx=10, pady=5, cursor="hand2").pack(side="right", padx=(0, 4))
        tk.Button(export_bar, text="Export .MID", command=self.export_midi, bg="#21262D", fg=GOLD, font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5, cursor="hand2").pack(side="right", padx=(0, 4))

        tempo_bar = tk.Frame(self.root, bg=BG_CARD, padx=14, pady=6, highlightbackground="#30363D", highlightthickness=1)
        tempo_bar.pack(fill="x", padx=20, pady=(2, 4))

        tk.Label(tempo_bar, text="Tempo Offset (-10 to +10 BPM):", font=("Segoe UI", 9, "bold"), fg=GOLD, bg=BG_CARD).pack(side="left")

        tk.Scale(
            tempo_bar,
            from_=-10,
            to=10,
            resolution=1,
            orient="horizontal",
            variable=self.tempo_offset_var,
            command=lambda _val: self._on_tempo_change(),
            bg=BG_CARD,
            fg=TEXT_MAIN,
            highlightthickness=0,
            troughcolor="#0D1117",
            activebackground=GOLD,
            length=190,
        ).pack(side="left", padx=10)

        tk.Label(tempo_bar, textvariable=self.tempo_readout_var, font=("Consolas", 9, "bold"), fg=GOLD, bg=BG_CARD).pack(side="left", padx=(4, 10))

        tk.Button(
            tempo_bar,
            text="Reset 0",
            command=self.reset_tempo_offset,
            bg="#21262D",
            fg=TEXT_MAIN,
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=10,
            pady=3,
            cursor="hand2",
        ).pack(side="left")

        out_frame = tk.Frame(self.root, bg=BG_DARK, padx=20, pady=8)
        out_frame.pack(fill="both", expand=True)

        self.output_box = scrolledtext.ScrolledText(
            out_frame,
            bg="#090D12",
            fg=TEXT_MAIN,
            font=("Consolas", 10),
            wrap="word",
            relief="flat",
            padx=14,
            pady=14,
            highlightbackground="#30363D",
            highlightthickness=1,
        )
        self.output_box.pack(fill="both", expand=True)
        self.output_box.insert(
            "1.0",
            "SEEBAH DNA Ready.\n\n"
            "• Supports WAV, MP3, FLAC, AIFF, multi-stem folders, and PreSonus Studio One .song / .dawproject files.\n"
            "• Adjust Tempo Offset (-10 to +10 BPM) before exporting .MID, Pad .WAV, or a complete Session Pack.\n",
        )

        tk.Label(self.root, textvariable=self.status_var, bg="#161B22", fg=GOLD, font=("Segoe UI", 9), anchor="w", padx=20, pady=6).pack(fill="x", side="bottom")

    def _get_effective_bpm(self, base_bpm: float) -> float:
        adjusted = float(base_bpm) + float(self.tempo_offset_var.get())
        return round(max(50.0, min(220.0, adjusted)), 1)

    def _sync_active_tempo_banner(self):
        offset = int(self.tempo_offset_var.get())
        sign = f"+{offset}" if offset > 0 else f"{offset}"
        prog = self._get_selected_progression(quiet=True)
        if not prog:
            self.tempo_readout_var.set(f"Offset: {sign} BPM")
            return

        eff = self._get_effective_bpm(prog["bpm"])
        chords_str = " -> ".join(c["name"] for c in prog.get("chords", []))
        self.tempo_readout_var.set(f"Offset: {sign} BPM -> {eff} BPM")
        self.status_var.set(
            f"Active {self.idea_choice_var.get().upper()}: {eff} BPM ({prog['key']}) | Chords: {chords_str}"
        )

        if self.base_blueprint_text:
            header_prefix = (
                f"[ACTIVE EXPORT TEMPO: {eff} BPM (Base {prog['bpm']} BPM, Offset {sign} BPM) | "
                f"{self.idea_choice_var.get().upper()} ({prog['key']})]\n\n"
            )
            self.output_box.delete("1.0", tk.END)
            self.output_box.insert("1.0", header_prefix + self.base_blueprint_text)

    def _on_tempo_change(self):
        self._sync_active_tempo_banner()

    def reset_tempo_offset(self):
        self.tempo_offset_var.set(0)
        self._sync_active_tempo_banner()

    def pick_file(self):
        path = filedialog.askopenfilename(
            title="Select Audio Track or Studio One Session",
            filetypes=[
                ("Audio & Studio One Sessions", "*.wav *.mp3 *.flac *.aiff *.ogg *.song *.dawproject"),
                ("All Files", "*.*"),
            ],
        )
        if path:
            self.selected_path.set(path)

    def pick_folder(self):
        folder = filedialog.askdirectory(title="Select Studio One Stems Folder")
        if folder:
            self.selected_path.set(folder)

    def save_key(self):
        key_val = self.api_key_var.get().strip()
        if not key_val:
            messagebox.showwarning("Empty Key", "Enter a Gemini API key before saving.")
            return
        try:
            saved_path = save_api_key_to_env(key_val)
            messagebox.showinfo("Seebah DNA", f"API key saved to:\n{saved_path}")
        except OSError as exc:
            messagebox.showerror("Save Error", f"Could not save .env file:\n{exc}")

    def copy_blueprint(self):
        content = self.output_box.get("1.0", tk.END).strip()
        if not content:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        self.status_var.set("Copied blueprint text to clipboard.")

    def run_analysis(self):
        target = self.selected_path.get()
        if not os.path.exists(target):
            messagebox.showwarning("No Selection", "Please select an audio file, .song file, or stems folder first.")
            return

        self.analyze_btn.config(state="disabled")
        self.status_var.set("Analyzing audio / Studio One metadata and building song blueprints...")
        self.output_box.delete("1.0", tk.END)
        self.output_box.insert("1.0", "Extracting musical DNA... Please wait.\n")
        threading.Thread(target=self._worker, args=(target,), daemon=True).start()

    def _worker(self, target: str):
        try:
            dna = analyze_target(target)
            self.current_dna = dna
            notes = self.notes_entry.get()
            api_key = self.api_key_var.get().strip()

            if api_key:
                self.root.after(0, lambda: self.status_var.set("Generating AI co-producer ideas via Gemini..."))
                try:
                    result_text = call_gemini_producer(dna, notes, api_key)
                except Exception as ai_err:
                    result_text = f"[Gemini API Note: {ai_err} — Using Offline Engine]\n\n" + generate_offline_ideas(dna, notes)
            else:
                result_text = generate_offline_ideas(dna, notes)

            self.root.after(0, lambda: self._display_result(result_text))
        except Exception as e:
            self.root.after(0, lambda: self._display_error(str(e)))

    def _display_result(self, text: str):
        self.base_blueprint_text = text.strip()
        self.output_box.delete("1.0", tk.END)
        self.output_box.insert("1.0", self.base_blueprint_text)
        self.analyze_btn.config(state="normal")
        self._sync_active_tempo_banner()

    def _display_error(self, err: str):
        self.analyze_btn.config(state="normal")
        self.status_var.set("Error during analysis.")
        messagebox.showerror("Analysis Error", err)

    def _get_selected_progression(self, quiet: bool = False) -> dict | None:
        if not self.current_dna or "progressions" not in self.current_dna:
            if not quiet:
                messagebox.showwarning("No Analysis Yet", "Analyze a track or .song file first.")
            return None
        return self.current_dna["progressions"].get(self.idea_choice_var.get())

    def export_midi(self):
        prog = self._get_selected_progression()
        if not prog:
            return
        eff_bpm = self._get_effective_bpm(prog["bpm"])
        save_path = filedialog.asksaveasfilename(
            defaultextension=".mid",
            initialfile=f"Seebah_DNA_{self.idea_choice_var.get()}_{int(round(eff_bpm))}bpm.mid",
            filetypes=[("Standard MIDI File", "*.mid")],
        )
        if save_path:
            export_progression_midi(prog["chords"], eff_bpm, save_path)
            messagebox.showinfo("MIDI Exported", f"Saved chord MIDI ({eff_bpm} BPM) to:\n{save_path}")

    def export_wav(self):
        prog = self._get_selected_progression()
        if not prog:
            return
        eff_bpm = self._get_effective_bpm(prog["bpm"])
        save_path = filedialog.asksaveasfilename(
            defaultextension=".wav",
            initialfile=f"Seebah_DNA_{self.idea_choice_var.get()}_{int(round(eff_bpm))}bpm_pad_sketch.wav",
            filetypes=[("WAV Audio", "*.wav")],
        )
        if save_path:
            export_progression_preview_wav(prog["chords"], eff_bpm, save_path)
            messagebox.showinfo("Preview WAV Exported", f"Saved warm pad sketch ({eff_bpm} BPM) to:\n{save_path}")

    def export_blueprint(self):
        content = self.output_box.get("1.0", tk.END).strip()
        if not content:
            return
        save_path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile="Seebah_DNA_Song_Ideas.txt",
            filetypes=[("Text File", "*.txt"), ("Markdown File", "*.md")],
        )
        if save_path:
            with open(save_path, "w", encoding="utf-8") as f:
                f.write(content + "\n")
            messagebox.showinfo("Exported", f"Saved blueprint to:\n{save_path}")

    def export_pack(self):
        prog = self._get_selected_progression()
        if not prog:
            return
        base_dir = filedialog.askdirectory(title="Select Folder to Save Seebah DNA Session Pack")
        if not base_dir:
            return
        idea_key = self.idea_choice_var.get()
        eff_bpm = self._get_effective_bpm(prog["bpm"])

        adjusted_dna = dict(self.current_dna)
        adjusted_progs = dict(self.current_dna.get("progressions", {}))
        adjusted_progs[idea_key] = {**prog, "bpm": eff_bpm}
        adjusted_dna["progressions"] = adjusted_progs

        pack_dir = os.path.join(base_dir, f"Seebah_DNA_{idea_key}_{int(round(eff_bpm))}bpm")
        content = self.output_box.get("1.0", tk.END).strip()
        files = export_session_pack(
            dna=adjusted_dna,
            idea_key=idea_key,
            full_blueprint_text=content,
            user_notes=self.notes_entry.get(),
            out_dir=pack_dir,
        )
        messagebox.showinfo(
            "Session Pack Exported",
            f"Saved 4 files ({eff_bpm} BPM) to:\n{pack_dir}\n\n"
            f"• {os.path.basename(files['mid'])}\n"
            f"• {os.path.basename(files['wav'])}\n"
            f"• {os.path.basename(files['md'])}\n"
            f"• {os.path.basename(files['txt'])}",
        )


if __name__ == "__main__":
    root = tk.Tk()
    app = SeebahDNAApp(root)
    root.mainloop()
