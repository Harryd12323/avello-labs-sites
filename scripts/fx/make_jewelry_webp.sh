#!/bin/sh
# make_jewelry_webp.sh
#
# Turns the PNG masters from real_jewelry.py into the WebP files the site
# uses, in assets/fx/img/jewelry/. Needs cwebp (/opt/homebrew/bin/cwebp).
#
#   sh scripts/fx/make_jewelry_webp.sh MASTERS_DIR
#
# MASTERS_DIR is the OUT folder given to real_jewelry.py. Only masters
# that exist are converted, so it is safe to run after a partial render.
# Each file starts at a good quality and steps down until it fits its budget.
set -e
SRC="${1:?usage: make_jewelry_webp.sh MASTERS_DIR}"
DST="$(cd "$(dirname "$0")/../.." && pwd)/assets/fx/img/jewelry"
CWEBP="${CWEBP:-cwebp}"
mkdir -p "$DST/flip" "$DST/flip-s" "$DST/pieces"

# enc IN OUT MAX_BYTES START_Q [extra cwebp options...]
enc() {
  in="$1"; out="$2"; max="$3"; q="$4"; shift 4
  [ -f "$in" ] || return 0
  while :; do
    "$CWEBP" -quiet -m 6 -q "$q" "$@" "$in" -o "$out"
    size=$(wc -c < "$out" | tr -d ' ')
    if [ "$size" -le "$max" ] || [ "$q" -le 40 ]; then break; fi
    q=$((q - 3))
  done
  echo "$out  q=$q  $((size / 1024)) KB"
}

# hero stills, under 180 KB
enc "$SRC/hero-wide.png" "$DST/hero-wide.webp" 180000 84 -sharp_yuv
enc "$SRC/hero-tall.png" "$DST/hero-tall.webp" 180000 84 -sharp_yuv

# turntable: 120 frames, 800px RGBA at 30 KB or less (this WebP is only the fallback; make_avif.py makes the
# AVIF most visitors get, about 9 KB a frame). The tile's small set is every third frame: 40 at 400px, 10 KB or less.
i=1
while [ $i -le 120 ]; do
  n=$(printf '%03d' $i)
  enc "$SRC/flip/f_$n.png" "$DST/flip/f_$n.webp" 30000 80 -alpha_q 90
  if [ $(( (i - 1) % 3 )) -eq 0 ]; then
    k=$(printf '%03d' $(( (i - 1) / 3 + 1 )))
    enc "$SRC/flip/f_$n.png" "$DST/flip-s/f_$k.webp" 10000 80 -alpha_q 85 -resize 400 400
  fi
  i=$((i + 1))
done
enc "$SRC/flip-start.png" "$DST/flip-start.webp" 35000 84 -alpha_q 90
enc "$SRC/flip-end.png" "$DST/flip-end.webp" 35000 84 -alpha_q 90

# gallery pieces, under 45 KB
i=1
while [ $i -le 8 ]; do
  n=$(printf '%02d' $i)
  enc "$SRC/pieces/p_$n.png" "$DST/pieces/p_$n.webp" 45000 84 -sharp_yuv
  i=$((i + 1))
done
