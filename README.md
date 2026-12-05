# SEEBAH DNA

Audio DNA Extractor, Studio One `.song` Metadata Reader, Chord MIDI/WAV Sketcher & Next-Song Creative Engine.

## Setup & Tests
```powershell
pip install -r requirements.txt
python -m unittest test_seebah_dna.py -v
python app.py
```

## Releases (`v*` Version Tags)
Pushing a tag such as `v1.0.0` runs `.github/workflows/build-windows.yml` on `windows-2022`, runs unit tests, builds `SeebahDNA.exe`, and publishes it to a GitHub Release:
```powershell
git tag -a v1.0.0 -m "Seebah DNA v1.0.0"
git push origin main --tags
```
