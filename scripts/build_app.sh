#!/bin/sh
# Build ChoirPractice.app and a drag-to-Applications .dmg (Apple silicon only).
#   ./scripts/build_app.sh            build, keep dist/, delete build scratch
#   KEEP_SCRATCH=1 ./scripts/build_app.sh   keep build/ (venv, PyInstaller work files)
# Needs: macOS on Apple silicon, Python 3.13 (Homebrew), Xcode command line tools (swiftc),
# the HTDemucs weights already in the HuggingFace cache (~/.cache/huggingface/hub), and 25 GB free.
# Nothing is downloaded except the Python packages in requirements-build.txt.
set -eu
cd "$(dirname "$0")/.."
ROOT=$(pwd)
VERSION=${VERSION:-0.1.0}
PY=${PY:-/opt/homebrew/bin/python3.13}
APPNAME=ChoirPractice
DIST="$ROOT/dist"
B="$ROOT/build"
APP="$B/stage/$APPNAME.app"
DMG="$DIST/$APPNAME-$VERSION-arm64.dmg"
HF=${HF_HUB_CACHE:-$HOME/.cache/huggingface/hub}
MODEL="$HF/models--adefossez--HTDemucs"

[ "$(uname -m)" = arm64 ] || { echo "This build needs an Apple silicon Mac."; exit 1; }
FREE_KB=$(df -k /System/Volumes/Data | awk 'NR==2{print $4}')
[ "$FREE_KB" -ge 26214400 ] || { echo "Need 25 GB free on /System/Volumes/Data, have $((FREE_KB/1048576)) GB."; exit 1; }
[ -d "$MODEL/snapshots" ] || { echo "HTDemucs weights not found at $MODEL"; exit 1; }
START=$(date +%s)

echo "1/7 build environment"
rm -rf "$B/pyi" "$B/stage" "$B/dmg"
if [ -z "${REUSE_VENV:-}" ] || [ ! -x "$B/venv/bin/pyinstaller" ]; then
  rm -rf "$B/venv"
  "$PY" -m venv "$B/venv"
  "$B/venv/bin/pip" install --no-cache-dir -q -r requirements-build.txt
fi

echo "2/7 engine (PyInstaller)"
"$B/venv/bin/pyinstaller" --noconfirm --clean --onedir --name choir-engine --paths "$ROOT" \
  --add-data "$ROOT/choir_practice/static:choir_practice/static" --collect-submodules demucs --collect-data demucs --collect-submodules numpy.core \
  --exclude-module tkinter --exclude-module matplotlib --exclude-module IPython --exclude-module pytest \
  --exclude-module torchvision --exclude-module torchaudio \
  --distpath "$B/pyi/dist" --workpath "$B/pyi/work" --specpath "$B/pyi" packaging/engine_main.py > "$B/pyi.log" 2>&1

echo "3/7 window (Swift)"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O -swift-version 5 packaging/ChoirPractice.swift -o "$APP/Contents/MacOS/$APPNAME" -framework Cocoa -framework WebKit

echo "4/7 assemble"
cp -R "$B/pyi/dist/choir-engine" "$APP/Contents/Resources/engine"
# weights: copy the real files (the cache stores symlinks into blobs/)
SNAP=$(ls "$MODEL/snapshots" | head -1)
mkdir -p "$APP/Contents/Resources/models/models--adefossez--HTDemucs/snapshots/$SNAP"
cp -L "$MODEL/snapshots/$SNAP/"* "$APP/Contents/Resources/models/models--adefossez--HTDemucs/snapshots/$SNAP/"
# offline lookup needs refs/main to find the snapshot
mkdir -p "$APP/Contents/Resources/models/models--adefossez--HTDemucs/refs"
cp "$MODEL/refs/main" "$APP/Contents/Resources/models/models--adefossez--HTDemucs/refs/main"
# strip what the app never uses (tests, headers, docs, caches)
find "$APP/Contents/Resources/engine" \( -name "__pycache__" -o -name "tests" -o -name "test" \) -type d -prune -exec rm -rf {} + 2>/dev/null || true
rm -rf "$APP/Contents/Resources/engine/_internal/torch/include" 2>/dev/null || true
# the app needs at least the macOS version Homebrew's Python was built for (26.0 when built on macOS 26)
MINOS=$(vtool -show-build "$APP/Contents/Resources/engine/_internal/Python.framework/Versions/3.13/Python" 2>/dev/null | awk '/minos/{print $2; exit}')
MINOS=${MINOS:-26.0}
sed -e "s/__VERSION__/$VERSION/g" -e "s/__MINOS__/$MINOS/g" packaging/Info.plist > "$APP/Contents/Info.plist"
"$B/venv/bin/python" packaging/make_icon.py "$B/icon.png"
mkdir -p "$B/AppIcon.iconset"
for s in 16 32 128 256 512; do
  sips -z $s $s "$B/icon.png" --out "$B/AppIcon.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$B/icon.png" --out "$B/AppIcon.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$B/AppIcon.iconset" -o "$APP/Contents/Resources/AppIcon.icns"
cp THIRD_PARTY_NOTICES.md "$APP/Contents/Resources/"
# licence texts each package ships (dist-info/licenses or a LICENSE file)
mkdir -p "$APP/Contents/Resources/licenses"
for d in "$B"/venv/lib/python3.13/site-packages/*.dist-info; do
  n=$(basename "$d" .dist-info)
  if [ -d "$d/licenses" ]; then cp -R "$d/licenses" "$APP/Contents/Resources/licenses/$n"
  else for f in "$d"/LICENSE* "$d"/COPYING*; do [ -f "$f" ] && { mkdir -p "$APP/Contents/Resources/licenses/$n"; cp "$f" "$APP/Contents/Resources/licenses/$n/"; }; done; fi
done

echo "5/7 ad-hoc sign (no Apple Developer account; see docs/INSTALL_ON_MAC.html)"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

echo "6/7 dmg"
mkdir -p "$DIST" "$B/dmg"
rm -f "$DMG"
cp -R "$APP" "$B/dmg/"
ln -s /Applications "$B/dmg/Applications"
cp docs/INSTALL_ON_MAC.html "$B/dmg/Install on your Mac mini - read me first.html"
hdiutil create -quiet -volname "Choir Practice" -srcfolder "$B/dmg" -ov -format UDZO -imagekey zlib-level=9 "$DMG"

echo "7/7 checksum"
( cd "$DIST" && shasum -a 256 "$(basename "$DMG")" > SHA256SUMS.txt )
cp THIRD_PARTY_NOTICES.md "$DIST/"
cp docs/INSTALL_ON_MAC.html "$DIST/Install on your Mac mini.html"
du -sh "$APP" "$DMG"
echo "build time: $(( $(date +%s) - START )) s"
if [ -z "${KEEP_SCRATCH:-}" ]; then rm -rf "$B/venv" "$B/pyi" "$B/stage" "$B/dmg" "$B/AppIcon.iconset" "$B/icon.png"; fi
echo "done: $DMG"
