import json
from pathlib import Path

INPUT = Path(r"d:\Codes\MS_AI_capstone\youtube_scrape\outputs\A_E - Videos_20260211T044514Z.jsonl")
OUTPUT = Path(r"d:\Codes\MS_AI_capstone\youtube_scrape\outputs\A_E - Videos_20260211T044514Z.filtered.json")

if not INPUT.exists():
    print(f"Input file not found: {INPUT}")
    raise SystemExit(1)

filtered = []
count_in = 0

with INPUT.open('r', encoding='utf-8') as fh:
    for line in fh:
        line = line.strip()
        if not line:
            continue
        count_in += 1
        try:
            obj = json.loads(line)
        except Exception as e:
            # skip malformed lines but report
            print(f"Skipping malformed line {count_in}: {e}")
            continue
        found = obj.get('found_manual_subs') is True
        # support either 'language' or 'languages' fields
        langs = obj.get('languages', obj.get('language'))
        nonempty_lang = False
        if isinstance(langs, list) and len(langs) > 0:
            nonempty_lang = True
        # also accept a non-empty string
        if isinstance(langs, str) and langs.strip():
            nonempty_lang = True

        if found and nonempty_lang:
            filtered.append(obj)

# write as JSON array
OUTPUT.parent.mkdir(parents=True, exist_ok=True)
with OUTPUT.open('w', encoding='utf-8') as fh:
    json.dump(filtered, fh, ensure_ascii=False, indent=2)

print(f"Input records: {count_in}")
print(f"Filtered records: {len(filtered)}")
print(f"Wrote: {OUTPUT}")
