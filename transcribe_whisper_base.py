"""
Transcribe audio using Whisper (base) by chunking audio per VTT timestamps from existing transcripts.

What it does:
- Loads `downloads/progress.json` to iterate videos.
- For each entry with `audio_path` and `transcript_path` (VTT), parses the VTT cues and extracts corresponding audio segments.
- Performs light ASR preprocessing: resample to 16 kHz, mono, normalize, trim leading/trailing silence.
- Uses OpenAI's whisper local package (model name "base") to transcribe each chunk.
- Writes a new VTT file into `downloads/transcripts_whisper_base/` with the same timestamps but Whisper text.

Usage:
    python transcribe_whisper_base.py --progress downloads/progress.json

Notes / requirements:
- Requires ffmpeg installed and available on PATH for pydub.
- Install Python deps from `requirements.txt`.
"""

import argparse
import json
import logging
import math
import os
import re
import tempfile
from pathlib import Path

import subprocess
import webvtt
try:
    from pydub import AudioSegment, effects, silence  # optional; used if available
    HAS_PYDUB = True
except Exception:
    HAS_PYDUB = False

# Try importing Whisper implementations. On Windows the PyPI package named
# "whisper" (unrelated) can cause failures when trying to load libc. The
# recommended package is `openai-whisper` (import name `whisper`). If you
# want speed, `faster-whisper` is an alternative (different API).
WHISPER_IMPL = None
whisper_model = None
try:
    import whisper

    WHISPER_IMPL = "whisper"
except Exception:
    try:
        # faster-whisper fallback
        from faster_whisper import WhisperModel

        WHISPER_IMPL = "faster_whisper"
    except Exception:
        raise ImportError(
            "No usable Whisper implementation found.\n"
            "Install the official OpenAI package: `pip install openai-whisper`\n"
            "Or install `faster-whisper` for better performance: `pip install faster-whisper`\n"
            "If you previously installed a PyPI package named `whisper`, uninstall it: `pip uninstall whisper`\n"
        )
from tqdm import tqdm


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def vtt_timestamp_to_seconds(ts: str) -> float:
    # VTT format: HH:MM:SS.mmm or MM:SS.mmm
    parts = ts.strip().split(":")
    parts = [p.replace("\u200e", "") for p in parts]
    parts = [p.replace("\u200f", "") for p in parts]
    parts = [p for p in parts if p != ""]
    parts = [float(x) for x in parts]
    if len(parts) == 3:
        h, m, s = parts
    elif len(parts) == 2:
        h = 0.0
        m, s = parts
    else:
        raise ValueError(f"Unexpected timestamp format: {ts}")
    return h * 3600.0 + m * 60.0 + s


def seconds_to_vtt_timestamp(seconds: float) -> str:
    # Format: HH:MM:SS.mmm (VTT wants full hour field)
    if seconds < 0:
        seconds = 0.0
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"


def clean_text(text: str) -> str:
    # Basic post-processing: collapse whitespace, strip
    text = re.sub(r"\s+", " ", text).strip()
    # Ensure proper spacing for punctuation
    text = re.sub(r"\s+([,!.?;:])", r"\1", text)
    return text


def preprocess_segment(seg):
    # pydub-based preprocessing (only used when pydub is available)
    seg = seg.set_frame_rate(16000).set_channels(1).set_sample_width(2)
    seg = effects.normalize(seg)
    trimmed = silence.strip_silence(seg, silence_len=150, silence_thresh=-40)
    return trimmed


def transcribe_chunks(model, audio_path: Path, cues: list) -> list:
    outputs = []
    for cue in tqdm(cues, desc=f"Chunks for {audio_path.name}"):
        start_s = vtt_timestamp_to_seconds(cue.start)
        end_s = vtt_timestamp_to_seconds(cue.end)
        if end_s <= start_s:
            logging.warning("Skipping zero-length cue: %s - %s", cue.start, cue.end)
            outputs.append("")
            continue

        # Create a temporary wav by using ffmpeg to extract the segment and convert to 16kHz mono
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmpf:
            tmp_path = tmpf.name

        try:
            # ffmpeg -i INPUT -ss START -to END -ar 16000 -ac 1 -y OUTPUT
            cmd = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(audio_path),
                "-ss",
                f"{start_s}",
                "-to",
                f"{end_s}",
                "-ar",
                "16000",
                "-ac",
                "1",
                "-sample_fmt",
                "s16",
                "-y",
                tmp_path,
            ]
            subprocess.run(cmd, check=True)

            print(f'{WHISPER_IMPL} transcribing chunk: {cue.start} --> {cue.end} ({end_s - start_s:.2f}s)')

            # Quick safety: skip extremely short audio files which can destabilize decoding
            try:
                import wave

                with wave.open(tmp_path, "rb") as wf:
                    frames = wf.getnframes()
                    rate = wf.getframerate() or 16000
                    duration = frames / float(rate)
            except Exception:
                duration = None

            if duration is not None and duration < 0.01:
                # Too short to transcribe reliably
                logging.warning("Skipping very short chunk (%.4fs): %s - %s", duration, cue.start, cue.end)
                outputs.append("")
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
                continue

            # if WHISPER_IMPL == "whisper":
            # Force fp16 off to avoid fp16-related numerical instability on some GPUs.
            # The official whisper.transcribe supports fp16 kwarg.
            try:
                res = model.transcribe(tmp_path, language="en", verbose=False, fp16=False)
                text = res.get("text", "")
            except ValueError as ve:
                # Common failure: NaN logits during sampling/decoding on GPU.
                # Retry once by moving the model to CPU (if torch available) and re-running.
                msg = str(ve).lower()
                if "nan" in msg or "logits" in msg:
                    logging.warning("NaN logits detected during transcription; retrying on CPU...")
                    try:
                        import torch

                        # attempt to reload or move model to cpu
                        try:
                            model.to("cpu")
                        except Exception:
                            # fallback: reload model on cpu
                            try:
                                model = whisper.load_model(model_size if 'model_size' in globals() else 'base', device="cpu")
                            except Exception:
                                pass
                        res = model.transcribe(tmp_path, language="en", verbose=False, fp16=False)
                        text = res.get("text", "")
                    except Exception:
                        logging.exception("Retry on CPU also failed")
                        raise
                else:
                    raise
            # else:
            #     segments, info = model.transcribe(str(tmp_path), language="en", beam_size=5)
            #     texts = [s.text for s in segments]
            #     text = " ".join(texts)
            print(f"Whisper transcribed text: {text}")
            text = clean_text(text)
            outputs.append(text)
        except Exception as e:
            logging.exception("Error transcribing chunk: %s", e)
            outputs.append("")
        finally:
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    return outputs

