#!/bin/bash
# Builds a self-contained Download Manager.app and a DMG to share. Results go in dist/.
#
#   ./build.sh             build the app and the DMG
#   ./build.sh --install   build the app, put it in ~/Applications and open it
#
# To avoid the security warning on other people's Macs, join the Apple Developer
# Program and set both of these first:
#   HAUL_SIGN_ID          "Developer ID Application: Your Name (TEAMID)"
#   HAUL_NOTARY_PROFILE   a profile saved with: xcrun notarytool store-credentials
set -euo pipefail
cd "$(dirname "$0")"
# Releases on GitHub set the number. Your own builds use the newest release you have.
HAUL_VERSION="${HAUL_VERSION:-$(git describe --tags --match 'v*' --abbrev=0 2>/dev/null | sed 's/^v//' || true)}"
HAUL_VERSION="${HAUL_VERSION:-1.0}"
export HAUL_VERSION
[ "$(uname)" = Darwin ] || { echo "This has to run on a Mac."; exit 1; }

INSTALL=""
case "${1:-}" in
  "") ;;
  --install) INSTALL=1 ;;
  *) echo "Usage: ./build.sh [--install]"; exit 1 ;;
esac
if [ -n "$INSTALL" ] && lsof -nP -iTCP:47615 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Download Manager is open. Quit it, then run this again."; exit 1
fi

# The python.org build comes first because its apps also run on older macOS versions.
PY=""
for p in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
         python3.13 python3.12 python3.11 python3 python3.10 python3.9 /usr/bin/python3; do
  if command -v "$p" >/dev/null && "$p" -c '
import sys, sysconfig as s
ok = (3, 9) <= sys.version_info < (3, 15)
sys.exit(not (ok and (s.get_config_var("PYTHONFRAMEWORK") or s.get_config_var("Py_ENABLE_SHARED"))))' 2>/dev/null; then
    PY=$(command -v "$p"); break
  fi
done
[ -n "$PY" ] || { echo "No suitable Python found. Install Python from https://www.python.org/downloads/macos/ and run this again."; exit 1; }

HAUL_MIN_MACOS=$("$PY" -c '
import platform, sysconfig
v = str(sysconfig.get_config_var("MACOSX_DEPLOYMENT_TARGET") or platform.mac_ver()[0])
v = v if "." in v else v + ".0"
low = platform.machine() == "arm64" and int(v.split(".")[0]) < 11
print("11.0" if low else v)')
export HAUL_MIN_MACOS
ARCH=$(uname -m)
echo "Building with $("$PY" --version) from $PY"

mkdir -p build
"$PY" -m venv --clear build/venv
build/venv/bin/python -m pip install --quiet --upgrade pip
build/venv/bin/python -m pip install --quiet -r requirements.txt "pyinstaller>=6.10,<7"

ICONS=build/Haul.iconset
rm -rf "$ICONS"; mkdir "$ICONS"
for s in 16 32 128 256 512; do
  sips -z $s $s haul/web/icon.png --out "$ICONS/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) haul/web/icon.png --out "$ICONS/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONS" -o build/Haul.icns
export HAUL_ICON="$PWD/build/Haul.icns"

# What Settings and the extension show. Only GitHub sets HAUL_RELEASED, the release time.
"$PY" -c '
import json, os, time
at = os.environ.get("HAUL_RELEASED")
print(json.dumps({"version": os.environ["HAUL_VERSION"], "time": int(at or time.time()),
                  "released": bool(at)}))' > build/build.json

build/venv/bin/python -m PyInstaller --noconfirm --clean --log-level WARN \
  --distpath dist --workpath build/work packaging/Haul.spec
rm -rf "dist/Download Manager"                      # loose copy that PyInstaller leaves beside the app
codesign --verify --deep --strict "dist/Download Manager.app"

if [ -n "$INSTALL" ]; then
  APP="$HOME/Applications/Download Manager.app"
  mkdir -p "$HOME/Applications"
  rm -rf "$APP"
  ditto "dist/Download Manager.app" "$APP"
  echo "Installed in $APP"
  open "$APP"
  exit 0
fi

DMG="dist/Download-Manager-$HAUL_VERSION-$ARCH.dmg"
rm -rf build/dmg; mkdir build/dmg
ditto "dist/Download Manager.app" "build/dmg/Download Manager.app"
ln -s /Applications build/dmg/Applications
hdiutil create -quiet -volname "Download Manager" -srcfolder build/dmg -fs HFS+ -format UDZO -ov "$DMG"

if [ -n "${HAUL_SIGN_ID:-}" ] && [ -n "${HAUL_NOTARY_PROFILE:-}" ]; then
  codesign --sign "$HAUL_SIGN_ID" --timestamp "$DMG"
  xcrun notarytool submit "$DMG" --keychain-profile "$HAUL_NOTARY_PROFILE" --wait
  xcrun stapler staple "$DMG"
  echo "Signed and notarised."
else
  echo "Not notarised, so other Macs will show a security warning. See 'Share it' in README.md."
fi
echo "Built $DMG for $ARCH Macs with macOS $HAUL_MIN_MACOS or later."
