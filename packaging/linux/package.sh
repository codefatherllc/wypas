#!/usr/bin/env bash
set -euo pipefail

tag=${1:?Usage: package.sh TAG [BUNDLE_DIRECTORY] [OUTPUT_DIRECTORY]}
source_dir=${2:-.}
output_dir=${3:-output}
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/wypas-appimage.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT

python3 "$script_dir/../bundle.py" unpack linux "$tag" "$source_dir" "$work/unpacked"
bundle="wypas-client-$tag-linux-x86_64"
appdir="$work/Wypas.AppDir"
mv "$work/unpacked/$bundle" "$appdir"
test -x "$appdir/bin/wypas-client"
test -x "$appdir/launch"
test -d "$appdir/runtime"
install -m 755 "$script_dir/AppRun" "$appdir/AppRun"
cp "$script_dir/wypas-client.desktop" "$appdir/"
cp "$script_dir/../icon.png" "$appdir/wypas.png"

# The packaging tool runs on the build machine. The embedded runtime targets x86-64.
case $(uname -m) in
  x86_64) tool_arch=x86_64
    tool_sha=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0 ;;
  aarch64) tool_arch=aarch64
    tool_sha=f0837e7448a0c1e4e650a93bb3e85802546e60654ef287576f46c71c126a9158 ;;
  *) echo 'Packaging requires x86-64 or arm64 Linux' >&2; exit 1 ;;
esac
appimagetool="$work/appimagetool.AppImage"
runtime="$work/runtime-x86_64"
curl --fail --silent --show-error --location --retry 2 -o "$appimagetool" \
  "https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-$tool_arch.AppImage"
curl --fail --silent --show-error --location --retry 2 -o "$runtime" \
  https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64
sha256sum --check <<EOF
$tool_sha  $appimagetool
2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d  $runtime
EOF
chmod +x "$appimagetool"

ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$appimagetool" --runtime-file "$runtime" \
  --no-appstream "$appdir" "$work/wypas.AppImage"
mkdir -p "$output_dir"
install -m 755 "$work/wypas.AppImage" "$output_dir/wypas.AppImage"
cp "$source_dir/$bundle.tar.gz" "$output_dir/wypas-client-linux-x86_64.tar.gz"
