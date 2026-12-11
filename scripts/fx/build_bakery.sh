#!/bin/zsh
# Bakery showcase images: turns the PNG masters from real_bakery.py into the WebP files.
#   scripts/fx/build_bakery.sh <masters-dir>      the folder real_bakery.py rendered into
set -e
HERE=${0:A:h}
REPO=${HERE:h:h}
SRC=${1:?masters directory}
OUT=$REPO/assets/fx/img/bakery
CWEBP=${CWEBP:-/opt/homebrew/bin/cwebp}
mkdir -p "$OUT/menu" "$OUT/reveal"
conv() {  # src dst width height quality
  [[ -f "$SRC/$1.png" ]] || { echo "missing $SRC/$1.png"; return; }
  "$CWEBP" -quiet -q $5 -m 6 -sharp_yuv -resize $3 $4 "$SRC/$1.png" -o "$OUT/$2.webp"
  echo "$2.webp $(( $(stat -f%z "$OUT/$2.webp") / 1024 )) KB"
}
conv hero-wide hero-wide 1920 1200 80
conv hero-tall hero-tall 1000 1600 80
for i in 1 2 3 4 5 6; do conv m_0$i menu/m_0$i 800 600 78; done
conv reveal-before reveal/before 1600 1200 78
conv reveal-after reveal/after 1600 1200 78
conv reveal-before reveal/before-s 800 600 78
conv reveal-after reveal/after-s 800 600 78
