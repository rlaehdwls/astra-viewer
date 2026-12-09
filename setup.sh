#!/bin/zsh
# Creates ./venv with everything needed to run or build Astra Viewer.
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3.14}
$PY -m venv venv
venv/bin/pip install -q -r requirements.txt
# openni 2.3.0 breaks on Python 3.14 (ctypes metaclass change) -> patch it
SITE=$(venv/bin/python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
patch -N -p1 -d "$SITE" < openni-py314.patch || true
echo "ready: venv/bin/python app/astra_viewer.py   or   ./app/build.sh"
