#!/bin/zsh
# Render the common Starship scenarios (unreal/StarshipLanding/Content/Data/RenderScenarios.json) on the Mac mini.
#   zsh tools/mac/render_scenarios.sh                      # preview preset (1280x720), every scenario
#   zsh tools/mac/render_scenarios.sh final                # 1920x1080, H.264 + ProRes 422 HQ
#   zsh tools/mac/render_scenarios.sh film louisiana_row_liftoff   # photoreal look: 64 renders a frame (slow)
#   zsh tools/mac/render_scenarios.sh preview booster_catch_starbase_pad_b,moon_crew_landing
# Needs: the editor built (tools/mac/build_mac.sh) and ffmpeg (brew install ffmpeg).
# Films go to $RENDER_OUT/<preset>/ (default /Volumes/backuphome/starship/refs/video/renders).
set -eu
PRESET=${1:-preview}
ONLY=${2:-}
HERE=${0:A:h}
REPO=${HERE:h:h}
export UE_ROOT=${UE_ROOT:-/Volumes/backuphome/EpicGames/UE_5.9}
export RENDER_OUT=${RENDER_OUT:-/Volumes/backuphome/starship/refs/video/renders}
[[ -d $UE_ROOT/Engine ]] || { echo "UE not found at $UE_ROOT (set UE_ROOT)"; exit 1; }
command -v ${FFMPEG:-ffmpeg} >/dev/null || { echo "ffmpeg not found: brew install ffmpeg (or set FFMPEG)"; exit 1; }
cd "$REPO"
# CC0 surface textures for the photoreal look (Poly Haven, about 60 MB, once; git-ignored). Skips if already there.
[[ -f unreal/ExternalMedia/textures/look/fetched.json ]] || python3 tools/media/fetch_look_textures.py || \
  echo "Textures not fetched; the look's materials build untextured."
ARGS=(--preset "$PRESET")
[[ -n $ONLY ]] && ARGS+=(--only "$ONLY")
python3 tools/unreal/render_scenarios.py plan "${ARGS[@]}"
python3 tools/unreal/render_scenarios.py all "${ARGS[@]}" --skip-existing
echo "Done: $RENDER_OUT/$PRESET"
