#!/bin/bash
# Re-creates assets/img/ and assets/press/ from the approved sources (macOS sips + ffmpeg; no other tools).
# Every image here is a resize/re-encode of approved art; nothing is drawn. Sources are listed in IMAGE_SOURCES.md.
set -euo pipefail
S="$(cd "$(dirname "$0")/.." && pwd)"; I="$S/assets/img"; P="$S/assets/press"; mkdir -p "$I" "$P"
B=/Users/tomdebruijn/Dev/bombworld-status; RA=$B/review_assets; SH=$B/store_listing/play/shots_1026; PH=$B/store_listing/play
ICON=$RA/app_icon_2026-11-01/BlomBomb_1024.png   # = Assets/_Project/Art/AppIcon/T_AppIcon_BlomBomb_1024.png (PO 1 Nov: previous icon back)
# opaque: AVIF + JPEG fallback
op(){ sips --resampleWidth "$3" -s format avif -s formatOptions 55 "$1" --out "$I/$2-$3.avif" >/dev/null
      sips --resampleWidth "$3" -s format jpeg -s formatOptions 62 "$1" --out "$I/$2-$3.jpg" >/dev/null; }
# opaque at an exact size (w h, both even): sips --resampleWidth rounds the height, and an odd-height AVIF decodes blank in Chrome
opz(){ sips -z "$4" "$3" -s format avif -s formatOptions 55 "$1" --out "$I/$2-$3.avif" >/dev/null
       sips -z "$4" "$3" -s format jpeg -s formatOptions 62 "$1" --out "$I/$2-$3.jpg" >/dev/null; }
# transparent at an exact size (w h, both even): AVIF + PNG fallback at the smallest width
trz(){ sips -z "$4" "$3" -s format avif -s formatOptions 60 "$1" --out "$I/$2-$3.avif" >/dev/null
       if [ "$3" -le 480 ]; then sips -z "$4" "$3" -s format png "$1" --out "$I/$2-$3.png" >/dev/null; fi; }
# transparent: AVIF + PNG fallback
tr(){ sips --resampleWidth "$3" -s format avif -s formatOptions 60 "$1" --out "$I/$2-$3.avif" >/dev/null
      # PNG fallback (browsers without AVIF) only at the smallest width, to keep the repo and page weight small
      if [ "$3" -le 480 ]; then sips --resampleWidth "$3" -s format png "$1" --out "$I/$2-$3.png" >/dev/null; fi; }
