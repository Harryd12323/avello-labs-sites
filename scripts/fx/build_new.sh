#!/bin/zsh
# build_new.sh -- turns the PNG masters of the newer sample sites into the site's WebP files:
# real_spa.py -> spa/, real_restaurant.py -> restaurant/, real_garden.py -> garden/, real_heating.py -> heating/, real_dental.py -> dental/.
#
#   scripts/fx/build_new.sh [MASTERS]      # default ~/.cache/avello-fx-masters/real (holds spa/ restaurant/ garden/ heating/ dental/)
#
# Masters that don't exist yet are skipped, so it is safe after a partial render. Then run make_avif.py.
set -e
SRC=${1:-$HOME/.cache/avello-fx-masters/real}
DST=${0:A:h}/../../assets/fx/img
CWEBP=${CWEBP:-/opt/homebrew/bin/cwebp}; FF=/opt/homebrew/bin/ffmpeg

# enc <in.png> <out.webp> <max KB> <width> <height> [extra cwebp options]: scaled to fill, middle kept, best quality that fits
enc() {
  local in=$1 out=$2 max=$(( $3 * 1024 )) w=$4 h=$5; shift 5
  [[ -f $in ]] || return 0
  mkdir -p ${out:h}
  $FF -loglevel error -y -i $in -vf "scale=$w:$h:force_original_aspect_ratio=increase:flags=lanczos,crop=$w:$h" $out.png
  for q in 84 78 72 66 60 54 48 42 36 30; do
    $CWEBP -quiet -q $q -m 6 "$@" $out.png -o $out
    (( $(stat -f %z $out) <= max )) && break
  done
  rm -f $out.png
  (( $(stat -f %z $out) <= max )) || echo "over budget: $out"
}

for s in spa restaurant heating dental; do
  enc $SRC/$s/hero-wide.png $DST/$s/hero-wide.webp 190 1920 1200 -sharp_yuv
  enc $SRC/$s/hero-tall.png $DST/$s/hero-tall.webp 130 1000 1600 -sharp_yuv
  enc $SRC/$s/hero-wide.png $DST/$s/hero-s.webp 40 800 500 -sharp_yuv
done
for i in {1..6}; do
  enc $SRC/spa/items/p_0$i.png $DST/spa/items/p_0$i.webp 48 640 800 -sharp_yuv
  enc $SRC/restaurant/menu/m_0$i.png $DST/restaurant/menu/m_0$i.webp 60 800 600 -sharp_yuv
  enc $SRC/garden/views/p_0$i.png $DST/garden/views/p_0$i.webp 70 640 800 -sharp_yuv
  enc $SRC/heating/cards/c_0$i.png $DST/heating/cards/c_0$i.webp 60 800 600 -sharp_yuv
  enc $SRC/dental/views/p_0$i.png $DST/dental/views/p_0$i.webp 48 640 800 -sharp_yuv
done
for i in {1..40}; do n=$(printf %03d $i); enc $SRC/spa/flip/f_$n.png $DST/spa/flip/f_$n.webp 30 800 800 -alpha_q 90; done
for n in start end; do enc $SRC/spa/flip-$n.png $DST/spa/flip-$n.webp 34 800 800 -alpha_q 90; done
for s in restaurant garden heating; do
  for n in before after; do
    enc $SRC/$s/reveal-$n.png $DST/$s/reveal/$n.webp 190 1600 1200 -sharp_yuv
    enc $SRC/$s/reveal-$n.png $DST/$s/reveal/$n-s.webp 60 800 600 -sharp_yuv
  done
done
for i in {1..48}; do
  n=$(printf %03d $i)
  enc $SRC/garden/seq/d_$n.png $DST/garden/seq/d_$n.webp 62 1120 630 -sharp_yuv -af
  enc $SRC/garden/seq/m_$n.png $DST/garden/seq/m_$n.webp 50 576 1024 -sharp_yuv -af
done
enc $SRC/garden/seq/d_048.png $DST/garden/card-s.webp 52 800 500 -sharp_yuv
echo done
