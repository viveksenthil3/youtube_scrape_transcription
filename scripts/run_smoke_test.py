"""
Simple smoke-runner for the whisper transcription pipeline.

This script runs `transcribe_whisper_base.py` against `test_data/progress.json` using a small model
(size `tiny` by default) so it can complete quickly in CI or a dev machine.
It checks that the script exits successfully and that the output VTT directory contains at
least one file.

Usage:
    python scripts/run_smoke_test.py

Note: ffmpeg must be installed and on PATH. The first run may download the requested whisper model.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRESS = ROOT / "test_data" / "progress.json"
OUT_DIR = ROOT / "test_data" / "transcripts_whisper_base"

def main():
    if not PROGRESS.exists():
        print(f"Missing progress file: {PROGRESS}")
        return 2

    cmd = [
        sys.executable,
        str(ROOT / "transcribe_whisper_base.py"),
        "--progress",
        str(PROGRESS)
    ]
    print("Running: ", " ".join(cmd))
    res = subprocess.run(cmd)
    if res.returncode != 0:
        print("transcribe_whisper_base.py failed with return code", res.returncode)
        return res.returncode

    # Verify output directory
    if not OUT_DIR.exists():
        print("Expected output directory not found:", OUT_DIR)
        return 3

    files = list(OUT_DIR.glob("*_whisper_base.vtt"))
    if not files:
        print("No whisper output VTTs found in", OUT_DIR)
        return 4

    print("Smoke test passed — found", len(files), "VTT(s) in", OUT_DIR)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
