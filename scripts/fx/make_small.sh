#!/bin/sh
# make_small.sh
#
# The small pictures used by the showcase tiles and sample-site cards on /styles/, made from the PNG masters
# of the three render scripts. Run it after the masters exist and the big WebP files have been made.
#
#   sh scripts/fx/make_small.sh MASTERS
#
# MASTERS holds three folders: jewelry/ (real_jewelry.py), bakery/ (real_bakery.py) and
# build/ (render_build.py, BUILD_OUT). Masters that are missing are skipped.
set -e
SRC="${1:?usage: make_small.sh MASTERS}"
DST="$(cd "$(dirname "$0")/../.." && pwd)/assets/fx/img"
CWEBP="${CWEBP:-/opt/homebrew/bin/cwebp}"
small() {  # in out width height
  [ -f "$1" ] || { echo "missing $1"; return 0; }
  mkdir -p "$(dirname "$2")"
  "$CWEBP" -quiet -m 6 -q 72 -sharp_yuv -resize "$3" "$4" "$1" -o "$2"
}
# cover IN OUT W H : scale to fill W x H, then cut the middle out (for pictures with a different shape)
cover() {
  [ -f "$1" ] || { echo "missing $1"; return 0; }
  mkdir -p "$(dirname "$2")"
  /opt/homebrew/bin/ffmpeg -loglevel error -y -i "$1" -vf "scale=$3:$4:force_original_aspect_ratio=increase,crop=$3:$4" "$2.png"
  "$CWEBP" -quiet -m 6 -q 72 -sharp_yuv "$2.png" -o "$2"
  /bin/rm -f "$2.png"
}
cover "$SRC/jewelry/hero-wide.png" "$DST/jewelry/hero-s.webp" 800 500
cover "$SRC/bakery/hero-wide.png" "$DST/bakery/hero-s.webp" 800 500
cover "$SRC/build/seq/d_060.png" "$DST/build/card-s.webp" 800 500
for i in 1 2 3 4 5 6 7 8; do
  small "$SRC/jewelry/pieces/p_0$i.png" "$DST/jewelry/pieces-s/p_0$i.webp" 320 400
  small "$SRC/build/projects/p_0$i.png" "$DST/build/projects-s/p_0$i.webp" 320 400
done
for i in 1 2 3 4 5 6; do small "$SRC/bakery/m_0$i.png" "$DST/bakery/menu-s/m_0$i.webp" 400 300; done
echo "small pictures done"
