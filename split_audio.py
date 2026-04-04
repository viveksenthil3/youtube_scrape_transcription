import os
import shutil
from difflib import get_close_matches

# Paths
AUDIO_DIR = 'downloads/audio'
SPLIT_DIR = 'downloads/splits/transcripts_normalised'
OUTPUT_DIR = 'downloads/audio_split'
SPLITS = ['train', 'test', 'val']
UNMATCHED_DIR = os.path.join(OUTPUT_DIR, 'unmatched')

# Ensure output directories exist
for split in SPLITS:
    os.makedirs(os.path.join(OUTPUT_DIR, split), exist_ok=True)
os.makedirs(UNMATCHED_DIR, exist_ok=True)

# List audio files
all_audio = os.listdir(AUDIO_DIR)

# Helper to find best audio match for a transcript

def find_audio(transcript_name, audio_files):
    # Remove extension and trailing unique part from transcript
    base = transcript_name.rsplit('.en', 1)[0]
    # Find closest match in audio files
    matches = get_close_matches(base, [a.rsplit('.wav', 1)[0] for a in audio_files], n=1, cutoff=0.7)
    if matches:
        # Re-append .wav
        audio_name = matches[0] + '.wav'
        if audio_name in audio_files:
            return audio_name
    return None

unmatched = []

for split in SPLITS:
    split_path = os.path.join(SPLIT_DIR, split)
    for transcript in os.listdir(split_path):
        audio_name = find_audio(transcript, all_audio)
        if audio_name:
            src = os.path.join(AUDIO_DIR, audio_name)
            dst = os.path.join(OUTPUT_DIR, split, audio_name)
            shutil.copy2(src, dst)
        else:
            unmatched.append(transcript)
            # Optionally, log transcript name to unmatched folder

# Log unmatched transcripts
with open(os.path.join(UNMATCHED_DIR, 'unmatched.txt'), 'w', encoding='utf-8') as f:
    for name in unmatched:
        f.write(name + '\n')

print(f"Done. Unmatched transcripts: {len(unmatched)}. See {os.path.join(UNMATCHED_DIR, 'unmatched.txt')}")
