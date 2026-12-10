#!/bin/zsh
# build.sh -- the live product flip ring (assets/fx/ring3d/): the script, the model and the studio light.
#
#   cd scripts/fx/ring3d && npm ci && zsh build.sh
#
# 1. ring3d.js: ring3d.src.js (with metal.js, the gold and its studio, and floor.js, the floor mirror) bundled with three
#    and three-mesh-bvh by esbuild.
# 2. ring.glb and studio.hdr: exported from Blender by export.py (the same antique ring as the rendered frames, stood up
#    and sized the same way; the studio is Poly Haven "Studio Small 08", CC0, at 512 x 256), then the ring is welded,
#    lightly simplified and quantized with gltf-transform (no decoder needed in the browser). Pass "js" to skip step 2.
set -e
HERE=${0:A:h}; OUT=$HERE/../../../assets/fx/ring3d; TMP=$(mktemp -d)
mkdir -p $OUT
cd $HERE
./node_modules/.bin/esbuild ring3d.src.js --bundle --minify --format=iife --target=es2020 --legal-comments=eof --outfile=$OUT/ring3d.js
[[ $1 == js ]] && { echo "script done"; exit 0; }
/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec -P $HERE/export.py -- $TMP > $TMP/blender.log 2>&1 || { tail -5 $TMP/blender.log; exit 1; }
G=./node_modules/.bin/gltf-transform
$G weld $TMP/ring.glb $TMP/w.glb && $G simplify $TMP/w.glb $TMP/s.glb --ratio 0.45 --error 0.0004 && $G quantize $TMP/s.glb $OUT/ring.glb
cp $TMP/studio.hdr $OUT/studio.hdr
rm -rf $TMP
ls -l $OUT
