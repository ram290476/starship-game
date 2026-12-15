#!/bin/zsh
# Sets up the Starship Unreal project on a Mac with everything big on an external volume.
# Safe to re-run. Touches only $ROOT/starship, $ROOT/EpicGames, $ROOT/Applications and small per-user
# config files (UE cache paths, Xcode DerivedData location). Needs no sign-in.
#
#   zsh tools/mac/setup_backuphome.sh            # ROOT defaults to /Volumes/backuphome
#   ROOT=/Volumes/Other SKIP_TERRAIN=1 zsh tools/mac/setup_backuphome.sh
set -eu
ROOT=${ROOT:-/Volumes/backuphome}
B=$ROOT/starship
C=$B/UE-Cache
[[ -d $ROOT ]] || { echo "missing volume $ROOT"; exit 1; }
mkdir -p $B $C/Zen/Data $C/DDC $C/XcodeDerivedData $ROOT/EpicGames $ROOT/Applications

# 1. Repo
[[ -d $B/starship-game ]] || git clone -q https://github.com/ram290476/starship-game $B/starship-game
cd $B/starship-game && git pull -q --ff-only || true

# 2. Python venv + terrain (about 2 GB of downloads cached in $B/terrain-cache)
[[ -x $B/venv/bin/python ]] || python3 -m venv $B/venv
$B/venv/bin/pip install -q --upgrade pip
$B/venv/bin/pip install -q -r tools/terrain/requirements.txt imagecodecs
if [[ ${SKIP_TERRAIN:-0} != 1 ]]; then
  $B/venv/bin/python -u tools/terrain/build_terrain.py --tiles all --cache $B/terrain-cache --summary $B/terrain-summary
fi

# 3. Keep Unreal and Xcode caches off the internal disk
INI="[Zen.AutoLaunch]
DataPath=$C/Zen/Data
"
UCFG="$HOME/Library/Preferences/Unreal Engine/Engine/Config"
mkdir -p "$UCFG"
print -rn -- "$INI" > "$UCFG/UserEngine.ini"
print -rn -- "$INI" > unreal/StarshipLanding/Config/UserEngine.ini   # git-ignored
launchctl setenv UE-LocalDataCachePath $C/DDC
mkdir -p $HOME/Library/LaunchAgents
cat > $HOME/Library/LaunchAgents/com.ram.ue-cache-env.plist <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.ram.ue-cache-env</string>
<key>ProgramArguments</key><array><string>/bin/launchctl</string><string>setenv</string><string>UE-LocalDataCachePath</string><string>$C/DDC</string></array>
<key>RunAtLoad</key><true/>
</dict></plist>
EOF
defaults write com.apple.dt.Xcode IDECustomDerivedDataLocation $C/XcodeDerivedData

# 4. Physics tests with Apple clang (no cmake needed)
mkdir -p $B/build-flightcore
clang++ -std=c++17 -O2 -Wall -Wextra -Wshadow -Wshorten-64-to-32 -Wimplicit-float-conversion -Werror \
  -I unreal/StarshipLanding/Source/StarshipLanding/Public \
  unreal/tests/flightcore/test_flightcore.cpp unreal/StarshipLanding/Source/StarshipLanding/Private/FlightCore/FlightCore.cpp \
  -o $B/build-flightcore/flightcore_tests
$B/build-flightcore/flightcore_tests | tail -2
echo "done: $B"
