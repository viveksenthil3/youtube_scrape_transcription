import yt_dlp
import os
import json
import re
from datetime import datetime


def _safe_filename(s: str) -> str:
    """Create a filesystem-safe filename from a string."""
    s = s.strip()
    # Replace path-unfriendly characters with underscore
    s = re.sub(r"[^A-Za-z0-9 _.-]", "_", s)
    # Collapse multiple underscores
    s = re.sub(r"_+", "_", s)
    return s[:200]


def find_manual_subs(channel_url, output_dir="outputs", min_age_years=None, title_startswith=None):
    """Scan a YouTube channel and save per-video results to a single JSONL file.

    Args:
        channel_url: url of the channel or playlist to scan
        output_dir: directory where the channel-level JSONL file is written
        min_age_years: optional int, only mark videos that are older than or equal to this many years
        title_startswith: optional string, only mark videos whose title starts with this prefix (case-insensitive)

    Returns:
        List of videos that have manual subtitles AND pass the provided filters.
    """
    ydl_opts = {
        'extract_flat': 'in_playlist',  # Fast scanning without downloading
        'dump_single_json': True,
        'quiet': True,
    }

    os.makedirs(output_dir, exist_ok=True)

    print(f"Scanning channel: {channel_url}...\nOutputs will be saved to: {os.path.abspath(output_dir)}")

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        # Get channel metadata and video list
        channel_info = ydl.extract_info(channel_url, download=False)

        if 'entries' not in channel_info:
            print("Could not find any videos.")
            return []

        # Prepare a single output file for this channel/run (JSON Lines)
        channel_title = channel_info.get('title') or channel_info.get('uploader') or channel_url
        run_ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        channel_safe = _safe_filename(channel_title)
        channel_filename = f"{channel_safe}_{run_ts}.jsonl"
        channel_path = os.path.join(output_dir, channel_filename)

        print(f"Writing channel-level output to: {os.path.abspath(channel_path)}")

        videos_with_manual_subs = []

        # Open the channel file once and append one JSON object per line
        try:
            out_fh = open(channel_path, 'a', encoding='utf-8')
        except Exception as e:
            print(f"Failed to open channel output file {channel_path}: {e}")
            out_fh = None

        for entry in channel_info['entries']:
            video_id = entry.get('id')
            video_url = f"https://www.youtube.com/watch?v={video_id}"

            per_video_result = {
                'video_id': video_id,
                'url': video_url,
                'scanned_at': datetime.utcnow().isoformat() + 'Z',
                'error': None,
                'found_manual_subs': False,
                'title': None,
                'languages': [],
                'passes_filters': True,
                'filter_reasons': []
            }

            # Fetch specific metadata for this video
            try:
                meta = ydl.extract_info(video_url, download=False)
                per_video_result['title'] = meta.get('title')

                # Apply title prefix filter (case-insensitive) if requested
                if title_startswith:
                    title_val = (per_video_result['title'] or "")
                    if not title_val.lower().startswith(title_startswith.lower()):
                        per_video_result['passes_filters'] = False
                        per_video_result['filter_reasons'].append(f"title_not_starting_with:{title_startswith}")

                # Apply minimum age filter (based on upload_date) if requested
                if min_age_years is not None:
                    upload_date_str = meta.get('upload_date')
                    if not upload_date_str:
                        per_video_result['passes_filters'] = False
                        per_video_result['filter_reasons'].append('missing_upload_date')
                    else:
                        try:
                            uploaded = datetime.strptime(upload_date_str, '%Y%m%d').date()
                            days_old = (datetime.utcnow().date() - uploaded).days
                            years_old = days_old / 365.25
                            if years_old < float(min_age_years):
                                per_video_result['passes_filters'] = False
                                per_video_result['filter_reasons'].append(f'age_less_than:{min_age_years}')
                        except Exception:
                            per_video_result['passes_filters'] = False
                            per_video_result['filter_reasons'].append('bad_upload_date_format')

                # 'subtitles' contains manual captions; 'automatic_captions' contains AI ones
                if meta.get('subtitles'):
                    languages = list(meta['subtitles'].keys())
                    per_video_result['found_manual_subs'] = True
                    per_video_result['languages'] = languages
                    print(f"[FOUND] {meta.get('title')} | Languages: {', '.join(languages)}")
                    # Only include in the returned list if it also passes filters
                    if per_video_result['passes_filters']:
                        videos_with_manual_subs.append({
                            'title': meta.get('title'),
                            'url': video_url,
                            'languages': languages
                        })
                else:
                    print(f"[SKIPPED] {meta.get('title')} (No manual subtitles)")

            except Exception as e:
                per_video_result['error'] = str(e)
                print(f"Could not analyze {video_url}: {e}")

            # Append this video's result (including filter status) to the channel-level JSONL file
            if out_fh:
                try:
                    out_fh.write(json.dumps(per_video_result, ensure_ascii=False) + "\n")
                except Exception as e:
                    print(f"Failed to append to channel file {channel_path}: {e}")

        if out_fh:
            out_fh.close()

    return videos_with_manual_subs

# Usage
channel = "https://www.youtube.com/@AETV/videos"
results = find_manual_subs(channel, min_age_years=5, title_startswith="Live PD")

print(f"\nFinished! Found {len(results)} videos with manual subtitles.")