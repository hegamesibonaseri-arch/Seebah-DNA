import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

import ai_producer
import prompt_pack
from analyzer import analyze_target
from midi_audio_exporter import (
    MAX_BPM,
    MIN_BPM,
    export_progression_midi,
    export_progression_preview_wav,
    export_session_pack,
)
from settings import (
    AI_BASE_URL_ENV,
    AI_MODEL_ENV,
    APP_VERSION,
    DEFAULT_LOCAL_BASE_URL,
    ENV_KEY_NAME,
    ai_base_url,
    ai_model,
    load_saved_api_key,
    sanitize_api_key,
    save_settings,
)


def _initial_geometry(root, width: int = 980, height: int = 880) -> str:
    """Window size that always fits the screen it is opened on.

    Fixed 980x880 used to run off small laptop displays (and hid the export
    buttons under the taskbar). Clamp to the real screen, keeping a usable
    minimum so the layout does not collapse.
    """
    try:
        screen_w = int(root.winfo_screenwidth())
        screen_h = int(root.winfo_screenheight())
    except Exception:
        return f"{width}x{height}"
    if screen_w > 200:
        width = min(width, screen_w - 80)
    if screen_h > 200:
        height = min(height, screen_h - 120)
    return f"{max(width, 720)}x{max(height, 520)}"


class SeebahDNAApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"SEEBAH DNA v{APP_VERSION} — Song Analyzer & Creative Studio")
        self.root.geometry(_initial_geometry(self.root))
        self.root.minsize(780, 640)
        self.root.configure(bg="#0D1117")

        self.current_dna = None
        self.base_blueprint_text = ""
        self._banner_text = ""
        self._analysis_running = False
        self._analysis_token = 0
        self.selected_path = tk.StringVar(value="No audio file, Studio One .song, or stems folder selected")
        self.idea_choice_var = tk.StringVar(value="idea_a")
        self.tempo_offset_var = tk.IntVar(value=0)
        self.tempo_readout_var = tk.StringVar(value="Offset: 0 BPM")
        self.api_key_var = tk.StringVar(value=load_saved_api_key())
        self.ai_endpoint_var = tk.StringVar(value=ai_base_url() or DEFAULT_LOCAL_BASE_URL)
        self.ai_model_var = tk.StringVar(value=ai_model())
        self.ai_status_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Ready — Select a WAV/MP3, Studio One .song, or stems folder.")

        self._build_ui()
        self._refresh_ai_status()

    def _build_ui(self):
        BG_DARK = "#0D1117"
        BG_CARD = "#161B22"
        GOLD = "#D4AF37"
        TEXT_MAIN = "#F0F6FC"
        TEXT_MUTED = "#8B949E"

        header = tk.Frame(self.root, bg=BG_DARK, pady=12, padx=20)
        header.pack(fill="x")

        tk.Label(header, text=f"SEEBAH DNA {APP_VERSION}", font=("Courier New", 22, "bold"), fg=GOLD, bg=BG_DARK).pack(side="left")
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

        tk.Label(opts_card, text="2. CREATIVE NOTES & AI ASSISTANT (LOCAL MODEL OR GEMINI)", font=("Segoe UI", 9, "bold"), fg=GOLD, bg=BG_CARD).pack(anchor="w")

        self.notes_entry = tk.Entry(opts_card, bg="#0D1117", fg=TEXT_MAIN, insertbackground=GOLD, font=("Segoe UI", 10), relief="flat")
        self.notes_entry.pack(fill="x", pady=(4, 8), ipady=4)
        self.notes_entry.insert(0, "Keep the warm sub-bass and pocket, suggest fresh island/Afro-soul rhythms and chords")

        api_row = tk.Frame(opts_card, bg=BG_CARD)
        api_row.pack(fill="x")

        tk.Label(api_row, text="Gemini API Key (Optional):", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_CARD).pack(side="left")
        tk.Entry(api_row, textvariable=self.api_key_var, show="*", bg="#0D1117", fg=TEXT_MAIN, insertbackground=GOLD, font=("Segoe UI", 9), width=32, relief="flat").pack(side="left", padx=8, ipady=3)
        tk.Button(api_row, text="Save AI Settings", command=self.save_key, bg="#21262D", fg=GOLD, font=("Segoe UI", 8, "bold"), relief="flat", padx=10, pady=3, cursor="hand2").pack(side="left")

        ai_row = tk.Frame(opts_card, bg=BG_CARD)
        ai_row.pack(fill="x", pady=(6, 0))

        tk.Label(ai_row, text="Local AI endpoint:", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_CARD).pack(side="left")
        tk.Entry(ai_row, textvariable=self.ai_endpoint_var, bg="#0D1117", fg=TEXT_MAIN, insertbackground=GOLD, font=("Segoe UI", 9), width=26, relief="flat").pack(side="left", padx=6, ipady=3)

        tk.Label(ai_row, text="Model:", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_CARD).pack(side="left")
        tk.Entry(ai_row, textvariable=self.ai_model_var, bg="#0D1117", fg=TEXT_MAIN, insertbackground=GOLD, font=("Segoe UI", 9), width=16, relief="flat").pack(side="left", padx=6, ipady=3)

        tk.Button(ai_row, text="Test AI", command=self.test_ai, bg="#21262D", fg=TEXT_MAIN, font=("Segoe UI", 8, "bold"), relief="flat", padx=10, pady=3, cursor="hand2").pack(side="left")

        self.ai_status_lbl = tk.Label(opts_card, textvariable=self.ai_status_var, font=("Consolas", 8), fg=TEXT_MUTED, bg=BG_CARD, anchor="w")
        self.ai_status_lbl.pack(fill="x", pady=(4, 0))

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

        frendo_bar = tk.Frame(self.root, bg=BG_CARD, padx=14, pady=6, highlightbackground="#30363D", highlightthickness=1)
        frendo_bar.pack(fill="x", padx=20, pady=(2, 4))

        tk.Label(frendo_bar, text="Frendo — AI music prompt pack:", font=("Segoe UI", 9, "bold"), fg=GOLD, bg=BG_CARD).pack(side="left")
        tk.Label(
            frendo_bar,
            text="Style · Exclude · Title · Structure, ready to paste — text only, no audio generated",
            font=("Segoe UI", 8),
            fg=TEXT_MUTED,
            bg=BG_CARD,
        ).pack(side="left", padx=8)

        tk.Button(frendo_bar, text="Export Frendo .md", command=self.export_frendo, bg="#21262D", fg=TEXT_MAIN, font=("Segoe UI", 9), relief="flat", padx=10, pady=5, cursor="hand2").pack(side="right")
        tk.Button(frendo_bar, text="Copy Frendo Prompt", command=self.copy_frendo, bg="#21262D", fg=GOLD, font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5, cursor="hand2").pack(side="right", padx=(0, 4))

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
            "• AI: any OpenAI-compatible local model (Ollama/LM Studio), Gemini, or the offline engine — press Test AI.\n"
            "• Frendo turns each idea into a paste-ready prompt pack (Style / Exclude / Title / Structure).\n"
            "• Adjust Tempo Offset (-10 to +10 BPM) before exporting .MID, Pad .WAV, or a complete Session Pack.\n",
        )

        tk.Label(self.root, textvariable=self.status_var, bg="#161B22", fg=GOLD, font=("Segoe UI", 9), anchor="w", padx=20, pady=6).pack(fill="x", side="bottom")

    def _get_effective_bpm(self, base_bpm: float) -> float:
        """Tempo shown in the UI and written to exports (single clamp range)."""
        adjusted = float(base_bpm) + float(self.tempo_offset_var.get())
        return round(max(MIN_BPM, min(MAX_BPM, adjusted)), 1)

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
            self.output_box.insert("1.0", self._banner_text + header_prefix + self.base_blueprint_text)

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
        """Persist the Gemini key, local endpoint and model to `.env`."""
        key_val = sanitize_api_key(self.api_key_var.get())
        endpoint = self.ai_endpoint_var.get().strip()
        model = self.ai_model_var.get().strip()
        values = {
            ENV_KEY_NAME: key_val,
            AI_BASE_URL_ENV: "" if endpoint == DEFAULT_LOCAL_BASE_URL else endpoint,
            AI_MODEL_ENV: model,
        }
        if not any(values.values()):
            messagebox.showwarning("Nothing to Save", "Enter a Gemini API key, endpoint, or model first.")
            return
        try:
            saved_path = save_settings(values)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Save Error", f"Could not write .env:\n{exc}")
            return
        self._refresh_ai_status()
        messagebox.showinfo(
            "Seebah DNA",
            f"Settings saved to:\n{saved_path}\n\n"
            "Local endpoint and model are picked up on the next analysis.\n"
            "Note: stored in plain text on this machine; environment variables override this file.",
        )

    def _current_backend(self) -> dict:
        """Backend implied by the fields on screen.

        A custom endpoint always wins. With the default endpoint we fall back to
        auto-detection so having a Gemini key but no local server still works:
        auto picks whichever is actually available.
        """
        endpoint = self.ai_endpoint_var.get().strip()
        model = self.ai_model_var.get().strip()
        if endpoint and endpoint != DEFAULT_LOCAL_BASE_URL:
            return {"kind": "local", "base_url": endpoint, "model": model, "api_key": ""}

        backend = ai_producer.resolve_backend()
        if backend.get("kind") == "local" and model:
            backend = {**backend, "model": model}
        typed_key = sanitize_api_key(self.api_key_var.get())
        if backend.get("kind") == "gemini" and typed_key:
            backend = {**backend, "api_key": typed_key}
        return backend

    def _refresh_ai_status(self, probe: bool = False):
        backend = self._current_backend()
        text = "AI: " + ai_producer.describe_backend(backend)
        if probe:
            text += " · testing..."
        self.ai_status_var.set(text)

    def test_ai(self):
        """Probe the configured backend without blocking the UI."""
        backend = self._current_backend()
        self.ai_status_var.set("AI: testing " + ai_producer.describe_backend(backend) + " ...")

        def run():
            try:
                ok, message = ai_producer.probe_backend(backend)
            except Exception as exc:  # probe must never crash the UI thread
                ok, message = False, str(exc)
            self.root.after(0, lambda: self._show_probe_result(ok, message, backend))

        threading.Thread(target=run, daemon=True).start()

    def _show_probe_result(self, ok: bool, message: str, backend: dict):
        self.ai_status_var.set(("AI ready · " if ok else "AI unavailable · ") + ai_producer.describe_backend(backend))
        if ok:
            messagebox.showinfo("AI Assistant", message)
        else:
            messagebox.showwarning("AI Assistant", message)

    def copy_blueprint(self):
        content = self.output_box.get("1.0", tk.END).strip()
        if not content:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        self.status_var.set("Copied blueprint text to clipboard.")

    def _frendo_prompt_block(self) -> str:
        """Ready-to-paste Frendo block for the selected idea (empty if no DNA yet)."""
        if not self.current_dna:
            messagebox.showwarning("No Analysis Yet", "Analyze a track or .song file first.")
            return ""
        idea_key = self.idea_choice_var.get()
        try:
            pack = prompt_pack.build_idea_pack(self.current_dna, idea_key)
        except Exception as exc:
            messagebox.showerror("Frendo Error", f"Could not build the prompt pack:\n{exc}")
            return ""
        return prompt_pack.format_field_block(pack)

    def copy_frendo(self):
        block = self._frendo_prompt_block()
        if not block:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(block)
        self.status_var.set("Copied Frendo prompt (Style / Exclude / Title / Structure) to clipboard.")

    def export_frendo(self):
        block = self._frendo_prompt_block()
        if not block:
            return
        idea_key = self.idea_choice_var.get()
        save_path = filedialog.asksaveasfilename(
            defaultextension=".md",
            initialfile=f"Frendo_Prompts_{idea_key}.md",
            filetypes=[("Markdown File", "*.md"), ("Text File", "*.txt")],
        )
        if not save_path:
            return
        try:
            with open(save_path, "w", encoding="utf-8") as f:
                f.write("# FRENDO — AI Music Prompt Pack\n\n" + block + "\n")
        except OSError as exc:
            messagebox.showerror("Frendo Export Failed", f"Could not save the prompt pack:\n{exc}")
            return
        messagebox.showinfo("Frendo Prompt Exported", f"Saved prompt pack to:\n{save_path}")

    def run_analysis(self):
        target = self.selected_path.get()
        if not os.path.exists(target):
            messagebox.showwarning("No Selection", "Please select an audio file, .song file, or stems folder first.")
            return

        # Read every Tk value here, on the main thread; the worker only receives
        # plain strings. Re-entrant clicks are ignored while a job is running.
        if self._analysis_running:
            return
        self._analysis_running = True
        self._analysis_token += 1
        token = self._analysis_token
        notes = self.notes_entry.get()
        backend = self._current_backend()

        self.analyze_btn.config(state="disabled")
        self.status_var.set("Analyzing audio / Studio One metadata and building song blueprints...")
        self.ai_status_var.set("AI: " + ai_producer.describe_backend(backend))
        self.output_box.delete("1.0", tk.END)
        self.output_box.insert("1.0", "Extracting musical DNA... Please wait.\n")
        threading.Thread(
            target=self._worker, args=(target, notes, backend, token), daemon=True
        ).start()

    def _worker(self, target: str, notes: str, backend: dict, token: int):
        """Background analysis. Never touches Tk widgets; results go back via after()."""
        try:
            dna = analyze_target(target)
            source = ai_producer.describe_backend(backend)
            self.root.after(0, lambda: self._set_status_if_current(token, f"Writing song blueprints with {source}..."))
            result_text, meta = ai_producer.generate_ideas(dna, notes, backend=backend)
            self.root.after(0, lambda: self._display_result(dna, result_text, meta, token))
        except Exception as exc:
            # Bind the message now: `exc` is cleared when the except block ends,
            # so a lambda closing over it would raise NameError later.
            message = str(exc)
            self.root.after(0, lambda: self._display_error(message, token))

    def _set_status_if_current(self, token: int, message: str):
        if token == self._analysis_token:
            self.status_var.set(message)

    def _fallback_banner(self, dna: dict) -> str:
        reasons = dna.get("fallback_reasons") or []
        notes = dna.get("analysis_notes") or []
        lines: list[str] = []
        if dna.get("is_fallback") or reasons:
            lines.append("!! HEADS-UP — SOME VALUES ARE ESTIMATES, NOT MEASUREMENTS !!")
            lines.extend(f"  - {r}" for r in reasons)
        if notes:
            lines.append("Analysis notes:")
            lines.extend(f"  - {n}" for n in notes)
        if not lines:
            return ""
        return "\n".join(lines) + "\n\n"

    def _source_label(self, meta: dict) -> str:
        source = (meta or {}).get("source", "offline")
        model = (meta or {}).get("model")
        if source == "local":
            return f"local model ({model})" if model else "local model"
        if source == "gemini":
            return "Gemini"
        return "offline engine"

    def _display_result(self, dna: dict, text: str, meta: dict, token: int):
        if token != self._analysis_token:
            return  # a newer analysis superseded this one
        self._analysis_running = False
        self.current_dna = dna
        self.base_blueprint_text = text.strip()
        self._banner_text = self._fallback_banner(dna)
        self.output_box.delete("1.0", tk.END)
        self.output_box.insert("1.0", self._banner_text + self.base_blueprint_text)
        self.analyze_btn.config(state="normal")
        source_label = self._source_label(meta)
        if dna.get("is_fallback"):
            self.status_var.set(
                f"Analysis complete via {source_label} (estimated values — see the note at the top)."
            )
        else:
            self.status_var.set(f"Analysis complete via {source_label}.")
        errors = (meta or {}).get("errors") or []
        suffix = ""
        if errors:
            short_error = errors[0] if len(errors[0]) <= 90 else errors[0][:87] + "..."
            suffix = f"  |  AI unavailable: {short_error}"
        self.ai_status_var.set(
            "AI: " + ai_producer.describe_backend(self._current_backend()) + f"  |  last run: {source_label}{suffix}"
        )
        self._sync_active_tempo_banner()

    def _display_error(self, err: str, token: int):
        if token != self._analysis_token:
            return
        self._analysis_running = False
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
            try:
                export_progression_midi(prog["chords"], eff_bpm, save_path)
            except (OSError, ValueError) as exc:
                messagebox.showerror("MIDI Export Failed", f"Could not save the MIDI file:\n{exc}")
                return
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
            try:
                export_progression_preview_wav(prog["chords"], eff_bpm, save_path)
            except (OSError, ValueError) as exc:
                messagebox.showerror("WAV Export Failed", f"Could not save the WAV file:\n{exc}")
                return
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
            try:
                with open(save_path, "w", encoding="utf-8") as f:
                    f.write(content + "\n")
            except OSError as exc:
                messagebox.showerror("Export Failed", f"Could not save the blueprint:\n{exc}")
                return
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
        existing = [n for n in os.listdir(pack_dir) if os.path.isfile(os.path.join(pack_dir, n))] if os.path.isdir(pack_dir) else []
        if existing and not messagebox.askyesno(
            "Overwrite Session Pack?",
            f"'{os.path.basename(pack_dir)}' already contains {len(existing)} file(s).\n"
            "Replace them with this export?",
        ):
            self.status_var.set("Session pack export cancelled.")
            return

        content = self.output_box.get("1.0", tk.END).strip()
        try:
            files = export_session_pack(
                dna=adjusted_dna,
                idea_key=idea_key,
                full_blueprint_text=content,
                user_notes=self.notes_entry.get(),
                out_dir=pack_dir,
            )
        except (OSError, ValueError) as exc:
            messagebox.showerror("Session Pack Failed", f"Could not save the session pack:\n{exc}")
            return
        messagebox.showinfo(
            "Session Pack Exported",
            f"Saved 5 files ({eff_bpm} BPM) to:\n{pack_dir}\n\n"
            f"• {os.path.basename(files['mid'])}\n"
            f"• {os.path.basename(files['wav'])}\n"
            f"• {os.path.basename(files['md'])}\n"
            f"• {os.path.basename(files['txt'])}\n"
            f"• {os.path.basename(files['frendo'])}",
        )


if __name__ == "__main__":
    root = tk.Tk()
    app = SeebahDNAApp(root)
    root.mainloop()
