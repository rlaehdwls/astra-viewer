#!/bin/zsh
# Builds "Astra Viewer.app" into ./dist and installs it to ~/Applications.
# Needs: ~/astra/venv (python + openni + opencv-python + numpy + pyinstaller)
#        ./runtime     (libOpenNI2 + PS1080 driver + bundled libusb)
set -e
cd "$(dirname "$0")"
PY=~/astra/venv/bin/python

$PY make_icon.py
$PY -m PyInstaller --noconfirm --clean --windowed \
    --name "Astra Viewer" \
    --icon AstraViewer.icns \
    --osx-bundle-identifier local.astra.viewer \
    --add-data "runtime:runtime" \
    --distpath dist --workpath build \
    astra_viewer.py

APP="dist/Astra Viewer.app"
codesign --force --deep -s - "$APP"
rm -rf ~/Applications/"Astra Viewer.app"
cp -R "$APP" ~/Applications/
echo "installed: ~/Applications/Astra Viewer.app"
