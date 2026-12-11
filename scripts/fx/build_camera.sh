#!/bin/zsh
# build_camera.sh -- turns the PNG frames from real_camera.py into the site's WebP files; then run make_avif.py.
#
#   scripts/fx/build_camera.sh [MASTERS]      # default ~/.cache/avello-fx-masters/real/camera (holds d/ and m/)
#
# seq/d_001..096 (1600x900, desktop), seq/m_001..096 (720x1280, phones), seq-s/s_001..032 (480x270: every third desktop
# frame, for the tile on /styles/). Each at the best quality that fits its budget.
set -e
SRC=${1:-$HOME/.cache/avello-fx-masters/real/camera}
DST=${0:A:h}/../../assets/fx/img/camera
CWEBP=${CWEBP:-/opt/homebrew/bin/cwebp}
mkdir -p $DST/seq $DST/seq-s
enc() {   # in out maxKB [w h]
  local in=$1 out=$2 max=$(( $3 * 1024 )) rs=()
  [[ -f $in ]] || { echo "missing $in"; return 0; }
  [[ -n $4 ]] && rs=(-resize $4 $5)
  for q in 82 76 70 64 58 52 46 40 34; do
    $CWEBP -quiet -q $q -m 6 -sharp_yuv $rs $in -o $out
    (( $(stat -f %z $out) <= max )) && return 0
  done
  echo "over budget: $out"
}
for i in {1..96}; do
  n=$(printf %03d $i)
  enc $SRC/d/frame_$n.png $DST/seq/d_$n.webp 70
  enc $SRC/m/frame_$n.png $DST/seq/m_$n.webp 56
done
for i in {1..32}; do
  enc $SRC/d/frame_$(printf %03d $(( i * 3 - 2 ))).png $DST/seq-s/s_$(printf %03d $i).webp 12 480 270
done
echo done
