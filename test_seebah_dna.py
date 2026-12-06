import os
import struct
import tempfile
import unittest
import zipfile
import numpy as np
import soundfile as sf

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pathlib

import ai_producer
import prompt_pack
import prompt_safety
import settings
import studio_one_reader
from analyzer import (
    FALLBACK_KEY,
    MAJOR_PROFILE,
    MINOR_PROFILE,
    analyze_audio_file,
    analyze_target,
    estimate_key,
    generate_offline_ideas,
    get_related_keys,
)
from studio_one_reader import read_studio_one_song
from midi_audio_exporter import (
    NOTE_NAMES_FLAT,
    NOTE_NAMES_SHARP,
    build_chord_progression,
    export_progression_midi,
    export_progression_preview_wav,
    export_session_pack,
    parse_key,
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



class TestKeyHandling(unittest.TestCase):
    """Regression tests for flat-key support and chord spelling."""

    def test_parse_key_accepts_spaced_and_compact_forms(self):
        cases = {
            "A Minor": (9, True),
            "A min": (9, True),
            "Amin": (9, True),
            "Am": (9, True),
            "C Major": (0, False),
            "C maj": (0, False),
            "C": (0, False),
            "Bb Major": (10, False),
            "Bb": (10, False),
            "Eb Minor": (3, True),
            "Ebm": (3, True),
            "F#m": (6, True),
            "F# Minor": (6, True),
        }
        for key, expected in cases.items():
            with self.subTest(key=key):
                self.assertEqual(parse_key(key), expected)

    def test_parse_key_rejects_junk_and_defaults_to_a_minor(self):
        for key in ("", "Garbage", "A Minor Extra", "H Major", None):
            with self.subTest(key=key):
                self.assertEqual(parse_key(key), (9, True))

    def test_flat_keys_get_correct_relatives(self):
        self.assertEqual(get_related_keys("Bb Major"), ["G Minor", "F Major", "Eb Major"])
        self.assertEqual(get_related_keys("Eb Minor"), ["Gb Major", "Bb Minor", "Ab Minor"])
        self.assertEqual(get_related_keys("Db Major"), ["Bb Minor", "Ab Major", "Gb Major"])

    def test_related_keys_are_distinct_for_every_key(self):
        roots = [f"{n} Major" for n in NOTE_NAMES_SHARP] + [f"{n} Minor" for n in NOTE_NAMES_SHARP]
        for key in roots:
            with self.subTest(key=key):
                related = get_related_keys(key)
                self.assertEqual(len(related), 3)
                self.assertEqual(len(set(related)), 3)
                self.assertNotIn(key, related)

    def test_chord_progression_matches_requested_key_and_mode(self):
        for root in range(12):
            for is_minor in (False, True):
                key = f"{NOTE_NAMES_SHARP[root]} {'Minor' if is_minor else 'Major'}"
                with self.subTest(key=key):
                    chords = build_chord_progression(key)
                    self.assertEqual(len(chords), 4)
                    first = chords[0]
                    self.assertEqual(first["midi_notes"][0] % 12, root)
                    if is_minor:
                        self.assertTrue(first["name"].endswith("m7"), first["name"])
                        self.assertEqual(first["midi_notes"][1] - first["midi_notes"][0], 3)
                    else:
                        self.assertTrue(first["name"].endswith("maj7"), first["name"])
                        self.assertEqual(first["midi_notes"][1] - first["midi_notes"][0], 4)

    def test_dominant_sevenths_are_named_not_maj7(self):
        self.assertEqual([c["name"] for c in build_chord_progression("C Major")], ["Cmaj7", "G7", "Am7", "Fmaj7"])
        self.assertEqual([c["name"] for c in build_chord_progression("D Minor")], ["Dm7", "Bbmaj7", "Fmaj7", "C7"])
        for chord in build_chord_progression("A Minor"):
            name = chord["name"]
            third = chord["midi_notes"][1] - chord["midi_notes"][0]
            seventh = chord["midi_notes"][3] - chord["midi_notes"][0]
            if third == 4 and seventh == 10:
                self.assertTrue(name.endswith("7") and not name.endswith("maj7"), name)

    def test_flat_key_signatures_use_flat_spelling(self):
        # D Minor has one flat in its signature, so the bVI is Bb, not A#.
        self.assertEqual(build_chord_progression("D Minor")[1]["name"], "Bbmaj7")
        self.assertEqual(build_chord_progression("G Minor")[1]["name"], "Ebmaj7")

    def test_flat_keys_are_spelled_with_flats(self):
        for key, root_name in (("Bb Major", "Bb"), ("Eb Minor", "Eb"), ("Db Major", "Db")):
            with self.subTest(key=key):
                chords = build_chord_progression(key)
                self.assertTrue(chords[0]["name"].startswith(root_name), chords[0]["name"])
                for chord in chords:
                    self.assertNotIn("#", chord["name"])

    def test_chord_roots_stay_within_one_octave(self):
        for root in range(12):
            for is_minor in (False, True):
                key = f"{NOTE_NAMES_FLAT[root]} {'Minor' if is_minor else 'Major'}"
                with self.subTest(key=key):
                    roots = [c["midi_notes"][0] for c in build_chord_progression(key)]
                    self.assertEqual(len(roots), 4)
                    self.assertGreaterEqual(min(roots), 48)
                    self.assertLessEqual(max(roots), 59)

    def test_all_styles_return_four_chords(self):
        for style in ("sister", "contrast", "upbeat", "unknown-style"):
            with self.subTest(style=style):
                self.assertEqual(len(build_chord_progression("F# Minor", style)), 4)


class TestEstimateKey(unittest.TestCase):
    def test_major_and_minor_profiles_round_trip(self):
        for root in range(12):
            maj = np.roll(MAJOR_PROFILE, root)
            mino = np.roll(MINOR_PROFILE, root)
            with self.subTest(root=root, mode="major"):
                self.assertEqual(estimate_key(maj), f"{NOTE_NAMES_SHARP[root]} Major")
            with self.subTest(root=root, mode="minor"):
                self.assertEqual(estimate_key(mino), f"{NOTE_NAMES_SHARP[root]} Minor")

    def test_unusable_profiles_return_the_shared_fallback(self):
        for profile in (np.zeros(12), np.ones(12), np.full(12, np.nan), np.ones(11), np.zeros((2, 2)), np.array(3.0)):
            with self.subTest(shape=np.shape(profile)):
                self.assertEqual(estimate_key(profile), FALLBACK_KEY)

    def test_ties_prefer_minor(self):
        self.assertTrue(estimate_key(np.zeros(12)).endswith("Minor"))


class TestAnalyzeTargetDispatch(unittest.TestCase):
    def test_missing_path_raises_clear_error(self):
        with self.assertRaises(FileNotFoundError):
            analyze_target(os.path.join(tempfile.gettempdir(), "definitely_missing_seebah.wav"))

    def test_empty_path_raises_value_error(self):
        with self.assertRaises(ValueError):
            analyze_target("")

    def test_unsupported_file_type_raises_actionable_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "notes.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("not audio")
            with self.assertRaises(ValueError) as ctx:
                analyze_target(path)
            self.assertIn("Unsupported file type", str(ctx.exception))

    def test_short_loud_audio_is_flagged_as_fallback(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "short_loud.wav")
            sr = 22050
            t = np.linspace(0, 1.9, int(1.9 * sr), endpoint=False)
            sf.write(path, (0.4 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), sr)
            dna = analyze_target(path)
            self.assertTrue(dna["is_fallback"])
            self.assertTrue(dna["fallback_reasons"])
            self.assertIn("too short", dna["fallback_reasons"][0])

    def test_folder_scan_is_recursive(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            nested = os.path.join(tmpdir, "session", "bounce")
            os.makedirs(nested)
            sr = 22050
            t = np.linspace(0, 3, int(3 * sr), endpoint=False)
            sf.write(os.path.join(nested, "master.wav"), (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), sr)
            dna = analyze_target(tmpdir)
            self.assertEqual(dna["mode"], "Multi-Stem Project Folder")
            self.assertEqual(dna["stems_detected"], ["master.wav"])

    def test_corrupt_stem_is_skipped_not_fatal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sr = 22050
            t = np.linspace(0, 3, int(3 * sr), endpoint=False)
            sf.write(os.path.join(tmpdir, "good.wav"), (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), sr)
            with open(os.path.join(tmpdir, "bad.wav"), "wb") as f:
                f.write(b"this is not audio")
            dna = analyze_target(tmpdir)
            self.assertEqual(dna["stems_detected"], ["good.wav"])
            self.assertTrue(any("bad.wav" in r for r in dna["fallback_reasons"]))

    def test_folder_with_only_a_project_file_uses_its_metadata(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            song_path = os.path.join(tmpdir, "only.song")
            with zipfile.ZipFile(song_path, "w") as zf:
                zf.writestr("document.xml", b'<Song tempo="121.5" key="Bb Major"/>')
            dna = analyze_target(tmpdir)
            self.assertEqual(dna["bpm"], 121.5)
            self.assertEqual(dna["key"], "Bb Major")
            self.assertEqual(dna["related_keys"], ["G Minor", "F Major", "Eb Major"])

    def test_session_bpm_overrides_audio_bpm_and_progressions(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sr = 22050
            t = np.linspace(0, 3, int(3 * sr), endpoint=False)
            sf.write(os.path.join(tmpdir, "master.wav"), (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), sr)
            song_path = os.path.join(tmpdir, "session.song")
            with zipfile.ZipFile(song_path, "w") as zf:
                zf.writestr("document.xml", b'<Song tempo="128.0"/>')
            dna = analyze_target(song_path)
            self.assertEqual(dna["bpm"], 128.0)
            self.assertEqual(dna["progressions"]["idea_a"]["bpm"], 130.0)

    def test_long_file_is_truncated_with_a_note(self):
        import analyzer as analyzer_module

        with tempfile.TemporaryDirectory() as tmpdir:
            sr = 8000
            path = os.path.join(tmpdir, "long.wav")
            t = np.linspace(0, 12, int(12 * sr), endpoint=False)
            sf.write(path, (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), sr)
            original = analyzer_module.MAX_ANALYSIS_SECONDS
            analyzer_module.MAX_ANALYSIS_SECONDS = 5.0
            try:
                dna = analyze_audio_file(path)
            finally:
                analyzer_module.MAX_ANALYSIS_SECONDS = original
            self.assertLessEqual(dna["duration_sec"], 5.1)
            self.assertTrue(any("first 5s" in n for n in dna["analysis_notes"]))

    def test_bounce_is_preferred_over_click_track(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sr = 22050
            t = np.linspace(0, 3, int(3 * sr), endpoint=False)
            tone = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
            for name in ("a_click.wav", "m_master.wav", "z_stem.wav"):
                sf.write(os.path.join(tmpdir, name), tone, sr)
            song_path = os.path.join(tmpdir, "session.song")
            with zipfile.ZipFile(song_path, "w") as zf:
                zf.writestr("document.xml", b'<Song tempo="120.0"/>')
            self.assertIn("m_master.wav", analyze_target(song_path)["filename"])


class TestExporterValidation(unittest.TestCase):
    def setUp(self):
        self.chords = build_chord_progression("A Minor", "sister")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_empty_chords_raise_value_error(self):
        mid = os.path.join(self.tmp.name, "empty.mid")
        wav = os.path.join(self.tmp.name, "empty.wav")
        with self.assertRaises(ValueError):
            export_progression_midi([], 120, mid)
        with self.assertRaises(ValueError):
            export_progression_preview_wav([], 120, wav)
        self.assertFalse(os.path.exists(wav))

    def test_invalid_tempo_is_rejected_instead_of_silently_clamped(self):
        for bpm in (0, -10, float("nan"), float("inf"), None, "fast"):
            with self.subTest(bpm=bpm):
                with self.assertRaises(ValueError):
                    export_progression_midi(self.chords, bpm, os.path.join(self.tmp.name, "x.mid"))

    def test_extreme_tempo_is_clamped_to_the_shared_window(self):
        from midi_audio_exporter import MAX_BPM, MIN_BPM

        low = os.path.join(self.tmp.name, "low.mid")
        high = os.path.join(self.tmp.name, "high.mid")
        export_progression_midi(self.chords, 1, low)
        export_progression_midi(self.chords, 999, high)
        expected_low = b"\xff\x51\x03" + struct.pack(">I", int(round(60_000_000 / MIN_BPM)))[1:]
        expected_high = b"\xff\x51\x03" + struct.pack(">I", int(round(60_000_000 / MAX_BPM)))[1:]
        with open(low, "rb") as f:
            self.assertIn(expected_low, f.read())
        with open(high, "rb") as f:
            self.assertIn(expected_high, f.read())

    def test_bare_filename_writes_into_current_directory(self):
        cwd = os.getcwd()
        os.chdir(self.tmp.name)
        try:
            export_progression_midi(self.chords, 120, "bare.mid")
            self.assertTrue(os.path.exists("bare.mid"))
        finally:
            os.chdir(cwd)

    def test_midi_structure_is_parsable(self):
        """Walk the generated MIDI track chunk and verify the VLQ deltas add up."""
        path = os.path.join(self.tmp.name, "walk.mid")
        export_progression_midi(self.chords, 120, path)
        with open(path, "rb") as f:
            data = f.read()
        self.assertEqual(data[:4], b"MThd")
        track_start = data.index(b"MTrk") + 8
        track = data[track_start:]
        pos, total = 0, 0
        while pos < len(track):
            delta = 0
            while True:
                byte = track[pos]
                pos += 1
                delta = (delta << 7) | (byte & 0x7F)
                if not byte & 0x80:
                    break
            total += delta
            status = track[pos]
            pos += 1
            if status in (0xFF,):
                meta_type = track[pos]
                length_byte = track[pos + 1]
                pos += 2 + length_byte
                if meta_type == 0x2F:
                    break
                continue
            if status == 0x90:
                pos += 2
            elif status == 0x80:
                pos += 2
            elif status == 0xF0:
                length = track[pos]
                pos += 1 + length
            else:
                self.fail(f"unexpected MIDI status byte {status!r} at {pos - 1}")
        self.assertGreater(total, 0)
        self.assertEqual(pos, len(track), "track chunk length mismatch")

    def test_wav_is_finite_and_correct_length(self):
        path = os.path.join(self.tmp.name, "pad.wav")
        export_progression_preview_wav(self.chords, 120, path)
        audio, sr = sf.read(path)
        self.assertEqual(sr, 44100)
        self.assertTrue(np.all(np.isfinite(audio)))
        self.assertLessEqual(float(np.max(np.abs(audio))), 1.0)
        expected_sec = len(self.chords) * 4 * (60.0 / 120.0)
        self.assertAlmostEqual(audio.shape[0] / sr, expected_sec, places=2)

    def test_session_pack_reports_overwritten_files(self):
        dna = {
            "filename": "demo.wav",
            "key": "A Minor",
            "pocket_desc": "pocket",
            "stems_detected": [],
            "progressions": {"idea_a": {"bpm": 100.0, "key": "C Major", "chords": self.chords}},
        }
        out_dir = os.path.join(self.tmp.name, "pack")
        first = export_session_pack(dna, "idea_a", "blueprint", "notes", out_dir)
        self.assertEqual(first["overwritten"], [])
        second = export_session_pack(dna, "idea_a", "blueprint", "notes", out_dir)
        self.assertEqual(len(second["overwritten"]), 5)

    def test_session_pack_includes_frendo_prompt_file(self):
        dna = {
            "filename": "demo.wav",
            "bpm": 100.0,
            "key": "A Minor",
            "pocket_desc": "pocket",
            "stems_detected": [],
            "progressions": {"idea_a": {"bpm": 100.0, "key": "C Major", "chords": self.chords}},
        }
        out_dir = os.path.join(self.tmp.name, "frendo_pack")
        files = export_session_pack(dna, "idea_a", "blueprint", "notes", out_dir)
        self.assertTrue(os.path.exists(files["frendo"]))
        with open(files["frendo"], encoding="utf-8") as f:
            text = f.read()
        self.assertIn("FRENDO", text)
        self.assertIn("STYLE (", text)


class TestStudioOneReaderHardening(unittest.TestCase):
    def _write_song(self, tmpdir, xml, name="doc.song", entry="document.xml"):
        path = os.path.join(tmpdir, name)
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr(entry, xml.encode("utf-8") if isinstance(xml, str) else xml)
        return path

    def test_container_tags_are_not_reported_as_tracks(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write_song(
                tmpdir,
                '<Song><Tracks name="Container"><AudioTrack name="Kick"/>'
                '<TrackFolder name="Folder"/><MusicTrack name="Bass"/></Tracks></Song>',
            )
            self.assertEqual(sorted(read_studio_one_song(path)["tracks"]), ["Bass", "Kick"])

    def test_namespaced_xml_is_understood(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write_song(tmpdir, '<Song xmlns="urn:x" tempo="128"><Track name="Keys"/></Song>')
            meta = read_studio_one_song(path)
            self.assertEqual(meta["bpm"], 128.0)
            self.assertEqual(meta["tracks"], ["Keys"])

    def test_malformed_xml_reports_a_note_instead_of_raising(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write_song(tmpdir, "<Song tempo='120'><unclosed>")
            meta = read_studio_one_song(path)
            # The tree parse fails, but the regex fallback still finds the tempo
            # and the failure is surfaced as a note rather than an exception.
            self.assertEqual(meta["bpm"], 120.0)
            self.assertTrue(any("malformed" in n.lower() for n in meta["raw_notes"]))

    def test_non_zip_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "fake.song")
            with open(path, "wb") as f:
                f.write(b"PK\x03\x04 garbage")
            meta = read_studio_one_song(path)
            self.assertEqual(meta["tracks"], [])
            self.assertTrue(meta["raw_notes"])

    def test_entry_count_is_capped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "many.song")
            with zipfile.ZipFile(path, "w") as zf:
                for i in range(studio_one_reader.MAX_XML_ENTRIES + 8):
                    zf.writestr(f"part{i}.xml", "<a/>")
            meta = read_studio_one_song(path)
            self.assertTrue(any("XML entries" in n for n in meta["raw_notes"]))

    def test_invalid_tempo_and_sample_rate_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = self._write_song(tmpdir, '<Song tempo="999" sampleRate="3"/>')
            meta = read_studio_one_song(path)
            self.assertIsNone(meta["bpm"])
            self.assertIsNone(meta["sample_rate"])


class TestOfflineIdeas(unittest.TestCase):
    def test_partial_dna_does_not_raise(self):
        text = generate_offline_ideas({"bpm": 100, "key": "A Minor"})
        self.assertIn("100 BPM", text)
        self.assertIn("Am7", text)

    def test_empty_dna_does_not_raise(self):
        self.assertIn("SEEBAH DNA", generate_offline_ideas({}))

    def test_notes_are_included(self):
        text = generate_offline_ideas({"bpm": 90, "key": "C Major"}, "keep it warm")
        self.assertIn("keep it warm", text)

    def test_blueprint_contains_frendo_section(self):
        text = generate_offline_ideas({"bpm": 104, "key": "A Minor"}, "warm")
        self.assertIn("FRENDO", text)
        self.assertIn("STYLE (", text)
        self.assertIn("EXCLUDE (", text)
        self.assertNotIn("READY-TO-PASTE", text)


class TestPromptSafety(unittest.TestCase):
    def test_clean_attributes_pass(self):
        self.assertTrue(prompt_safety.is_safe("afro-soul, warm sub-bass, C Major, 104 BPM"))

    def test_artist_blocklist_catches_names(self):
        for text in ("in the style of Drake", "sounds like Beyoncé", "a Bob Marley vibe", "Burna Boy energy"):
            with self.subTest(text=text):
                self.assertFalse(prompt_safety.is_safe(text))
        self.assertIn("drake", prompt_safety.find_artist_mentions("in the style of Drake"))

    def test_imitation_phrases(self):
        self.assertIn("in the style of", prompt_safety.find_imitation_phrases("In the Style of someone"))
        self.assertIn("sounds like", prompt_safety.find_imitation_phrases("it sounds like that track"))
        self.assertEqual(prompt_safety.find_imitation_phrases("afrobeat groove"), [])

    def test_sanitize_drops_unsafe_and_duplicates(self):
        tags = ["afro-soul", "in the style of Drake", "Afro-Soul", "warm bass", "sounds like Beyoncé"]
        cleaned = prompt_safety.sanitize_descriptors(tags)
        self.assertEqual(cleaned, ["afro-soul", "warm bass"])

    def test_strip_source_identity_removes_filenames(self):
        out = prompt_safety.strip_source_identity("recreate sunset_pocket_bounce.wav exactly", "sunset_pocket_bounce.wav")
        self.assertNotIn("sunset_pocket_bounce", out)
        self.assertEqual(out, "recreate exactly")

    def test_strip_source_identity_keeps_surrounding_words(self):
        out = prompt_safety.strip_source_identity("warm groove from C:/Music/Sunset_Pocket_Bounce.wav, keep it", "Sunset_Pocket_Bounce.wav")
        self.assertIn("warm groove from", out)
        self.assertIn("keep it", out)
        self.assertNotIn(".wav", out.lower())

    def test_sanitize_drops_descriptors_with_paths(self):
        cleaned = prompt_safety.sanitize_descriptors(["warm bass", "warm groove from C:/Music/take_3.wav", "live drums"])
        self.assertEqual(cleaned, ["warm bass", "live drums"])

    def test_enforce_limit_is_word_safe(self):
        text = "alpha beta gamma delta epsilon"
        out = prompt_safety.enforce_limit(text, 20)
        self.assertLessEqual(len(out), 20)
        self.assertTrue(out.endswith("gamma") or out.endswith("delta"))
        self.assertEqual(prompt_safety.enforce_limit("short", 100), "short")


class TestFrendoPack(unittest.TestCase):
    def _dna(self):
        return {
            "filename": "sunset_pocket_bounce.wav",
            "bpm": 104.0,
            "key": "A Minor",
            "related_keys": ["C Major", "E Minor", "G Major"],
            "tempo_feel": "Mid-tempo Pocket (Afrobeats / Afro-Soul / Island Reggae Groove)",
            "pocket_desc": "Relaxed swing with rounded edges",
            "harmonic_pct": 58.0,
            "percussive_pct": 42.0,
            "bands": {"Sub (20-90Hz)": 41.0, "Bass (90-250Hz)": 22.0, "Mids (250-2kHz)": 25.0, "Highs (2k-10kHz)": 12.0},
            "stems_detected": ["Kick.wav", "Snare.wav", "Bass.wav", "Lead_Vocal.wav"],
            "progressions": {
                "idea_a": {"bpm": 106.0, "key": "C Major", "chords": ["Cmaj7", "G7", "Am7", "Fmaj7"]},
                "idea_b": {"bpm": 98.0, "key": "E Minor", "chords": ["Em7", "C#m7b5", "Cmaj7"]},
                "idea_c": {"bpm": 112.0, "key": "G Major", "chords": ["Gmaj7", "Bm7", "Em9"]},
            },
        }

    def test_pack_has_three_ideas(self):
        pack = prompt_pack.build_pack(self._dna())
        self.assertEqual(list(pack), ["idea_a", "idea_b", "idea_c"])

    def test_style_lengths_and_tag_counts(self):
        for idea in prompt_pack.build_pack(self._dna()).values():
            with self.subTest(idea=idea["idea"]):
                self.assertLessEqual(len(idea["style"]), prompt_pack.STYLE_HARD_LIMIT)
                self.assertGreaterEqual(len(idea["style"]), 40)
                self.assertLessEqual(len(idea["exclude"]), prompt_pack.EXCLUDE_HARD_LIMIT)
                tags = [t.strip() for t in idea["style"].split(",") if t.strip()]
                self.assertTrue(8 <= len(tags) <= 15, f"{len(tags)} tags")
                self.assertEqual(len(tags), len({t.lower() for t in tags}), "duplicate tags")
                self.assertIn(str(int(idea["bpm"])), idea["style"])

    def test_genre_is_front_loaded(self):
        idea = prompt_pack.build_idea_pack(self._dna(), "idea_a")
        first = idea["style"].split(",")[0].strip().lower()
        self.assertTrue(any(word in first for word in ("soul", "reggae", "afro", "pop", "r&b", "gospel")))

    def test_source_identity_is_stripped(self):
        dna = self._dna()
        dna["stems_detected"] = ["Drake_vocal.wav", "Beyonce_lead.wav", "Kick.wav"]
        blob = prompt_pack.format_pack_text(dna).lower()
        for name in ("drake", "beyonce", "beyoncé", "sunset_pocket_bounce"):
            self.assertNotIn(name, blob)

    def test_titles_are_short_and_distinct(self):
        titles = [idea["title"] for idea in prompt_pack.build_pack(self._dna()).values()]
        self.assertEqual(len(titles), len(set(titles)))
        for title in titles:
            self.assertLessEqual(len(title), prompt_pack.TITLE_HARD_LIMIT)
            self.assertNotIn("_", title)
            self.assertNotIn(".wav", title.lower())

    def test_lyrics_limits_and_structure(self):
        idea = prompt_pack.build_idea_pack(self._dna(), "idea_a")
        self.assertLessEqual(len(idea["lyrics"]), prompt_pack.LYRICS_HARD_LIMIT)
        self.assertIn("vocal", idea["lyrics"].lower())
        self.assertIn("[", idea["lyrics"])

    def test_instrumental_path_has_no_singer_tags(self):
        dna = self._dna()
        dna["stems_detected"] = ["Kick.wav", "Snare.wav", "Bass.wav", "Guitar.wav"]
        idea = prompt_pack.build_idea_pack(dna, "idea_a")
        style = idea["style"].lower()
        for word in ("vocal", "harmonies", "singer", "choir"):
            self.assertNotIn(word, style)
        self.assertIn("instrumental", style)
        self.assertIn("vocals", idea["exclude"])
        self.assertIn("singing", idea["exclude"])
        self.assertTrue(idea["lyrics"].startswith("[Intro | Instrumental]"))

    def test_pack_is_deterministic(self):
        self.assertEqual(prompt_pack.format_pack_text(self._dna()), prompt_pack.format_pack_text(self._dna()))

    def test_rendered_text_has_disclaimer(self):
        text = prompt_pack.format_pack_text(self._dna())
        self.assertIn("FRENDO", text)
        self.assertIn(prompt_pack.DISCLAIMER.split(".")[0], text)
        self.assertIn("STYLE (", text)
        self.assertIn("EXCLUDE (", text)
        self.assertIn("TITLE", text)

    def test_partial_dna_does_not_raise(self):
        pack = prompt_pack.build_pack({"bpm": 100, "key": "A Minor"})
        self.assertEqual(list(pack), ["idea_a"])
        self.assertIn("100", pack["idea_a"]["style"])




_GEOMETRY_OPTIONS = {
    "padx", "pady", "bd", "borderwidth", "width", "height",
    "wraplength", "ipadx", "ipady", "indicatoron",
}

try:  # tkinter itself may be missing (slim Linux images, no python3-tk)
    import tkinter as _tk

    TK_IMPORTABLE = True
except Exception:  # pragma: no cover - depends on the machine
    _tk = None
    TK_IMPORTABLE = False

TK_DISPLAY_AVAILABLE = False
if TK_IMPORTABLE:  # Tk also needs a display; CI on Windows has one
    try:
        _probe = _tk.Tk()
        _probe.destroy()
        TK_DISPLAY_AVAILABLE = True
    except Exception:  # pragma: no cover - headless machine
        TK_DISPLAY_AVAILABLE = False


class TestGuiSourceSafety(unittest.TestCase):
    """Static guards for Tk option mistakes that crash the app at startup.

    A stub Tk in tests accepts any keyword, so these checks parse the real
    source instead: geometry options such as padx/pady take ONE screen
    distance, never a tuple. Passing ``pady=(6, 0)`` to a widget constructor
    raises ``TclError: bad screen distance "6 0"`` on a real display.
    """

    FILES = ("app.py", "mockup_seebah_dna.py")

    def test_no_tuple_geometry_options_in_widget_constructors(self):
        import ast

        for filename in self.FILES:
            with self.subTest(file=filename):
                source = pathlib.Path(filename).read_text(encoding="utf-8")
                offenders = []
                for node in ast.walk(ast.parse(source)):
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "tk"
                    ):
                        for kw in node.keywords:
                            if kw.arg in _GEOMETRY_OPTIONS and isinstance(kw.value, (ast.Tuple, ast.List)):
                                offenders.append(f"line {node.lineno}: tk.{node.func.attr}({kw.arg}=...)")
                self.assertEqual(offenders, [], f"{filename} passes tuples to widget options")

    def test_frendo_bar_and_handlers_exist_in_source(self):
        source = pathlib.Path("app.py").read_text(encoding="utf-8")
        for needle in ("Copy Frendo Prompt", "Export Frendo .md", "def copy_frendo", "def export_frendo"):
            self.assertIn(needle, source)


@unittest.skipUnless(TK_IMPORTABLE, "tkinter not installed")
class TestWindowGeometry(unittest.TestCase):
    def test_geometry_clamps_to_small_screens(self):
        import app

        class FakeRoot:
            def __init__(self, width, height):
                self.width, self.height = width, height

            def winfo_screenwidth(self):
                return self.width

            def winfo_screenheight(self):
                return self.height

        self.assertEqual(app._initial_geometry(FakeRoot(1920, 1080)), "980x880")
        self.assertEqual(app._initial_geometry(FakeRoot(1366, 768)), "980x648")
        self.assertEqual(app._initial_geometry(FakeRoot(0, 0)), "980x880")
        tiny = app._initial_geometry(FakeRoot(800, 600))
        width, height = (int(v) for v in tiny.split("x"))
        self.assertGreaterEqual(width, 720)
        self.assertGreaterEqual(height, 520)

    def test_geometry_survives_missing_screen_info(self):
        import app

        class BrokenRoot:
            def winfo_screenwidth(self):
                raise RuntimeError("no display")

        self.assertEqual(app._initial_geometry(BrokenRoot()), "980x880")


@unittest.skipUnless(TK_DISPLAY_AVAILABLE, "no Tk display available")
class TestGuiSmoke(unittest.TestCase):
    def test_window_builds_with_frendo_controls(self):
        import app

        root = _tk.Tk()
        try:
            ui = app.SeebahDNAApp(root)
            self.assertTrue(callable(ui.copy_frendo))
            self.assertTrue(callable(ui.export_frendo))
            self.assertTrue(callable(ui._frendo_prompt_block))
            self.assertEqual(ui.current_dna, None)
            self.assertIn("SEEBAH DNA", root.title())
        finally:
            root.destroy()




class TestSettings(unittest.TestCase):
    def test_key_round_trip(self):
        keys = ["abc123", "key with spaces", "a=b=c", 'quote"key', "uni\u00e9key", "  padded  "]
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            for key in keys:
                with self.subTest(key=key):
                    settings.save_api_key_to_env(key, path=path)
                    self.assertEqual(settings.read_env_key(path), key.strip())

    def test_empty_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(ValueError):
                settings.save_api_key_to_env("   ", path=os.path.join(tmpdir, ".env"))

    def test_env_file_is_private_where_supported(self):
        if os.name != "posix":
            self.skipTest("POSIX permissions only")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = settings.save_api_key_to_env("abc", path=os.path.join(tmpdir, ".env"))
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_environment_variable_wins_over_env_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = os.path.join(tmpdir, ".env")
            settings.save_api_key_to_env("from-file", path=env_path)
            old = os.environ.get(settings.ENV_KEY_NAME)
            os.environ[settings.ENV_KEY_NAME] = "from-env"
            try:
                self.assertEqual(settings.read_env_key(env_path), "from-file")
                self.assertEqual(settings.sanitize_api_key(os.environ[settings.ENV_KEY_NAME]), "from-env")
            finally:
                if old is None:
                    del os.environ[settings.ENV_KEY_NAME]
                else:
                    os.environ[settings.ENV_KEY_NAME] = old


class _FakeResponse:
    def __init__(self, text):
        self.text = text


class _FakeModels:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate_content(self, model, contents):
        self.calls.append((model, contents))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return _FakeResponse(item)


class _FakeClient:
    def __init__(self, responses):
        self.models = _FakeModels(responses)


def _sample_dna() -> dict:
    return {
        "filename": "demo.wav",
        "mode": "Single Track / Master",
        "bpm": 104.0,
        "key": "A Minor",
        "related_keys": ["C Major", "E Minor", "D Minor"],
        "tempo_feel": "feel",
        "pocket_desc": "pocket",
        "syncopation_index": 1.3,
        "harmonic_pct": 55.0,
        "percussive_pct": 45.0,
        "crest_db": 10.0,
        "approx_lufs": -14.0,
        "bands": {"Sub (20-90Hz)": 30.0},
        "progressions": {"idea_a": {"bpm": 106.0, "key": "C Major", "chords": [{"name": "Cmaj7"}]}},
        "stems_detected": ["Kick"],
    }


class _FakeAIServer:
    """Minimal OpenAI-compatible / Ollama server speaking real HTTP."""

    def __init__(self, reply="Local model says hi", models=("llama3.2:3b",), status=200, native=False):
        self.reply = reply
        self.models = list(models)
        self.status = status
        self.native = native
        self.requests: list[dict] = []
        self.headers: list[dict] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # keep test output clean
                pass

            def _send(self, payload: dict):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(server.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                server.headers.append(dict(self.headers))
                if self.path.endswith("/models"):
                    self._send({"data": [{"id": name} for name in server.models]})
                elif self.path.endswith("/api/tags"):
                    self._send({"models": [{"name": name} for name in server.models]})
                else:
                    self._send({"error": "not found"})

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(length) or b"{}")
                server.requests.append({"path": self.path, "payload": payload})
                server.headers.append(dict(self.headers))
                if server.native:
                    self._send({"message": {"role": "assistant", "content": server.reply}})
                else:
                    self._send({"choices": [{"message": {"role": "assistant", "content": server.reply}}]})

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}/v1"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


class TestLocalBackend(unittest.TestCase):
    def test_endpoint_normalisation(self):
        cases = {
            "http://127.0.0.1:11434": "http://127.0.0.1:11434/v1/chat/completions",
            "http://127.0.0.1:11434/": "http://127.0.0.1:11434/v1/chat/completions",
            "http://127.0.0.1:11434/v1": "http://127.0.0.1:11434/v1/chat/completions",
            "http://host/v1/chat/completions": "http://host/v1/chat/completions",
            "http://host/api/chat": "http://host/api/chat",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(ai_producer.chat_endpoint(raw), expected)
        self.assertEqual(ai_producer.chat_endpoint(""), "")
        self.assertEqual(ai_producer.models_endpoint("http://h:1234"), "http://h:1234/v1/models")
        self.assertEqual(ai_producer.models_endpoint("http://h:1234/api/chat"), "http://h:1234/api/tags")

    def test_call_returns_text_and_sends_model(self):
        with _FakeAIServer(reply="three fresh ideas") as server:
            text = ai_producer.call_openai_compatible("prompt", server.base_url, model="llama3.2:3b", timeout=10)
            self.assertEqual(text, "three fresh ideas")
            self.assertEqual(len(server.requests), 1)
            request = server.requests[0]
            self.assertTrue(request["path"].endswith("/v1/chat/completions"))
            self.assertEqual(request["payload"]["model"], "llama3.2:3b")
            self.assertEqual(request["payload"]["messages"][0]["content"], "prompt")
            self.assertFalse(request["payload"]["stream"])

    def test_model_is_auto_detected_when_blank(self):
        with _FakeAIServer(models=("mistral:7b",)) as server:
            ai_producer.call_openai_compatible("prompt", server.base_url, timeout=10)
            self.assertEqual(server.requests[0]["payload"]["model"], "mistral:7b")

    def test_small_model_is_preferred_over_a_huge_one(self):
        with _FakeAIServer(models=("huge:70b", "llama3.2:3b")) as server:
            ai_producer.call_openai_compatible("prompt", server.base_url, timeout=10)
            self.assertEqual(server.requests[0]["payload"]["model"], "llama3.2:3b")

    def test_pick_model_without_discovery_falls_back_to_default(self):
        self.assertEqual(ai_producer.pick_model([]), settings.DEFAULT_LOCAL_MODEL)
        self.assertEqual(ai_producer.pick_model(["something:1b"]), "something:1b")

    def test_ollama_native_response_shape_is_understood(self):
        with _FakeAIServer(reply="native reply", native=True) as server:
            text = ai_producer.call_openai_compatible("prompt", server.base_url, model="x", timeout=10)
            self.assertEqual(text, "native reply")

    def test_api_key_is_sent_as_bearer(self):
        with _FakeAIServer() as server:
            ai_producer.call_openai_compatible("prompt", server.base_url, model="m", api_key="secret", timeout=10)
            self.assertEqual(server.headers[0].get("Authorization"), "Bearer secret")

    def test_unreachable_endpoint_gives_actionable_error(self):
        with self.assertRaises(RuntimeError) as ctx:
            ai_producer.call_openai_compatible("prompt", "http://127.0.0.1:9/v1", model="m", timeout=2)
        message = str(ctx.exception)
        self.assertIn("ollama serve", message)
        self.assertIn("Could not reach", message)

    def test_http_error_includes_status_and_body(self):
        with _FakeAIServer(status=500) as server:
            with self.assertRaises(RuntimeError) as ctx:
                ai_producer.call_openai_compatible("prompt", server.base_url, model="m", timeout=10)
        self.assertIn("HTTP 500", str(ctx.exception))

    def test_empty_endpoint_is_rejected(self):
        with self.assertRaises(ValueError):
            ai_producer.call_openai_compatible("prompt", "", model="m")


class TestBackendResolution(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in (
            settings.AI_BACKEND_ENV, settings.AI_BASE_URL_ENV, settings.AI_MODEL_ENV,
            settings.ENV_KEY_NAME, settings.AI_TIMEOUT_ENV,
        )}
        self._env_path = settings.env_file_path()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        settings.env_file_path = lambda: os.path.join(self._tmp.name, ".env")
        for key in self._saved:
            os.environ.pop(key, None)

    def tearDown(self):
        settings.env_file_path = lambda: self._env_path
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_offline_backend_short_circuits(self):
        os.environ[settings.AI_BACKEND_ENV] = "offline"
        backend = ai_producer.resolve_backend()
        self.assertEqual(backend["kind"], "offline")

    def test_explicit_local_backend_uses_default_url(self):
        os.environ[settings.AI_BACKEND_ENV] = "local"
        backend = ai_producer.resolve_backend()
        self.assertEqual(backend["kind"], "local")
        self.assertEqual(backend["base_url"], settings.DEFAULT_LOCAL_BASE_URL)

    def test_auto_prefers_reachable_local_server(self):
        with _FakeAIServer() as server:
            os.environ[settings.AI_BASE_URL_ENV] = server.base_url
            os.environ[settings.ENV_KEY_NAME] = "gemini-key-present"
            backend = ai_producer.resolve_backend()
        self.assertEqual(backend["kind"], "local")
        self.assertEqual(backend["base_url"], server.base_url)

    def test_auto_falls_back_to_gemini_then_offline(self):
        os.environ[settings.ENV_KEY_NAME] = "gemini-key-present"
        self.assertEqual(ai_producer.resolve_backend()["kind"], "gemini")
        os.environ.pop(settings.ENV_KEY_NAME)
        settings.save_settings({settings.ENV_KEY_NAME: ""})
        self.assertEqual(ai_producer.resolve_backend()["kind"], "offline")

    def test_describe_backend_never_leaks_keys(self):
        described = ai_producer.describe_backend({"kind": "gemini", "api_key": "super-secret"})
        self.assertNotIn("super-secret", described)
        self.assertIn("Gemini", described)

    def test_probe_reports_unreachable_endpoint(self):
        ok, message = ai_producer.probe_backend({"kind": "local", "base_url": "http://127.0.0.1:9/v1", "model": "", "api_key": ""})
        self.assertFalse(ok)
        self.assertIn("Nothing is listening", message)

    def test_probe_lists_models_when_running(self):
        with _FakeAIServer(models=("llama3.2:3b", "qwen2.5:7b")) as server:
            ok, message = ai_producer.probe_backend(
                {"kind": "local", "base_url": server.base_url, "model": "", "api_key": ""}
            )
        self.assertTrue(ok)
        self.assertIn("llama3.2:3b", message)

    def test_probe_offline_is_always_ready(self):
        ok, _ = ai_producer.probe_backend({"kind": "offline"})
        self.assertTrue(ok)


class TestGenerateIdeas(unittest.TestCase):
    def test_local_backend_success_reports_source(self):
        with _FakeAIServer(reply="LOCAL BLUEPRINT") as server:
            backend = {"kind": "local", "base_url": server.base_url, "model": "llama3.2:3b", "api_key": ""}
            text, meta = ai_producer.generate_ideas(_sample_dna(), "notes", backend=backend)
        self.assertEqual(text, "LOCAL BLUEPRINT")
        self.assertEqual(meta["source"], "local")
        self.assertEqual(meta["model"], "llama3.2:3b")
        self.assertEqual(meta["errors"], [])

    def test_local_failure_falls_back_to_offline_engine(self):
        backend = {"kind": "local", "base_url": "http://127.0.0.1:9/v1", "model": "m", "api_key": ""}
        text, meta = ai_producer.generate_ideas(_sample_dna(), "notes", backend=backend)
        self.assertEqual(meta["source"], "offline")
        self.assertTrue(meta["errors"])
        self.assertTrue(text.startswith("[AI Note:"))
        self.assertIn("SEEBAH DNA", text)

    def test_offline_backend_produces_blueprint_without_errors(self):
        text, meta = ai_producer.generate_ideas(_sample_dna(), "", backend={"kind": "offline", "reason": "test"})
        self.assertEqual(meta["source"], "offline")
        self.assertIn("SEEBAH DNA", text)
        self.assertTrue(meta["errors"])  # the reason is surfaced
        self.assertNotIn("[AI Note", text)

    def test_gemini_backend_is_used_when_selected(self):
        original = ai_producer.call_gemini
        calls = []

        def fake_gemini(prompt, api_key=None, client=None):
            calls.append(api_key)
            return "GEMINI TEXT"

        ai_producer.call_gemini = fake_gemini
        try:
            text, meta = ai_producer.generate_ideas(
                _sample_dna(), "", backend={"kind": "gemini", "api_key": "key"}
            )
        finally:
            ai_producer.call_gemini = original
        self.assertEqual(text, "GEMINI TEXT")
        self.assertEqual(meta["source"], "gemini")
        self.assertEqual(calls, ["key"])


class TestGeminiClient(unittest.TestCase):
    def test_prompt_contains_dna_and_notes(self):
        prompt = ai_producer.build_prompt(_sample_dna(), "add congas")
        self.assertIn("104.0 BPM", prompt)
        self.assertIn("add congas", prompt)
        self.assertIn("Cmaj7", prompt)

    def test_prompt_forbids_artist_imitation_and_platform_naming(self):
        prompt = ai_producer.build_prompt(_sample_dna(), "add congas")
        self.assertIn("never name, imitate or reference a real artist", prompt)
        self.assertIn("Two Ready-to-Paste Prompt Sketches", prompt)
        self.assertNotIn("suno", prompt.lower(), "product naming must not leak into the AI prompt")

    def test_falls_back_to_second_model(self):
        client = _FakeClient([RuntimeError("model overloaded"), "second model text"])
        text = ai_producer.call_gemini("prompt", client=client)
        self.assertEqual(text, "second model text")
        self.assertEqual(len(client.models.calls), 2)

    def test_empty_response_is_an_error(self):
        client = _FakeClient(["", ""])
        with self.assertRaises(RuntimeError) as ctx:
            ai_producer.call_gemini("prompt", client=client)
        self.assertIn("empty response", str(ctx.exception))

    def test_empty_key_is_rejected_before_network_access(self):
        with self.assertRaises(ValueError):
            ai_producer.call_gemini_producer(_sample_dna(), "", "   ")


class TestSettingsFile(unittest.TestCase):
    def test_save_settings_merges_and_removes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, ".env")
            settings.save_settings({"GEMINI_API_KEY": "abc", settings.AI_MODEL_ENV: "llama3.2:3b"}, path=path)
            self.assertEqual(settings.read_env_value("GEMINI_API_KEY", path=path), "abc")
            self.assertEqual(settings.read_env_value(settings.AI_MODEL_ENV, path=path), "llama3.2:3b")
            settings.save_settings({settings.AI_MODEL_ENV: ""}, path=path)
            self.assertEqual(settings.read_env_value(settings.AI_MODEL_ENV, path=path), "")
            self.assertEqual(settings.read_env_value("GEMINI_API_KEY", path=path), "abc")

    def test_get_setting_prefers_environment(self):
        name = "SEEBAH_TEST_SETTING"
        os.environ[name] = "from-env"
        try:
            self.assertEqual(settings.get_setting(name, "fallback"), "from-env")
        finally:
            del os.environ[name]

    def test_timeout_parsing(self):
        os.environ[settings.AI_TIMEOUT_ENV] = "12.5"
        try:
            self.assertEqual(settings.ai_timeout_s(), 12.5)
        finally:
            del os.environ[settings.AI_TIMEOUT_ENV]
        os.environ[settings.AI_TIMEOUT_ENV] = "not-a-number"
        try:
            self.assertEqual(settings.ai_timeout_s(default=30), 30.0)
        finally:
            del os.environ[settings.AI_TIMEOUT_ENV]


if __name__ == "__main__":
    unittest.main()
