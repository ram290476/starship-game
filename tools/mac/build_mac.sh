#!/bin/zsh
# Generate the Xcode workspace and build the editor target, once Xcode and UE 5.9 are installed.
#   UE_ROOT=/Volumes/backuphome/EpicGames/UE_5.9 zsh tools/mac/build_mac.sh
set -eu
UE_ROOT=${UE_ROOT:-/Volumes/backuphome/EpicGames/UE_5.9}
HERE=${0:A:h}
PROJECT=${HERE:h:h}/unreal/StarshipLanding/StarshipLanding.uproject
[[ -d $UE_ROOT/Engine ]] || { echo "UE not found at $UE_ROOT (set UE_ROOT)"; exit 1; }
xcode-select -p | grep -q "Xcode.app" || { echo "xcode-select points at $(xcode-select -p); run: sudo xcode-select -s /Volumes/backuphome/Applications/Xcode.app/Contents/Developer"; exit 1; }
echo "Xcode: $(xcodebuild -version | head -1)"
"$UE_ROOT/Engine/Build/BatchFiles/Mac/GenerateProjectFiles.sh" -project="$PROJECT" -game
"$UE_ROOT/Engine/Build/BatchFiles/Mac/Build.sh" StarshipLandingEditor Mac Development -project="$PROJECT" -waitmutex
echo "Built. Open with: open \"$UE_ROOT/Engine/Binaries/Mac/UnrealEditor.app\" --args \"$PROJECT\""
