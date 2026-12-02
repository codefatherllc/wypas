#!/usr/bin/env bash
set -euo pipefail

tag=${1:?Usage: package-dmg.sh TAG [BUNDLE_DIRECTORY] [OUTPUT_DIRECTORY]}
source_dir=${2:-.}
output_dir=${3:-output}
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/wypas-dmg.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT

python3 "$script_dir/../bundle.py" unpack macos "$tag" "$source_dir" "$work/unpacked"
bundle="wypas-client-$tag-macos-arm64"
app='Wypas Client.app'
mkdir -p "$work/image" "$output_dir"
mv "$work/unpacked/$bundle/$app" "$work/image/$app"
codesign --verify --deep --strict --verbose=2 "$work/image/$app"
ln -s /Applications "$work/image/Applications"
hdiutil create -quiet -volname 'Wypas Client' -srcfolder "$work/image" -fs HFS+ -format UDZO \
  "$work/wypas-setup.dmg"
mv "$work/wypas-setup.dmg" "$output_dir/wypas-setup.dmg"
cp "$source_dir/$bundle.zip" "$output_dir/wypas-client-macos-arm64.zip"
