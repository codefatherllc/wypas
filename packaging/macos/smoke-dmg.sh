#!/usr/bin/env bash
set -euo pipefail

image=${1:?Usage: smoke-dmg.sh IMAGE SCRATCH_DIRECTORY}
scratch=${2:?Usage: smoke-dmg.sh IMAGE SCRATCH_DIRECTORY [--software-opengl]}
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$scratch"
scratch=$(cd -- "$scratch" && pwd)
if [[ ${3:-} == --software-opengl ]]; then
  export WYPAS_SMOKE_OPENGL="$scratch/software-opengl.dylib"
  export WYPAS_SMOKE_BASH_ENV="$scratch/renderer-env.sh"
  xcrun clang -dynamiclib -Wall -Wextra -Werror -DGL_SILENCE_DEPRECATION -framework AppKit \
    "$script_dir/software-opengl.m" -o "$WYPAS_SMOKE_OPENGL"
  # The launcher uses system arm64e tools before it execs the arm64 game.
  cat > "$WYPAS_SMOKE_BASH_ENV" <<'SH'
exec() {
  if [[ ${1##*/} == wypas-client ]]; then
    unset BASH_ENV
    DYLD_INSERT_LIBRARIES="$WYPAS_SMOKE_OPENGL" builtin exec "$@"
  fi
  builtin exec "$@"
}
SH
fi
mount="$scratch/mount"
hdiutil attach -quiet -readonly -nobrowse -mountpoint "$mount" "$image"
trap 'hdiutil detach -quiet "$mount"' EXIT

app="$mount/Wypas Client.app"
test "$(readlink "$mount/Applications")" = /Applications
codesign --verify --deep --strict --verbose=2 "$app"
python3 "$script_dir/../smoke.py" macos "$app" "$scratch/start"
if [[ ${3:-} == --software-opengl ]]; then
  grep '^GPU Apple Software Renderer' "$scratch/start/client.log"
fi
