import os
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

from analyzer import build_all_progressions, get_related_keys
from midi_audio_exporter import (
    export_progression_midi,
    export_progression_preview_wav,
    export_session_pack,
)

MOCK_PRESETS = {
    "Island Afro-Soul Bounce (104 BPM, A Minor)": {
        "filename": "sunset_pocket_bounce.wav",
        "mode": "Single Track / Master (Mock)",
        "bpm": 104.0,
        "key": "A Minor",
        "related_keys": ["C Major", "E Minor", "D Minor"],
        "tempo_feel": "Mid-tempo Pocket (Afrobeats / Afro-Soul / Island Reggae Groove)",
        "pocket_desc": "Balanced Rhythmic Swing with Clear Transient Pocket",
        "syncopation_index": 1.32,
        "harmonic_pct": 58.5,
        "percussive_pct": 41.5,
        "crest_db": 10.4,
        "approx_lufs": -13.8,
        "bands": {
            "Sub (20-90Hz)": 31.0,
            "Low-Mid Warmth (90-400Hz)": 25.5,
            "Mid/Vocal Presence (400Hz-4kHz)": 29.5,
            "Highs/Air (4kHz+)": 14.0,
        },
        "stems_detected": [
            "Kick_Sub_Bus.wav",
            "Rimshot_Shaker_Groove.wav",
            "MODO_BASS_2_Warm.wav",
            "Acoustic_Strum_Layer.wav",
            "Pad_Swell_Atmosphere.wav",
            "Lead_Vocal_Main.wav",
        ],
    },
    "Studio One Session (.song Mock, 116 BPM, E Minor)": {
        "filename": "coastal_night_groove.song",
        "mode": "Studio One .song Session (Mock)",
        "bpm": 116.0,
        "key": "E Minor",
        "related_keys": ["G Major", "B Minor", "A Minor"],
        "tempo_feel": "Upbeat Dance / Afro-House / Tropical House Bounce",
        "pocket_desc": "Highly Syncopated / Bouncy Off-Beat Groove",
        "syncopation_index": 1.51,
        "harmonic_pct": 52.0,
        "percussive_pct": 48.0,
        "crest_db": 9.2,
        "approx_lufs": -12.6,
        "bands": {
            "Sub (20-90Hz)": 34.5,
            "Low-Mid Warmth (90-400Hz)": 23.0,
            "Mid/Vocal Presence (400Hz-4kHz)": 27.5,
            "Highs/Air (4kHz+)": 15.0,
        },
        "stems_detected": [
            "4x4 Kick",
            "Sub Anchor",
            "Conga & Rim Loop",
            "Pluck Synth",
            "Vocal Chop",
        ],
    },
}


def enrich_mock_dna(raw: dict) -> dict:
    """Add progressions to a preset using the same code path as a real analysis.

    The mock-up used to rebuild chord logic by hand, so it drifted from the app
    whenever the analyzer changed. It now shares build_all_progressions() and
    get_related_keys(), so preset output always matches real output.
    """
    dna = dict(raw)
    dna["related_keys"] = get_related_keys(dna["key"])
    dna["progressions"] = build_all_progressions(dna["bpm"], dna["related_keys"])
    return dna


def format_mock_blueprint(dna: dict, notes: str) -> str:
    pa = dna["progressions"]["idea_a"]
    pb = dna["progressions"]["idea_b"]
    pc = dna["progressions"]["idea_c"]
    ca = " -> ".join(c["name"] for c in pa["chords"])
    cb = " -> ".join(c["name"] for c in pb["chords"])
    cc = " -> ".join(c["name"] for c in pc["chords"])
    stems_str = ", ".join(dna["stems_detected"])
    note_line = f'\nProducer Focus Note: "{notes.strip()}"\n' if notes.strip() else ""

    return f"""====================================================================
SEEBAH DNA [MOCK-UP / SAMPLE DATA]
Source Profile: {dna['filename']} ({dna['mode']})
====================================================================
{note_line}
1. EXTRACTED SONIC FINGERPRINT
• Tempo & Groove: {dna['bpm']} BPM — {dna['tempo_feel']}
• Rhythmic Pocket: {dna['pocket_desc']} (Syncopation Index: {dna['syncopation_index']})
• Key Center: {dna['key']} (Next-Song Keys: {', '.join(dna['related_keys'])})
• Balance: {dna['harmonic_pct']}% Harmonic / {dna['percussive_pct']}% Percussive | Crest: {dna['crest_db']} dB
• Tracks / Stems: {stems_str}

2. THREE NEW SONG BLUEPRINTS
• IDEA A ("Sister Groove") — {pa['bpm']} BPM | {pa['key']} | Chords: {ca}
• IDEA B ("Contrast Shift") — {pb['bpm']} BPM | {pb['key']} | Chords: {cb}
• IDEA C ("Upbeat Crossover") — {pc['bpm']} BPM | {pc['key']} | Chords: {cc}
"""


