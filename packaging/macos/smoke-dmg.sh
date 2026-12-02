#!/usr/bin/env bash
set -euo pipefail

image=${1:?Usage: smoke-dmg.sh IMAGE SCRATCH_DIRECTORY}
scratch=${2:?Usage: smoke-dmg.sh IMAGE SCRATCH_DIRECTORY}
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$scratch"
mount="$scratch/mount"
hdiutil attach -quiet -readonly -nobrowse -mountpoint "$mount" "$image"
trap 'hdiutil detach -quiet "$mount"' EXIT

app="$mount/Wypas Client.app"
test "$(readlink "$mount/Applications")" = /Applications
codesign --verify --deep --strict --verbose=2 "$app"
python3 "$script_dir/../smoke.py" macos "$app" "$scratch/start"
