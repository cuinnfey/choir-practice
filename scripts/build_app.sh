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
# Python: the standalone build from python-build-standalone (via uv, 23 MB download, every file built for
# macOS 11). Homebrew's Python is built for the macOS it was made on (26), which would set the app's minimum.
MIN_MACOS=${MIN_MACOS:-13.0}          # the version the app is BUILT FOR (see docs/results/min_macos_report.md)
export MACOSX_DEPLOYMENT_TARGET=$MIN_MACOS
UV=${UV:-$(command -v uv || true)}
PYROOT="$ROOT/build/python"
APPNAME=ChoirPractice                  # the program file inside the app
BUNDLE="Choir Practice"               # the name she sees: Applications, the Dock, the menu bar
DIST="$ROOT/dist"
B="$ROOT/build"
APP="$B/stage/$BUNDLE.app"
DMG="$DIST/$APPNAME-$VERSION-arm64.dmg"
HF=${HF_HUB_CACHE:-$HOME/.cache/huggingface/hub}
MODEL="$HF/models--adefossez--HTDemucs"

[ "$(uname -m)" = arm64 ] || { echo "This build needs an Apple silicon Mac."; exit 1; }
FREE_KB=$(df -k /System/Volumes/Data | awk 'NR==2{print $4}')
[ "$FREE_KB" -ge 26214400 ] || { echo "Need 25 GB free on /System/Volumes/Data, have $((FREE_KB/1048576)) GB."; exit 1; }
[ -d "$MODEL/snapshots" ] || { echo "HTDemucs weights not found at $MODEL"; exit 1; }
START=$(date +%s)
COMMIT=$(git rev-parse --short HEAD)$(git diff --quiet HEAD -- . 2>/dev/null || echo "+uncommitted changes")
echo "building from commit $COMMIT"

echo "1/7 build environment"
if [ -z "${PY:-}" ]; then
  PY=$(ls -d "$PYROOT"/cpython-3.13*/bin/python3.13 2>/dev/null | head -1 || true)
  if [ -z "$PY" ]; then
    [ -n "$UV" ] || { echo "Need 'uv' (https://docs.astral.sh/uv/) to fetch the standalone Python, or set PY=/path/to/python3.13"; exit 1; }
    UV_PYTHON_INSTALL_DIR="$PYROOT" "$UV" python install 3.13
    PY=$(ls -d "$PYROOT"/cpython-3.13*/bin/python3.13 | head -1)
  fi
fi
rm -rf "$B/pyi" "$B/stage" "$B/dmg"
if [ -z "${REUSE_VENV:-}" ] || [ ! -x "$B/venv/bin/pyinstaller" ]; then
  rm -rf "$B/venv"
  "$PY" -m venv "$B/venv"
  # pip prefers the macosx_14_0 numpy wheel; ask for the macosx_11_0 one so the app's floor stays low
  "$B/venv/bin/pip" download --no-cache-dir -q numpy==2.5.5 --only-binary=:all: --no-deps --platform macosx_11_0_arm64 \
    --python-version 3.13 --implementation cp --abi cp313 -d "$B/wheels"
  "$B/venv/bin/pip" install --no-cache-dir -q "$B"/wheels/numpy-*.whl
  "$B/venv/bin/pip" install --no-cache-dir -q -r requirements-build.txt
fi

echo "2/7 engine (PyInstaller)"
"$B/venv/bin/pyinstaller" --noconfirm --clean --onedir --name choir-engine --paths "$ROOT" \
  --add-data "$ROOT/choir_practice/static:choir_practice/static" --collect-submodules demucs --collect-data demucs --collect-submodules numpy.core \
  --exclude-module tkinter --exclude-module matplotlib --exclude-module IPython --exclude-module pytest \
  --exclude-module torchvision --exclude-module torchaudio --exclude-module lameenc \
  --distpath "$B/pyi/dist" --workpath "$B/pyi/work" --specpath "$B/pyi" packaging/engine_main.py > "$B/pyi.log" 2>&1

