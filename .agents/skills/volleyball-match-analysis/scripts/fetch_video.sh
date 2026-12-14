#!/usr/bin/env bash
# Download a match video from YouTube with youtubedr.
# Usage: fetch_video.sh <YouTube URL> [output dir, default ./video] [quality, default hd1080]
# Exit codes: 0 = downloaded (path printed on the last line), 2 = tool missing, 3 = download failed
#             (often HTTP 403: ask the human to download it manually into the output dir).
set -u
URL="${1:?usage: fetch_video.sh <YouTube URL> [outdir] [quality]}"
OUT="${2:-./video}"
Q="${3:-hd1080}"
mkdir -p "$OUT"

if ! command -v youtubedr >/dev/null 2>&1; then
  echo "youtubedr is not installed (go install github.com/kkdai/youtube/v2/cmd/youtubedr@latest, or brew install youtubedr)." >&2
  exit 2
fi

marker="$(mktemp)"
if youtubedr download -d "$OUT" -q "$Q" "$URL"; then
  f="$(find "$OUT" -type f -newer "$marker" \( -name '*.mp4' -o -name '*.mkv' -o -name '*.webm' \) | head -1)"
  rm -f "$marker"
  echo "downloaded: ${f:-<check $OUT>}"
  exit 0
fi
rm -f "$marker"
echo "DOWNLOAD FAILED for $URL (often HTTP 403 from YouTube)." >&2
echo "Ask the human to download the video manually and put it in: $OUT" >&2
exit 3
