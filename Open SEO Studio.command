#!/bin/bash
# Double-click to open SEO Studio. Pick a website folder, or Cancel to try the demo.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  osascript -e 'display dialog "SEO Studio needs Python 3. Install it from python.org, then double-click this again." buttons {"OK"} with icon caution'
  open "https://www.python.org/downloads/"
  exit 1
fi
FOLDER=$(osascript -e 'try' -e 'POSIX path of (choose folder with prompt "Choose the website folder to work on. Click Cancel to try the demo.")' -e 'on error' -e 'return ""' -e 'end try')
[ -z "$FOLDER" ] && FOLDER="$(pwd)/example"
echo "Opening SEO Studio for: $FOLDER"
echo "Keep this window open while you use it. Close it to stop SEO Studio."
exec python3 studio/seo_studio.py --root "$FOLDER" serve
