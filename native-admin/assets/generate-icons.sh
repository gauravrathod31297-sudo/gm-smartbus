#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
for mode in client super; do
  source="$ROOT/assets/$mode-admin.svg"
  app="$ROOT/apps/${mode}_admin"
  inkscape "$source" --export-type=png --export-width=1024 \
    --export-filename="$ROOT/assets/$mode-admin-1024.png" >/dev/null
  magick "$ROOT/assets/$mode-admin-1024.png" -resize 512x512 "$ROOT/assets/$mode-admin-512.png"
  android_icon="$ROOT/../android-console/app/src/$(test "$mode" = super && echo platform || echo client)/res/drawable/ic_smartbus_console.png"
  mkdir -p "$(dirname "$android_icon")"
  magick "$ROOT/assets/$mode-admin-1024.png" -resize 512x512 "$android_icon"
  iconset="$app/ios/Runner/Assets.xcassets/AppIcon.appiconset"
  python3 - "$iconset/Contents.json" <<'PY' | while IFS=$'\t' read -r filename pixels; do
import json,sys
for image in json.load(open(sys.argv[1]))['images']:
    if image.get('filename'):
        print(f"{image['filename']}\t{round(float(image['size'].split('x')[0]) * int(image['scale'][0]))}")
PY
    magick "$ROOT/assets/$mode-admin-1024.png" -resize "${pixels}x${pixels}" "$iconset/$filename"
  done
  magick "$ROOT/assets/$mode-admin-1024.png" \
    \( +clone -resize 16x16 \) \( +clone -resize 32x32 \) \
    \( +clone -resize 48x48 \) \( +clone -resize 64x64 \) \
    \( +clone -resize 128x128 \) \( +clone -resize 256x256 \) \
    -delete 0 "$app/windows/runner/resources/app_icon.ico"
done
