#!/bin/bash
# The press kit's images (/press/), from the approved store art (macOS sips + zip; no other tools). Nothing is drawn.
#   screenshots: store kit v11 (1.0.7 look, 28 Nov 2026), store_kit/v11_2026-11-28/screens/play_en_0{1..8}.png;
#                frame 5 from store_kit/listing_1207/play/en-US/phone_05.png (Ice Ring, 6 Dec 2026)
#   key art:     v11 feature graphic master (the in-game six-hero group render + logo)
#   castle art:  App Store header R1 (PO approved 21 Nov 2026, store_kit/v9_2026-11-21/appstore/PO_APPROVAL.json)
#   Blom:        v11 in-game Blom render, 921 x 1927 (store_kit/v11_2026-11-28/masters/blom_render_v11.png)
# No painted Grimdorn anywhere (PO 20 Nov 2026): the old key art (C1 R2) is no longer offered.
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)"; I="$S/assets/img"; P="$S/assets/press"; mkdir -p "$I" "$P"
K=/Users/tomdebruijn/Dev/bombworld-status/store_kit
for i in 1 2 3 4 5 6 7 8; do   # web sizes: shot1..8 from tools/make_images.sh
  f=$K/v11_2026-11-28/screens/play_en_0$i.png
  [ $i = 5 ] && f=$K/listing_1207/play/en-US/phone_05.png   # Ice Ring caption (1.0.11 listing fix, 6 Dec 2026)
  sips -s format jpeg -s formatOptions 85 "$f" --out "$P/boombaland-screenshot-$i.jpg" >/dev/null
done
FG=$K/v11_2026-11-28/masters/feature_graphic_2048x1000_v11_heroes.png
HD=$K/v9_2026-11-21/appstore/header_R1_approved.png
BL=$K/v11_2026-11-28/masters/blom_render_v11.png
sips --resampleWidth 640 -s format jpeg -s formatOptions 62 "$HD" --out "$I/press-castle-640.jpg" >/dev/null   # download thumbnail
sips -s format jpeg -s formatOptions 88 "$FG" --out "$P/boombaland-key-art-heroes-2048x1000.jpg" >/dev/null
sips -s format jpeg -s formatOptions 88 "$HD" --out "$P/boombaland-castle-heroes-3840x1646.jpg" >/dev/null
sips -s format png "$BL" --out "$P/boombaland-blom-921x1927.png" >/dev/null   # full size, no upscale
rm -f "$P/boombaland-blom-1024x1536.png"   # the v8 painted cut-out
rm -f "$P/boombaland-key-art-2048x1000.jpg"   # painted Grimdorn (PO 20 Nov 2026)
# everything in one zip (stored, the images are compressed already)
rm -f "$P/boombaland-press-kit.zip"
( cd "$P" && zip -q -0 -X boombaland-press-kit.zip boombaland-app-icon-1024.png boombaland-logo.png \
    boombaland-key-art-heroes-2048x1000.jpg boombaland-castle-heroes-3840x1646.jpg boombaland-castle-logo-1920x1080.jpg \
    boombaland-blom-921x1927.png boombaland-screenshot-{1,2,3,4,5,6,7,8}.jpg )
