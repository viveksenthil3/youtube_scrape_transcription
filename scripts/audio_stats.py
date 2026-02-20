#!/usr/bin/env python3
"""Compute total audio duration in a folder.

Usage:
  python scripts/audio_stats.py [PATH]

If PATH is omitted, defaults to ../downloads/audio (relative to this script).

This script will try to use `mutagen` for wide format support. If `mutagen` is
not installed it will still measure WAV files using the standard library.
"""

import os
import sys
import argparse

try:
    from mutagen import File as MutagenFile
    HAVE_MUTAGEN = True
except Exception:
    MutagenFile = None
    HAVE_MUTAGEN = False

import wave


def get_length_mutagen(path):
    try:
        audio = MutagenFile(path)
        if audio is None:
            return None
        info = getattr(audio, "info", None)
        if info is None:
            return None
        length = getattr(info, "length", None)
        return float(length) if length else None
    except Exception:
        return None


def get_length_wave(path):
    try:
        with wave.open(path, "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate()
            return frames / float(rate)
    except Exception:
        return None


def format_seconds(s):
    hours = int(s // 3600)
    s -= hours * 3600
    minutes = int(s // 60)
    seconds = s - minutes * 60
    return f"{hours}h {minutes}m {seconds:.1f}s"


def main():
    p = argparse.ArgumentParser(description="Compute total audio duration in a folder")
    p.add_argument(
        "path",
        nargs="?",
        default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "downloads", "audio")),
        help="Folder to scan. Defaults to ../downloads/audio relative to this script",
    )
    args = p.parse_args()
    folder = os.path.abspath(args.path)

    if not os.path.exists(folder):
        print("Path not found:", folder)
        sys.exit(1)

    total = 0.0
    count = 0
    skipped = []

    for root, _, files in os.walk(folder):
        for fn in files:
            path = os.path.join(root, fn)
            length = None
            if HAVE_MUTAGEN:
                length = get_length_mutagen(path)
            if length is None:
                # Fallback for WAV files using stdlib
                ext = os.path.splitext(fn)[1].lower()
                if ext == ".wav":
                    length = get_length_wave(path)
            if length is None:
                skipped.append(path)
                continue
            total += length
            count += 1

    print(f"Scanned folder: {folder}")
    print(f"Files counted: {count}")
    print(f"Total duration: {total:.1f} seconds ({format_seconds(total)})")
    print(f"Total hours: {total/3600:.2f}")

    if skipped:
        print(f"Skipped {len(skipped)} files (unsupported or failed):")
        for s in skipped[:20]:
            print(" -", s)
        if len(skipped) > 20:
            print(" - ...")

    if not HAVE_MUTAGEN:
        print("\nNote: 'mutagen' not installed; only WAV files were measured. To measure more formats, install mutagen: pip install mutagen")


if __name__ == "__main__":
    main()
