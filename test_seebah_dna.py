import os
import struct
import tempfile
import unittest
import zipfile
import numpy as np
import soundfile as sf

from analyzer import analyze_target
from studio_one_reader import read_studio_one_song
from midi_audio_exporter import (
    build_chord_progression,
    export_progression_midi,
    export_progression_preview_wav,
    export_session_pack,
)


class TestSeebahDNA(unittest.TestCase):
    def test_studio_one_song_metadata_extraction(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            song_path = os.path.join(tmpdir, "test_session.song")
            sample_xml = """<?xml version="1.0" encoding="UTF-8"?>
            <Song tempo="104.0" sampleRate="48000" timeSignature="4/4">
                <Tracks>
                    <AudioTrack name="Kick Sub" />
                    <InstrumentTrack name="MODO BASS 2" />
                    <AudioTrack name="Lead Vocal" />
                </Tracks>
            </Song>
            """
            with zipfile.ZipFile(song_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("document.xml", sample_xml.encode("utf-8"))

            meta = read_studio_one_song(song_path)
            self.assertEqual(meta["bpm"], 104.0)
            self.assertEqual(meta["sample_rate"], 48000)
            self.assertEqual(meta["time_signature"], "4/4")
            self.assertIn("Kick Sub", meta["tracks"])
            self.assertIn("MODO BASS 2", meta["tracks"])
            self.assertIn("Lead Vocal", meta["tracks"])

    def test_midi_and_wav_export(self):
        chords = build_chord_progression("A Minor", "sister")
        self.assertEqual(len(chords), 4)

        with tempfile.TemporaryDirectory() as tmpdir:
            mid_path = os.path.join(tmpdir, "idea_a.mid")
            wav_path = os.path.join(tmpdir, "idea_a_pad.wav")

            export_progression_midi(chords, bpm=106.0, out_mid_path=mid_path)
            export_progression_preview_wav(chords, bpm=106.0, out_wav_path=wav_path)

            self.assertTrue(os.path.exists(mid_path))
            with open(mid_path, "rb") as f:
                data = f.read()
            self.assertEqual(data[:4], b"MThd")
            self.assertIn(b"MTrk", data)
            self.assertIn(b"\xff\x2f\x00", data)

            self.assertTrue(os.path.exists(wav_path))
            audio, sr = sf.read(wav_path)
            self.assertEqual(sr, 44100)
            self.assertEqual(audio.ndim, 2)
            self.assertEqual(audio.shape[1], 2)
            self.assertGreater(audio.shape[0], 0)
            self.assertTrue(np.all(np.isfinite(audio)))

    def test_session_pack_export(self):
        chords = build_chord_progression("C Minor", "sister")
        dummy_dna = {
            "filename": "demo_track.wav",
            "key": "A Minor",
            "pocket_desc": "Balanced Rhythmic Swing",
            "stems_detected": ["Kick", "Sub Bass", "Guitar"],
            "progressions": {
                "idea_a": {"bpm": 106.0, "key": "C Minor", "chords": chords},
            },
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = os.path.join(tmpdir, "pack_out")
            paths = export_session_pack(
                dna=dummy_dna,
                idea_key="idea_a",
                full_blueprint_text="Sample blueprint text",
                user_notes="Test session pack",
                out_dir=out_dir,
            )
            for key in ("mid", "wav", "md", "txt"):
                self.assertTrue(os.path.exists(paths[key]), f"Missing {key} export")

    def test_session_pack_adjusted_bpm_and_midi_tempo(self):
        adjusted_bpm = 98.0
        expected_tempo_us = int(round(60_000_000 / adjusted_bpm))
        expected_tempo_bytes = b"\xff\x51\x03" + struct.pack(">I", expected_tempo_us)[1:]

        chords = build_chord_progression("A Minor", "contrast")
        adjusted_dna = {
            "filename": "sunset_pocket_bounce.wav",
            "key": "A Minor",
            "pocket_desc": "Balanced Rhythmic Swing with Clear Transient Pocket",
            "stems_detected": ["Kick_Sub_Bus.wav", "MODO_BASS_2_Warm.wav"],
            "progressions": {
                "idea_b": {"bpm": adjusted_bpm, "key": "E Minor", "chords": chords},
            },
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = os.path.join(tmpdir, "pack_98bpm")
            paths = export_session_pack(
                dna=adjusted_dna,
                idea_key="idea_b",
                full_blueprint_text="Adjusted BPM test blueprint",
                user_notes="Tempo offset -8 BPM test",
                out_dir=out_dir,
            )

            self.assertIn("98bpm", os.path.basename(paths["mid"]))
            self.assertIn("98bpm", os.path.basename(paths["wav"]))

            with open(paths["mid"], "rb") as f:
                midi_bytes = f.read()
            self.assertIn(expected_tempo_bytes, midi_bytes)

            with open(paths["md"], "r", encoding="utf-8") as f:
                md_text = f.read()
            self.assertIn("98.0 BPM", md_text)

    def test_silent_and_short_wav_analysis(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            short_silent_wav = os.path.join(tmpdir, "short_silent.wav")
            sr = 22050
            samples = np.zeros(int(0.5 * sr), dtype=np.float32)
            sf.write(short_silent_wav, samples, sr)

            dna = analyze_target(short_silent_wav)
            self.assertEqual(dna["key"], "A Minor")
            self.assertEqual(dna["crest_db"], 0.0)
            self.assertTrue(np.isfinite(dna["bpm"]))
            self.assertIn("idea_a", dna["progressions"])
            self.assertEqual(len(dna["progressions"]["idea_a"]["chords"]), 4)

    def test_studio_one_song_with_media_subfolder_audio(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            media_dir = os.path.join(tmpdir, "Media")
            os.makedirs(media_dir, exist_ok=True)

            bounce_wav = os.path.join(media_dir, "bounce_preview.wav")
            sr = 22050
            t = np.linspace(0, 2.5, int(2.5 * sr), endpoint=False)
            tone = 0.2 * np.sin(2 * np.pi * 220.0 * t).astype(np.float32)
            sf.write(bounce_wav, tone, sr)

            song_path = os.path.join(tmpdir, "project_with_media.song")
            sample_xml = """<?xml version="1.0" encoding="UTF-8"?>
            <Song tempo="112.0" sampleRate="48000">
                <Tracks>
                    <AudioTrack name="Bass Stem" />
                    <InstrumentTrack name="Pad Synth" />
                </Tracks>
            </Song>
            """
            with zipfile.ZipFile(song_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("document.xml", sample_xml.encode("utf-8"))

            dna = analyze_target(song_path)
            self.assertEqual(dna["bpm"], 112.0)
            self.assertIn("bounce_preview.wav", dna["filename"])
            self.assertIn("Bass Stem", dna["stems_detected"])
            self.assertIn("Pad Synth", dna["stems_detected"])


if __name__ == "__main__":
    unittest.main()