class SeebahDNAMockup:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("SEEBAH DNA [MOCK-UP] — Desktop Preview")
        self.root.geometry("980x760")
        self.root.configure(bg="#0D1117")

        self.preset_var = tk.StringVar(value=list(MOCK_PRESETS.keys())[0])
        self.idea_var = tk.StringVar(value="idea_a")
        self.api_key_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="[MOCK-UP] Ready.")

        self.current_dna = enrich_mock_dna(MOCK_PRESETS[self.preset_var.get()])
        self._build_ui()
        self.render_blueprint()

    def _build_ui(self):
        BG_DARK = "#0D1117"
        BG_CARD = "#161B22"
        GOLD = "#D4AF37"
        TEXT_MAIN = "#F0F6FC"
        TEXT_MUTED = "#8B949E"

        header = tk.Frame(self.root, bg=BG_DARK, pady=12, padx=20)
        header.pack(fill="x")

        tk.Label(header, text="SEEBAH DNA [MOCK-UP]", font=("Courier New", 20, "bold"), fg=GOLD, bg=BG_DARK).pack(side="left")
        tk.Label(header, text="  |  Sample Preset Preview Mode", font=("Segoe UI", 10), fg=TEXT_MUTED, bg=BG_DARK).pack(side="left", pady=(6, 0))

        src_card = tk.Frame(self.root, bg=BG_CARD, padx=16, pady=10, highlightbackground="#30363D", highlightthickness=1)
        src_card.pack(fill="x", padx=20, pady=(0, 8))

        row1 = tk.Frame(src_card, bg=BG_CARD, pady=4)
        row1.pack(fill="x")

        tk.OptionMenu(row1, self.preset_var, *MOCK_PRESETS.keys(), command=self.on_preset_change).pack(side="left", padx=(0, 10))
        self.source_lbl = tk.Label(row1, text="", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_CARD)
        self.source_lbl.pack(side="left", padx=8)

        opts_card = tk.Frame(self.root, bg=BG_CARD, padx=16, pady=10, highlightbackground="#30363D", highlightthickness=1)
        opts_card.pack(fill="x", padx=20, pady=(0, 8))

        self.notes_entry = tk.Entry(opts_card, bg="#0D1117", fg=TEXT_MAIN, insertbackground=GOLD, font=("Segoe UI", 10), relief="flat")
        self.notes_entry.pack(fill="x", pady=(0, 8), ipady=4)
        self.notes_entry.insert(0, "Keep the warm sub-bass and pocket; test fresh chords and groove twists")

        act_bar = tk.Frame(self.root, bg=BG_DARK, padx=20, pady=4)
        act_bar.pack(fill="x")

        tk.Button(act_bar, text="GENERATE MOCK BLUEPRINT", command=self.render_blueprint, bg=GOLD, fg="#0D1117", font=("Segoe UI", 10, "bold"), relief="flat", padx=14, pady=6).pack(side="left")

        exp_grp = tk.Frame(act_bar, bg=BG_DARK)
        exp_grp.pack(side="right")

        for val, lbl in [("idea_a", "Idea A"), ("idea_b", "Idea B"), ("idea_c", "Idea C")]:
            tk.Radiobutton(exp_grp, text=lbl, variable=self.idea_var, value=val, command=self.update_status_chords, bg=BG_DARK, fg=TEXT_MAIN, selectcolor="#161B22", activebackground=BG_DARK, activeforeground=GOLD, font=("Segoe UI", 9)).pack(side="left", padx=2)

        tk.Button(exp_grp, text="Export .MID", command=self.do_export_mid, bg="#21262D", fg=GOLD, font=("Segoe UI", 9, "bold"), relief="flat", padx=9, pady=5).pack(side="left", padx=(6, 3))
        tk.Button(exp_grp, text="Export Pad .WAV", command=self.do_export_wav, bg="#21262D", fg=TEXT_MAIN, font=("Segoe UI", 9), relief="flat", padx=9, pady=5).pack(side="left", padx=(0, 3))
        tk.Button(exp_grp, text="Export .TXT", command=self.do_export_txt, bg="#21262D", fg=TEXT_MAIN, font=("Segoe UI", 9), relief="flat", padx=9, pady=5).pack(side="left", padx=(0, 3))
        tk.Button(exp_grp, text="Export Session Pack", command=self.do_export_pack, bg=GOLD, fg="#0D1117", font=("Segoe UI", 9, "bold"), relief="flat", padx=9, pady=5).pack(side="left")

        out_frame = tk.Frame(self.root, bg=BG_DARK, padx=20, pady=8)
        out_frame.pack(fill="both", expand=True)

        self.output_box = scrolledtext.ScrolledText(out_frame, bg="#090D12", fg=TEXT_MAIN, font=("Consolas", 10), wrap="word", relief="flat", padx=14, pady=14, highlightbackground="#30363D", highlightthickness=1)
        self.output_box.pack(fill="both", expand=True)

        tk.Label(self.root, textvariable=self.status_var, bg="#161B22", fg=GOLD, font=("Segoe UI", 9), anchor="w", padx=20, pady=6).pack(fill="x", side="bottom")

    def on_preset_change(self, selection: str):
        self.current_dna = enrich_mock_dna(MOCK_PRESETS[selection])
        self.source_lbl.config(text=f"File: {self.current_dna['filename']}")
        self.render_blueprint()

    def update_status_chords(self):
        prog = self.current_dna["progressions"][self.idea_var.get()]
        seq = " -> ".join(c["name"] for c in prog["chords"])
        self.status_var.set(f"[MOCK-UP] {self.idea_var.get().upper()}: {prog['bpm']} BPM | {prog['key']} | Chords: {seq}")

    def render_blueprint(self):
        self.source_lbl.config(text=f"File: {self.current_dna['filename']}")
        text = format_mock_blueprint(self.current_dna, self.notes_entry.get())
        self.output_box.delete("1.0", tk.END)
        self.output_box.insert("1.0", text)
        self.update_status_chords()

    def _active_prog(self) -> dict:
        return self.current_dna["progressions"][self.idea_var.get()]

    def do_export_mid(self):
        prog = self._active_prog()
        out = filedialog.asksaveasfilename(defaultextension=".mid", initialfile=f"Mock_{self.idea_var.get()}_{int(prog['bpm'])}bpm.mid")
        if out:
            export_progression_midi(prog["chords"], prog["bpm"], out)
            messagebox.showinfo("Exported", f"Saved mock MIDI:\n{out}")

    def do_export_wav(self):
        prog = self._active_prog()
        out = filedialog.asksaveasfilename(defaultextension=".wav", initialfile=f"Mock_{self.idea_var.get()}_pad.wav")
        if out:
            export_progression_preview_wav(prog["chords"], prog["bpm"], out)
            messagebox.showinfo("Exported", f"Saved mock pad WAV:\n{out}")

    def do_export_txt(self):
        out = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="Mock_Seebah_DNA_Blueprint.txt")
        if out:
            with open(out, "w", encoding="utf-8") as f:
                f.write(self.output_box.get("1.0", tk.END).strip() + "\n")
            messagebox.showinfo("Exported", f"Saved mock blueprint:\n{out}")

    def do_export_pack(self):
        prog = self._active_prog()
        base = filedialog.askdirectory(title="Select Folder for Mock Session Pack")
        if not base:
            return
        pack_dir = os.path.join(base, f"Mock_SessionPack_{self.idea_var.get()}_{int(round(prog['bpm']))}bpm")
        files = export_session_pack(
            dna=self.current_dna,
            idea_key=self.idea_var.get(),
            full_blueprint_text=self.output_box.get("1.0", tk.END).strip(),
            user_notes=self.notes_entry.get(),
            out_dir=pack_dir,
        )
        messagebox.showinfo("Session Pack Exported", f"Created mock pack in:\n{pack_dir}\nFiles: {len(files)}")


if __name__ == "__main__":
    root = tk.Tk()
    app = SeebahDNAMockup(root)
    root.mainloop()
