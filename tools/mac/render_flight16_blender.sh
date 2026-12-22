#!/bin/zsh
# Render the Flight 16 film in Blender on the Mac mini's GPU (Metal), with Blender's own denoiser, then cut it with
# the webcast-style overlay:
#   zsh tools/mac/render_flight16_blender.sh             # 4K: 3840x2160, 128 samples a frame (slow: many hours)
#   zsh tools/mac/render_flight16_blender.sh 1440        # 2560x1440, 96 samples
#   zsh tools/mac/render_flight16_blender.sh 1080        # 1920x1080, 64 samples (a good first run)
#   zsh tools/mac/render_flight16_blender.sh 4k deluge,catch    # only some shots
# Needs: Blender 4.x (blender.org; /Applications/Blender.app), ffmpeg (brew install ffmpeg), and python3 with
# opencv-python and pillow (pip3 install opencv-python pillow). Stopped renders resume: finished frames are kept.
# Frames go to $RENDER_OUT/flight16_<preset>/, the film to $RENDER_OUT/flight16_<preset>.mp4.
set -eu
PRESET=${1:-4k}
ONLY=${2:-all}
HERE=${0:A:h}
REPO=${HERE:h:h}
export RENDER_OUT=${RENDER_OUT:-/Volumes/backuphome/starship/refs/video/renders}
BLENDER=${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}
[[ -x $BLENDER ]] || { echo "Blender not found at $BLENDER (install from blender.org or set BLENDER)"; exit 1; }
command -v ${FFMPEG:-ffmpeg} >/dev/null || { echo "ffmpeg not found: brew install ffmpeg"; exit 1; }
case $PRESET in
  4k)   RES=3840x2160; SAMPLES=128 ;;
  1440) RES=2560x1440; SAMPLES=96 ;;
  1080) RES=1920x1080; SAMPLES=64 ;;
  *)    echo "preset: 4k, 1440 or 1080"; exit 1 ;;
esac
OUT=$RENDER_OUT/flight16_$PRESET
mkdir -p "$OUT"
cd "$REPO"
"$BLENDER" -b -P tools/blender/flight16_film.py -- --out "$OUT" --res $RES --samples $SAMPLES --shots "$ONLY" --gpu --oidn
python3 tools/blender/flight16_finish.py "$OUT" "$OUT.mp4" --no-denoise
echo "Done: $OUT.mp4"
