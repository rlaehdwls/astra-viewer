#!/bin/zsh
# Double-click to open the basic OpenNI2 viewer (no build needed).
cd "$(dirname "$0")"
xattr -dr com.apple.quarantine tools app/runtime 2>/dev/null  # files from a GitHub zip download are quarantined
exec tools/NiViewer "$@"