echo "3/7 window (Swift)"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O -swift-version 5 -target arm64-apple-macos$MIN_MACOS packaging/ChoirPractice.swift -o "$APP/Contents/MacOS/$APPNAME" -framework Cocoa -framework WebKit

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
# the build machine's own paths (numpy was installed from a local wheel) must not ship
find "$APP/Contents/Resources/engine/_internal" -name direct_url.json -delete
rm -f "$APP/Contents/Resources/engine/_internal"/lameenc*.so
find "$APP/Contents/Resources/engine" \( -name "__pycache__" -o -name "tests" -o -name "test" \) -type d -prune -exec rm -rf {} + 2>/dev/null || true
rm -rf "$APP/Contents/Resources/engine/_internal/torch/include" 2>/dev/null || true
# Info.plist minimum = MIN_MACOS, but refuse to build if any binary needs more than that
# Exception: torch ships libomp.dylib tagged 14.0 by its builder. It imports only old libSystem C functions
# (pthread, mmap, malloc ...; checked with dyld_info -imports), so it is left as shipped and listed in the report.
HIGHEST=$(find "$APP" -type f ! -name libomp.dylib \( -name "*.dylib" -o -name "*.so" -o -perm +111 \) -exec sh -c 'vtool -show-build "$1" 2>/dev/null | awk "/minos/{print \$2; exit}"' _ {} \; | sort -V | tail -1)
echo "highest minos of any binary: $HIGHEST (app is built for $MIN_MACOS)"
[ "$(printf '%s\n%s\n' "$HIGHEST" "$MIN_MACOS" | sort -V | tail -1)" = "$MIN_MACOS" ] || { echo "A binary needs macOS $HIGHEST, more than $MIN_MACOS. Stop."; exit 1; }
MINOS=$MIN_MACOS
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
  case "$n" in lameenc-*) continue;; esac     # not shipped (the app never makes MP3 files)
  if [ -d "$d/licenses" ]; then cp -R "$d/licenses" "$APP/Contents/Resources/licenses/$n"
  else for f in "$d"/LICENSE* "$d"/COPYING*; do [ -f "$f" ] && { mkdir -p "$APP/Contents/Resources/licenses/$n"; cp "$f" "$APP/Contents/Resources/licenses/$n/"; }; done; fi
done
# Python's own licence (the PSF asks for it to be included)
PYPREFIX=$("$PY" -c 'import sys; print(sys.base_prefix)')
PSF=$(ls "$PYPREFIX"/lib/python3.13/LICENSE.txt 2>/dev/null | head -1 || true)
[ -n "$PSF" ] || { echo "Python licence text not found under $PYPREFIX. Stop."; exit 1; }
mkdir -p "$APP/Contents/Resources/licenses/python-3.13"
cp "$PSF" "$APP/Contents/Resources/licenses/python-3.13/LICENSE.txt"
# which commit this app was built from
printf 'Choir Practice %s\ncommit: %s\nbuilt: %s\nbuilt for macOS %s or newer, Apple silicon\n' "$VERSION" "$COMMIT" "$(date -u +%Y-%m-%dT%H:%MZ)" "$MIN_MACOS" > "$APP/Contents/Resources/BUILD_INFO.txt"
echo "BUILD_INFO: commit $COMMIT"
# fail if a text file in the app still holds this Mac's user name or the project path
LEAK=$(grep -rIlE "/Users/$(id -un)|$ROOT" "$APP" 2>/dev/null || true)
[ -z "$LEAK" ] || { echo "Personal paths found in the app:"; echo "$LEAK"; exit 1; }
echo "no personal paths in the app's text files"

echo "5/7 ad-hoc sign (no Apple Developer account; see docs/INSTALL_ON_MAC.html)"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

echo "6/7 dmg"
mkdir -p "$DIST" "$B/dmg"
rm -f "$DMG"
cp -R "$APP" "$B/dmg/"
ln -s /Applications "$B/dmg/Applications"
cp docs/INSTALL_ON_MAC.html "$B/dmg/Install on your Mac mini - read me first.html"
cp docs/teacher_guide.html "$B/dmg/How to use Choir Practice.html"
hdiutil create -quiet -volname "Choir Practice" -srcfolder "$B/dmg" -ov -format UDZO -imagekey zlib-level=9 "$DMG"

echo "7/7 checksum"
( cd "$DIST" && shasum -a 256 "$(basename "$DMG")" > SHA256SUMS.txt )
cp THIRD_PARTY_NOTICES.md "$DIST/"
cp docs/INSTALL_ON_MAC.html "$DIST/Install on your Mac mini.html"
cp docs/teacher_guide.html "$DIST/How to use Choir Practice.html"
du -sh "$APP" "$DMG"
echo "build time: $(( $(date +%s) - START )) s"
if [ -z "${KEEP_SCRATCH:-}" ]; then rm -rf "$B/venv" "$B/pyi" "$B/stage" "$B/dmg" "$B/AppIcon.iconset" "$B/icon.png" "$B/wheels" "$B/python"; fi
echo "done: $DMG"
