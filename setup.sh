#!/bin/zsh
# Creates ./venv with everything needed to run or build Astra Viewer.
# Needs the python.org Python 3.11 installer (its framework runs on macOS 11+;
# Homebrew's Python only runs on the macOS it was built for).
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11}
[ -x "$PY" ] || { echo "python.org Python 3.11 not found: https://www.python.org/downloads/macos/"; exit 1; }
rm -rf venv
"$PY" -m venv venv
SITE=$(venv/bin/python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
# numpy: force the macOS 11 wheel (pip would pick the macOS 14 one on newer systems)
venv/bin/pip install -q --only-binary=:all: --platform macosx_11_0_arm64 \
    --python-version 3.11 --implementation cp --target "$SITE" numpy==1.26.4
venv/bin/pip install -q -r requirements.txt
echo "ready: venv/bin/python app/astra_viewer.py   or   ./app/build.sh"