videos_transcript_missing = []
def process_single_entry(model, key: str, meta: dict, out_dir: Path):
    audio_path = meta.get("audio_path")
    transcript_path = meta.get("transcript_path")
    # Return True if processing produced an output VTT, False otherwise.
    if not audio_path or not transcript_path:
        global videos_transcript_missing
        videos_transcript_missing.append(key)
        logging.info("Skipping %s: no audio or transcript path. %s --- %s", key, audio_path, transcript_path)
        return False
    audio_p = Path(audio_path)
    vtt_p = Path(transcript_path)
    if not audio_p.exists() or not vtt_p.exists():
        logging.warning("Files missing for %s: audio exists=%s, vtt exists=%s, vtt path=%s", key, audio_p.exists(), vtt_p.exists(), vtt_p)
        return False

    logging.info("Processing %s", key)
    try:
        # parse vtt cues
        cues = list(webvtt.read(str(vtt_p)))

        # transcribe each cue
        texts = transcribe_chunks(model, audio_p, cues)

        # build output vtt file with same timestamps
        out_name = vtt_p.stem + "_whisper_base.vtt"
        out_path = out_dir / out_name
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("WEBVTT\n\n")
            for cue, text in zip(cues, texts):
                start_ts = seconds_to_vtt_timestamp(vtt_timestamp_to_seconds(cue.start))
                end_ts = seconds_to_vtt_timestamp(vtt_timestamp_to_seconds(cue.end))
                f.write(f"{start_ts} --> {end_ts}\n")
                f.write(text + "\n\n")

        logging.info("Wrote whisper VTT: %s", out_path)
        return True
    except Exception:
        logging.exception("Error processing entry %s", key)
        return False


def main(args):
    progress_path = Path(args.progress)
    if not progress_path.exists():
        raise SystemExit(f"progress file not found: {progress_path}")

    with open(progress_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    out_dir = Path(progress_path.parent) / "transcripts_whisper_base"
    out_dir.mkdir(parents=True, exist_ok=True)

    model_size = getattr(args, "model", "base")
    logging.info("Loading Whisper model '%s' (this may take a while)...", model_size)
    try:
        import torch

        device = "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        device = "cpu"

    if WHISPER_IMPL == "whisper":
        # Official OpenAI whisper (requires torch)
        model = whisper.load_model(model_size)
    else:
        # faster-whisper model creation
        # device selection: prefer GPU if available, otherwise CPU
        model = WhisperModel(model_size, device=device)

    # iterate entries
    for key, meta in tqdm(list(data.items()), desc="Videos"):
        # skip videos already processed
        if meta.get("transcription_status") == "done":
            logging.info("Skipping %s: transcription_status already 'done'", key)
            continue

        try:
            processed = process_single_entry(model, key, meta, out_dir)
            if processed:
                # mark as done and write progress file after each processed audio
                data.setdefault(key, {})["transcription_status"] = "done"
                try:
                    # write atomically to avoid corruption if interrupted
                    with tempfile.NamedTemporaryFile(mode="w", delete=False, dir=progress_path.parent, encoding="utf-8") as tf:
                        json.dump(data, tf, indent=2, ensure_ascii=False)
                        tf.flush()
                        try:
                            os.fsync(tf.fileno())
                        except Exception:
                            pass
                        tmp_name = tf.name
                    os.replace(tmp_name, str(progress_path))
                    logging.info("Updated progress file: %s", progress_path)
                except Exception:
                    logging.exception("Failed to write progress file after processing %s", key)
        except Exception:
            logging.exception("Failed processing %s", key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Transcribe audio per VTT cues using Whisper base")
    parser.add_argument("--progress", default="downloads/progress.json", help="Path to progress.json")
    args = parser.parse_args()
    main(args)

    with open('video_transcript_missing.json', 'w') as f:
        f.write(json.dumps(videos_transcript_missing))
    
