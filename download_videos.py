#!/usr/bin/env python3
"""Download videos, manual transcripts and convert to ASR-ready audio.

Features:
- Reads a filtered JSON file with entries containing video_id, url, title, found_manual_subs
- Skips videos without manual (non-auto) subtitles
- Skips videos already processed (resumes using progress file)
- Downloads video to `downloads/videos/<title>.ext` (sanitized)
- Downloads manual transcript to `downloads/transcripts/<title>.vtt` (same base name)
- Converts video to 16kHz mono WAV stored at `downloads/audio/<title>.wav`
- Keeps a `downloads/progress.json` to resume on restart

Notes / assumptions:
- Filenames are based on the video title (sanitized). If a duplicate sanitized title exists, the video_id is appended to ensure uniqueness.
- Requires `ffmpeg` available on PATH.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

try:
    from yt_dlp import YoutubeDL
except Exception as e:
    print("yt-dlp not installed. Please run: pip install -r requirements.txt")
    raise

ROOT = Path(__file__).resolve().parent
DOWNLOAD_DIR = ROOT / "downloads"
VIDEOS_DIR = DOWNLOAD_DIR / "videos"
AUDIO_DIR = DOWNLOAD_DIR / "audio"
TRANS_DIR = DOWNLOAD_DIR / "transcripts"
PROGRESS_FILE = DOWNLOAD_DIR / "progress.json"


def sanitize_filename(name: str, max_len: int = 200) -> str:
    # Remove characters not allowed in filenames and collapse whitespace
    name = name.strip()
    # replace path separators and other problematic characters
    name = re.sub(r"[\\/*?:\"<>|\n\r]+", "_", name)
    name = re.sub(r"\s+", " ", name)
    if len(name) > max_len:
        name = name[:max_len]
    return name


def load_filtered_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return data


def load_progress():
    if not PROGRESS_FILE.exists():
        return {}
    try:
        with PROGRESS_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_progress(progress):
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with PROGRESS_FILE.open("w", encoding="utf-8") as f:
        json.dump(progress, f, indent=2)


def ffmpeg_available() -> bool:
    try:
        subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except FileNotFoundError:
        return False


def convert_to_wav(input_path: Path, output_path: Path):
    # 16 kHz, mono, 16-bit PCM (suitable for many ASR models)
    # ensure input file exists; if not, try common video extensions (.mp4, .mkv)
    if not input_path.exists():
        for ext in (".mp4", ".mkv"):
            alt = input_path.with_suffix(ext)
            if alt.exists():
                input_path = alt
                break
        else:
            raise FileNotFoundError(f"Input file not found: {input_path}")
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-ar",
        "16000",
        "-ac",
        "1",
        "-vn",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    subprocess.check_call(cmd)


def main(filtered_json_path: str):
    filtered_path = Path(filtered_json_path)
    if not filtered_path.exists():
        print(f"Filtered JSON not found: {filtered_path}")
        sys.exit(1)

    if not ffmpeg_available():
        print("ffmpeg not found on PATH. Please install ffmpeg (https://ffmpeg.org/) and ensure it's in PATH.")
        sys.exit(1)

    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    TRANS_DIR.mkdir(parents=True, exist_ok=True)

    entries = load_filtered_json(filtered_path)
    progress = load_progress()

    ydl_base_opts = {"quiet": True, "no_warnings": True}

    for idx, item in enumerate(entries, 1):
        video_id = item.get("video_id") or item.get("id")
        url = item.get("url")
        title = item.get("title") or video_id
        found_manual_subs = item.get("found_manual_subs", False)

        print(f"[{idx}/{len(entries)}] {title} ({video_id})")

        base = sanitize_filename(title)
        # ensure uniqueness if file exists or same name used previously for different id
        final_base = base
        video_path = VIDEOS_DIR / f"{final_base}.mp4"
        if video_path.exists():
            # if exists but might be different video, append id to be safe
            # Also to satisfy uniqueness when duplicate titles exist
            final_base = f"{base}-{video_id}"
            video_path = VIDEOS_DIR / f"{final_base}.mp4"

        if progress.get(video_id, {}).get("status") == "done":
            print("  already done, skipping")
            continue

        if not found_manual_subs:
            print("  skipped: flagged as having no manual subs in filtered JSON")
            progress[video_id] = {"status": "no_manual_subs", "title": title, "updated_at": time.time()}
            save_progress(progress)
            continue

        # confirm manual subs exist via yt-dlp metadata
        try:
            with YoutubeDL(ydl_base_opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as e:
            print(f"  ERROR retrieving metadata: {e}")
            progress[video_id] = {"status": "meta_error", "error": str(e), "title": title, "updated_at": time.time()}
            save_progress(progress)
            continue

        subtitles = info.get("subtitles") or {}
        if not subtitles:
            print("  no manual subtitles found via yt-dlp metadata, skipping")
            progress[video_id] = {"status": "no_manual_subs_detected", "title": title, "updated_at": time.time()}
            save_progress(progress)
            continue

        # pick preferred language if available
        lang = None
        if "en" in subtitles:
            lang = "en"
        else:
            # take the first available manual subtitle language
            lang = next(iter(subtitles.keys()), None)

        if not lang:
            print("  could not pick subtitle language, skipping")
            progress[video_id] = {"status": "no_sub_lang", "title": title, "updated_at": time.time()}
            save_progress(progress)
            continue

        # Download video if not present
        if not video_path.exists():
            print("  downloading video...")
            ydl_opts = {
                **ydl_base_opts,
                "outtmpl": str(VIDEOS_DIR / f"{final_base}.%(ext)s"),
                "format": "worstvideo+bestaudio/best",
            }
            try:
                with YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])
            except Exception as e:
                print(f"  ERROR downloading video: {e}")
                progress[video_id] = {"status": "video_error", "error": str(e), "title": title, "updated_at": time.time()}
                save_progress(progress)
                continue
        else:
            print("  video file exists, skipping download")

        # Download transcript (manual) into transcripts dir
        print(f"  downloading manual transcript ({lang})...")
        trans_outtmpl = str(TRANS_DIR / f"{final_base}.%(ext)s")
        ydl_opts_sub = {
            **ydl_base_opts,
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": False,
            "subtitleslangs": [lang],
            "subtitlesformat": "vtt",
            "outtmpl": trans_outtmpl,
        }
        try:
            with YoutubeDL(ydl_opts_sub) as ydl:
                ydl.download([url])
        except Exception as e:
            print(f"  ERROR downloading transcript: {e}")
            progress[video_id] = {"status": "transcript_error", "error": str(e), "title": title, "updated_at": time.time()}
            save_progress(progress)
            continue

        # find the transcript file we expect
        # yt-dlp may write: transcripts/<final_base>.<ext>
        # transcript_file = None
        # for ext in ("vtt", "srt", "json"):
        #     candidate = TRANS_DIR / f"{final_base}.{ext}"
        #     if candidate.exists():
        #         transcript_file = candidate
        #         break

        # if not transcript_file:
        #     print("  transcript file not found after download, skipping")
        #     progress[video_id] = {"status": "transcript_not_found_after_dl", "title": title, "updated_at": time.time()}
        #     save_progress(progress)
        #     continue

        # Convert to audio
        audio_path = AUDIO_DIR / f"{final_base}.wav"
        try:
            print("  converting to 16kHz mono WAV for ASR...")
            convert_to_wav(video_path, audio_path)
        except subprocess.CalledProcessError as e:
            print(f"  ERROR during ffmpeg conversion: {e}")
            progress[video_id] = {"status": "ffmpeg_error", "error": str(e), "title": title, "updated_at": time.time()}
            save_progress(progress)
            continue

        print("  done")
        progress[video_id] = {
            "status": "done",
            "title": title,
            "video_path": str(video_path),
            "audio_path": str(audio_path),
            "updated_at": time.time(),
        }
        save_progress(progress)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        default = ROOT / "outputs" / "A_E - Videos_20260211T044514Z.filtered.json"
        print("Usage: python download_videos.py <filtered_json_path>")
        print(f"Defaulting to {default}")
        filtered = str(default)
    else:
        filtered = sys.argv[1]

    main(filtered)
