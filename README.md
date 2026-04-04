
# Enhancing Law-Enforcement Audio Transcription: A LoRA-Based Adaptation of Whisper for BWC Footage

**Author:** Vivek Senthil  
**Date:** April 2026

---

## Project Overview

This project automates the download of YouTube videos, manual (non-auto) subtitles, and conversion to ASR-ready audio. It also provides tools for transcript normalization, WER (Word Error Rate) analysis, and comparison of manual vs. ASR-generated transcripts.

---

## Project Framework

![Whisper Model Architecture](outputs/whisper_arch.jpg)
*Figure 1: Whisper model architecture for speech-to-text (source: https://doi.org/10.3390/electronics13214227).* 


![Low-Rank Adaptaion](outputs/LoRA.png)
*Figure 2: Low Rank Adaptation architecture(Source: https://doi.org/10.3390/electronics13214227
L)*


---

## Setup & Installation

1. **Clone the repository and enter the project directory.**
2. **Install Python dependencies:**
	```powershell
	python -m pip install -r requirements.txt
	```
3. **Install ffmpeg:**
	- With Chocolatey (Windows):
	  ```powershell
	  choco install ffmpeg -y
	  ```
	- Or download from [ffmpeg.org](https://ffmpeg.org/) and add to PATH.

---

## Data Preparation & Pipeline Usage

### 1. Download Videos, Subtitles, and Audio

Run the main script (defaults to the filtered file in `outputs/`):

```powershell
python download_videos.py
# or specify a file
python download_videos.py "outputs\A_E - Videos_20260211T044514Z.filtered.json"
```

**Folders created:**
- `downloads/videos` — downloaded video files
- `downloads/audio` — converted WAV files (16 kHz mono PCM)
- `downloads/transcripts` — manual transcript files (.vtt/.srt)

Progress is tracked in `downloads/progress.json` for resumable runs.

### 2. Transcript Normalization & Inspection

Scripts in `scripts/` provide utilities for inspecting and comparing transcript files:
- `scripts/inspect_transcript_filenames.py` — checks filename matches between reference and hypothesis transcripts.
- `update_transcript_paths.py` — updates transcript paths as needed.

### 3. Transcription with Whisper

To generate ASR transcripts using out-of-the-box Whisper_base:
```powershell
python transcribe_whisper_base.py --progress downloads/progress.json
```
Outputs are written to `downloads/transcripts_whisper_base/`.

### 4. WER Analysis & Evaluation

Use the notebook `notebooks/wer_analysis.ipynb` for interactive analysis.

---

## Key Results


![WER Results by Split](outputs/wer_summary_table.png)

*Figure 3: Whisper Base Model — WER Results by Data Split (train/val/test).* 

**Sample WER Table:**

| File | WER | Edits | Ref Words |
|------|-----|-------|-----------|
| Driver Crashes While Fleeing Police | 0.38 | 232 | 612 |
| Live PD: Driver Without License | 0.47 | 416 | 878 |
| Live PD: Multiple Crashes | 0.79 | 526 | 667 |
| Live PD: Ranch Dressing Dispute | 0.69 | 489 | 709 |
| Live PD: Seatbelt Saves Driver | 0.52 | 313 | 605 |
| Police Find Heroine in Tire | 0.38 | 158 | 418 |
| **OVERALL** | **0.55** | **2134** | **3889** |

See also: `outputs/wer_verification_train.csv` and figures in `outputs/` for more details.

---

## References & Acknowledgments

- Built using [yt-dlp](https://github.com/yt-dlp/yt-dlp), [ffmpeg](https://ffmpeg.org/), and [OpenAI Whisper](https://github.com/openai/whisper).

---


If you want to run the full pipeline yourself against your `downloads/progress.json` file:

```cmd
python transcribe_whisper_base.py --progress downloads/progress.json
```

Notes:
- The script will write Whisper-generated VTTs to a `transcripts_whisper_base/` folder next to the provided progress file.
- If `pydub` fails to import because of missing `audioop` on some Python builds, the pipeline falls back to using `ffmpeg` for segment extraction.