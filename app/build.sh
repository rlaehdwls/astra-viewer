#!/bin/zsh
# Builds "Astra Viewer.app" into ./dist and installs it to ~/Applications.
# Needs: ../venv from ../setup.sh (python.org 3.11 + openni + numpy + PySide6 6.5 + pyinstaller)
#        ./runtime     (libOpenNI2 + PS1080 driver + bundled libusb)
set -e
cd "$(dirname "$0")"
PY=../venv/bin/python

$PY make_icon.py
$PY -m PyInstaller --noconfirm --clean --windowed \
    --name "Astra Viewer" \
    --icon AstraViewer.icns \
    --osx-bundle-identifier local.astra.viewer \
    --add-data "runtime:runtime" \
    --distpath dist --workpath build \
    astra_viewer.py

APP="dist/Astra Viewer.app"
# every bundled binary targets macOS 11 -> runs on all Apple Silicon Macs
plutil -replace LSMinimumSystemVersion -string 11.0 "$APP/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string 1.0.0 "$APP/Contents/Info.plist"
codesign --force --deep -s - "$APP"
rm -rf ~/Applications/"Astra Viewer.app"
cp -R "$APP" ~/Applications/
echo "installed: ~/Applications/Astra Viewer.app"
