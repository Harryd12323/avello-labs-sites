#!/bin/zsh
# build_webp.sh -- turn the PNG masters from render_build.py into the site's WebP files.
#
#   scripts/fx/build_webp.sh            # everything that has a PNG master
#   BUILD_OUT=/some/dir scripts/fx/build_webp.sh
#
# Each file is encoded at the best quality that fits its size budget.
set -e
SRC=${BUILD_OUT:-$HOME/.cache/avello-fx-masters/build}
DST=${0:A:h}/../../assets/fx/img/build
CWEBP=${CWEBP:-/opt/homebrew/bin/cwebp}
mkdir -p $DST/seq $DST/seq-s $DST/reveal $DST/projects $DST/services

# enc <in.png> <out.webp> <max KB> [width height]
enc() {
  local in=$1 out=$2 max=$(( $3 * 1024 )) rs=()
  [[ -f $in ]] || return 0
  [[ -n $4 ]] && rs=(-resize $4 $5)
  for q in 82 74 66 58 50 44 38 34 30; do
    $CWEBP -quiet -q $q -m 6 -sharp_yuv -af $rs $in -o $out
    (( $(stat -f %z $out) <= max )) && return 0
  done
  echo "over budget: $out"
}

for i in {1..60}; do
  n=$(printf %03d $i)
  # the gravel, grass and trees are costly to encode, so the frames are a little smaller than the 1280x720 masters
  enc $SRC/seq/d_$n.png $DST/seq/d_$n.webp 60 1120 630
  enc $SRC/seq/m_$n.png $DST/seq/m_$n.webp 48 576 1024
done
for i in {1..30}; do      # thumbnail player: every second desktop frame
  enc $SRC/seq/d_$(printf %03d $(( i * 2 - 1 ))).png $DST/seq-s/s_$(printf %03d $i).webp 14 480 270
done
for n in framed finished; do
  enc $SRC/reveal/$n.png $DST/reveal/$n.webp 188
  enc $SRC/reveal/$n.png $DST/reveal/$n-s.webp 59 800 600
done
for i in {1..8}; do enc $SRC/projects/p_0$i.png $DST/projects/p_0$i.webp 54; done
for i in {1..6}; do enc $SRC/services/s_0$i.png $DST/services/s_0$i.webp 54; done
echo done
