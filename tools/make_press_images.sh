#!/bin/bash
# The press kit's images (/press/), from the approved store art (macOS sips + zip; no other tools). Nothing is drawn.
#   screenshots: the live store set, store_kit/listing_1209c/play/en-US/phone_0{1..8}.png (2560 x 1440; 17 Dec 2026)
#   key art:     the live store set frame 1 (listing_1209c phone_01: the six current heroes + logo), 2560 x 1440
#   castle art:  App Store header R1 (PO approved 21 Nov 2026, store_kit/v9_2026-11-21/appstore/PO_APPROVAL.json)
#   Blom:        the current Blom (store frame 1 end card model), 968 x 2028 (store_kit/masters/blom_render_1217_968x2028.png)
# No painted Grimdorn anywhere (PO 20 Nov 2026): the old key art (C1 R2) is no longer offered.
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)"; I="$S/assets/img"; P="$S/assets/press"; mkdir -p "$I" "$P"
K=/Users/tomdebruijn/Dev/bombworld-status/store_kit
for i in 1 2 3 4 5 6 7 8; do   # web sizes: shot1..8 from tools/make_images.sh
  f=$K/listing_1209c/play/en-US/phone_0$i.png
  sips -s format jpeg -s formatOptions 85 "$f" --out "$P/boombaland-screenshot-$i.jpg" >/dev/null
done
FG=$K/listing_1209c/play/en-US/phone_01.png   # key art: the live store frame 1, current models (17 Dec 2026)
HD=$K/v9_2026-11-21/appstore/header_R1_approved.png
BL=$K/masters/blom_render_1217_968x2028.png
sips --resampleWidth 640 -s format jpeg -s formatOptions 62 "$HD" --out "$I/press-castle-640.jpg" >/dev/null   # download thumbnail
sips -s format jpeg -s formatOptions 88 "$FG" --out "$P/boombaland-key-art-heroes-2560x1440.jpg" >/dev/null
rm -f "$P/boombaland-key-art-heroes-2048x1000.jpg"   # v11 feature graphic, old hero models
sips -s format jpeg -s formatOptions 88 "$HD" --out "$P/boombaland-castle-heroes-3840x1646.jpg" >/dev/null
sips -s format png "$BL" --out "$P/boombaland-blom-968x2028.png" >/dev/null   # full size, no upscale
rm -f "$P/boombaland-blom-921x1927.png"   # v11 render, old model
rm -f "$P/boombaland-blom-1024x1536.png"   # the v8 painted cut-out
rm -f "$P/boombaland-key-art-2048x1000.jpg"   # painted Grimdorn (PO 20 Nov 2026)
# everything in one zip (stored, the images are compressed already)
rm -f "$P/boombaland-press-kit.zip"
( cd "$P" && zip -q -0 -X boombaland-press-kit.zip boombaland-app-icon-1024.png boombaland-logo.png \
    boombaland-key-art-heroes-2560x1440.jpg boombaland-castle-heroes-3840x1646.jpg boombaland-castle-logo-1920x1080.jpg \
    boombaland-blom-968x2028.png boombaland-screenshot-{1,2,3,4,5,6,7,8}.jpg )