for x in 800 1280 1920; do op $RA/endcard_redo_2026-10-29/C7_R8_background_1920x1080.png hero-castle $x; done
# Home hero (site rehaul 28 Nov 2026): the approved heroes-at-the-castle art (the press download, store v8), full width for
# wide screens and a square crop around the six heroes for phones. Crops only; nothing is drawn.
CH="$P/boombaland-castle-heroes-3840x1646.jpg"
# exact even sizes: sips writes an AVIF with an odd height (1920 x 823) that Chrome decodes as a blank image
for wh in 1280:548 1920:822 2560:1096; do w=${wh%:*}; h=${wh#*:}
  sips -z $h $w -s format avif -s formatOptions 55 "$CH" --out "$I/hero-wide-$w.avif" >/dev/null
  sips -z $h $w -s format jpeg -s formatOptions 62 "$CH" --out "$I/hero-wide-$w.jpg" >/dev/null; done
SQ=$(mktemp -t herosq).png
sips --cropToHeightWidth 1320 1320 --cropOffset 180 1230 "$CH" --out "$SQ" >/dev/null
for x in 720 840 1080; do op "$SQ" hero-square $x; done; rm -f "$SQ"
# The wordmark's master lives IN this repo, so a redrawn wordmark drops in by replacing this one file (IMAGE_NEEDS.md #7b).
WORDMARK="$S/assets/src/boombaland_wordmark.png"   # g164 boombaland_bomb_inside_o_v2.png (PO approved 2 Nov, "this is perfect"), review_assets/logo_fix_2026-11-02/
for x in 480 960; do tr "$WORDMARK" logo $x; done
# store kit v11 (28 Nov 2026; release 1.0.7, PO approved 29 Nov): every picture is an in-game render of the current models
# (screens, the six-hero group render, the Blom render, the feature graphic); nothing painted, nothing carried from v8/v10
V11=$B/store_kit/v11_2026-11-28
# Blom: the in-game render, 921 x 1927 (taller than the old painted 2:3 cut-out)
# Blom (17 Dec 2026: v11's render was the old model): the trailer end card's Blom (store frame 1), rendered alone
# from store_trailer_1203/scene/animatic.blend at frame 3459 (Blender, ortho, transparent), store_kit/masters/blom_render_1217_968x2028.png
for wh in 360:754 720:1506; do trz $B/store_kit/masters/blom_render_1217_968x2028.png blom ${wh%:*} ${wh#*:}; done
# the bosses panel: Grimdorn as he is in the game, cut from store screenshot 3 (PO 20 Nov: no painted Grimdorn anywhere)
# v11 frame 3 is the in-game boss cinematic: a 780x1040 portrait around his head and shoulders, scaled to 570x760
BOSS=$(mktemp -t boss).png
sips --cropToHeightWidth 1040 780 --cropOffset 60 960 $V11/screens/play_en_03.png --out "$BOSS" >/dev/null
sips -z 760 570 "$BOSS" >/dev/null
for x in 360 570; do op "$BOSS" boss $x; done; rm -f "$BOSS"
# the six heroes (17 Dec 2026, cheap-look audit: v11's group showed the old models): the store's frame 1 Blender render
# of the current models (store_kit/listing_1209b/src/blender_endcard_f03459.png, 1920 x 1080), cropped to 1920 x 884
# (rows 196-1080, feet kept); AVIF + JPEG at even heights
EC=$B/store_kit/listing_1209b/src/blender_endcard_f03459.png; ECC=$(mktemp -t heroes).png
sips --cropToHeightWidth 884 1920 --cropOffset 196 0 "$EC" --out "$ECC" >/dev/null
for wh in 480:220 800:368 1440:662; do opz "$ECC" heroes ${wh%:*} ${wh#*:}; done; rm -f "$ECC"
rm -f "$I"/heroes-*.png   # the old transparent strip's PNG fallback
tr $RA/approved_2026-10-30/C8_R1_green.png chest-badge 256
# key art = the live store set's frame 1 (logo over the six current heroes), 16:9 (17 Dec 2026; was v11's 2048 x 1000)
for wh in 1024:576 2048:1152; do opz $B/store_kit/listing_1209c/play/en-US/phone_01.png key-art ${wh%:*} ${wh#*:}; done
i=0
# the store images (PO 4 Nov: "update the images used on the website as well"): the live store set listing_1209c
# (17 Dec 2026, cheap-look audit: the site still showed v11's 1.0.7-look frames). Play phone frames, 16:9, 2560 x 1440.
L1209C=$B/store_kit/listing_1209c/play/en-US
for f in $L1209C/phone_0{1,2,3,4,5,6,7,8}.png; do
  i=$((i+1)); for x in 640 960 1280; do op "$f" shot$i $x; done
done
# the trailer's click-to-play poster is shot1 (TRAILER_POSTER in build.py). The old YouTube-thumbnail poster (painted
# Thorn Guard, "Play free now") was removed on 22 Nov 2026.
# icons and favicons (opaque square icon)
sips -s format png "$ICON" --out "$P/boombaland-app-icon-1024.png" >/dev/null
for x in 192 180 96 48 32 16; do sips -z $x $x -s format png "$ICON" --out "$I/icon-$x.png" >/dev/null; done
cp "$I/icon-180.png" "$S/apple-touch-icon.png"
ffmpeg -loglevel error -y -i "$I/icon-48.png" -i "$I/icon-32.png" -i "$I/icon-16.png" -map 0 -map 1 -map 2 -c png "$S/favicon.ico" 2>/dev/null \
  || ffmpeg -loglevel error -y -i "$I/icon-32.png" "$S/favicon.ico"
# Open Graph stand-in: the approved C7 R8 end card (castle island + R1 logo), 1920x1080 -> 1200x675 -> centre crop 1200x630
ffmpeg -loglevel error -y -i $RA/endcard_redo_2026-10-29/C7_R8.png -vf "scale=1200:675,crop=1200:630" -q:v 3 "$I/og-image-1200x630.jpg"
# press downloads (screenshots, key art, Blom and the zip come from tools/make_press_images.sh, called at the end)
sips -s format jpeg -s formatOptions 88 $RA/endcard_redo_2026-10-29/C7_R8.png --out "$P/boombaland-castle-logo-1920x1080.jpg" >/dev/null
cp "$WORDMARK" "$P/boombaland-logo.png"
"$S/tools/make_press_images.sh"
# every AVIF must have an even pixel height (an odd one decodes blank in Chrome)
bad=0; for f in "$I"/*.avif; do h=$(sips -g pixelHeight "$f" | awk '/pixelHeight/{print $2}')
  if [ $((h % 2)) -ne 0 ]; then echo "odd AVIF height $h: $f" >&2; bad=1; fi; done; [ $bad -eq 0 ]
