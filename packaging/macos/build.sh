#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
assets="$PWD/examples/design"
args=(--add-data "$PWD/LICENSE:licenses/OpenRod")
prefix="${HOMEBREW_PREFIX:-/opt/homebrew}/opt"
for notice in python@3.15/LICENSE openssl@4/LICENSE.txt mpdecimal/COPYRIGHT.txt zstd/LICENSE xz/COPYING xz/COPYING.0BSD; do
    args+=(--add-data "$prefix/$notice:licenses/${notice%/*}")
done
for file in workbench.js workbench.css workbench.html lure.json fixed.json; do
    args+=(--add-data "$assets/$file:.")
done
mkdir -p build/mac
python -m PyInstaller --windowed --onedir --name OpenRod --paths src --paths "$assets" \
    --specpath build/mac --workpath build/mac --distpath dist/release \
    --osx-bundle-identifier org.openrod.workbench "${args[@]}" packaging/macos/launch.py
codesign --verify --deep --strict dist/release/OpenRod.app
ditto -c -k --sequesterRsrc --keepParent dist/release/OpenRod.app dist/release/OpenRod-mac-arm64.zip
