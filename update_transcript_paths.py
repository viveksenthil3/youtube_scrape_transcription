import os
import json
import re
import unicodedata

ROOT = os.path.dirname(os.path.abspath(__file__))
PROGRESS_PATH = os.path.join(ROOT, 'downloads', 'progress.json')
TRANSCRIPTS_DIR = os.path.join(ROOT, 'downloads', 'transcripts')


def normalize(s: str) -> str:
    if s is None:
        return ''
    s = unicodedata.normalize('NFKD', s)
    s = s.lower()
    # replace non-alphanumeric with single space
    s = re.sub(r'[^0-9a-z]+', ' ', s)
    s = s.strip()
    return s


def strip_all_extensions(fname: str) -> str:
    base = fname
    # remove repeated extensions like .en-us.vtt
    while True:
        base, ext = os.path.splitext(base)
        if ext == '':
            return base


def find_match_for_title(title: str, candidates: list) -> str:
    norm_title = normalize(title)
    if not norm_title:
        return None

    # First pass: filename base startswith normalized title
    for c in candidates:
        base = strip_all_extensions(c)
        norm_base = normalize(base)
        if norm_base.startswith(norm_title):
            return c

    # Second pass: title is contained in filename
    for c in candidates:
        base = strip_all_extensions(c)
        norm_base = normalize(base)
        if norm_title in norm_base:
            return c

    # Third pass: fuzzy-ish by tokens - all tokens in title appear in filename (order not required)
    title_tokens = [t for t in norm_title.split() if t]
    for c in candidates:
        base = strip_all_extensions(c)
        norm_base = normalize(base)
        if all(tok in norm_base for tok in title_tokens):
            return c

    return None


def main():
    if not os.path.exists(PROGRESS_PATH):
        print('progress.json not found at', PROGRESS_PATH)
        return
    if not os.path.isdir(TRANSCRIPTS_DIR):
        print('transcripts dir not found at', TRANSCRIPTS_DIR)
        return

    with open(PROGRESS_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    candidates = sorted(os.listdir(TRANSCRIPTS_DIR))

    updated = 0
    total = 0
    not_found = []

    for vid, info in data.items():
        total += 1
        if 'transcript_path' in info and info['transcript_path']:
            continue
        title = info.get('title')
        match = find_match_for_title(title, candidates)
        if match:
            abs_path = os.path.abspath(os.path.join(TRANSCRIPTS_DIR, match))
            info['transcript_path'] = abs_path
            updated += 1
        else:
            not_found.append((vid, title))

    # write back
    with open(PROGRESS_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f'Processed {total} entries, added transcript_path for {updated} entries.')
    if not_found:
        print(f'{len(not_found)} entries had no matching transcript. Example(s):')
        for i, (vid, title) in enumerate(not_found[:10]):
            print(f'  - {vid}: {title}')


if __name__ == '__main__':
    main()
