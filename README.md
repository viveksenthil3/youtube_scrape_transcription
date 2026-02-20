Download videos, transcripts, and convert to ASR-ready audio

What this does
- Reads a filtered JSON exported at `outputs/A_E - Videos_20260211T044514Z.filtered.json` (you can pass a different file)
- For each entry with manual (non-auto) subtitles, downloads the video, downloads the manual transcript, and creates a 16 kHz mono WAV audio file suitable for ASR
- Skips items without manual subtitles and items already processed
- Keeps a resumeable progress file at `downloads/progress.json`

Folders created
- downloads/videos -- downloaded video files
- downloads/audio -- converted WAV files (16 kHz mono PCM)
- downloads/transcripts -- manual transcript files (.vtt/.srt)

Quick start (PowerShell on Windows)

1) Install ffmpeg and Python deps

```powershell
# Install Python deps
python -m pip install -r requirements.txt
# Install ffmpeg (optionally) via choco if you have Chocolatey
choco install ffmpeg -y
# or download from https://ffmpeg.org/ and add to PATH
```

2) Run the script (defaults to the filtered file in `outputs/`):

```powershell
python download_videos.py
# or pass a specific file
python download_videos.py "outputs\A_E - Videos_20260211T044514Z.filtered.json"
```

Resume behavior
- The script writes progress to `downloads/progress.json`. If interrupted, re-running the script will skip entries marked done and continue where it left off.

Notes and assumptions
- Filenames are based on the video title. Titles are sanitized for filesystem safety. If two videos sanitize to the same filename the video_id is appended to the filename to ensure uniqueness.
- The script uses yt-dlp and ffmpeg. Make sure `ffmpeg` is available on your PATH.
- The script will only download manual (non-auto) subtitles. It double-checks via yt-dlp metadata and will skip if none are detected.

If you want tweaks (store files elsewhere, different audio sample rate, download formats), tell me and I can update the script.

## Quick smoke test (run locally)

Ensure ffmpeg is installed and available on PATH. On Windows you can download a build and add the folder containing `ffmpeg.exe` to your PATH.

Install Python deps (recommended in a venv):

```cmd
python -m pip install -r requirements.txt
python -m pip install openai-whisper
```

Run the smoke test which executes the pipeline against the included `test_data` and checks for output:

```cmd
python scripts/run_smoke_test.py
```

The runner uses the `--model tiny` option so the test completes faster and downloads a much smaller model.

If you want to run the full pipeline yourself against your `downloads/progress.json` file:

```cmd
python transcribe_whisper_base.py --progress downloads/progress.json
```

Notes:
- The script will write Whisper-generated VTTs to a `transcripts_whisper_base/` folder next to the provided progress file.
- If `pydub` fails to import because of missing `audioop` on some Python builds, the pipeline falls back to using `ffmpeg` for segment extraction.