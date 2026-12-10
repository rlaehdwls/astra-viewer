# Astra Viewer — Orbbec Astra Mini on Apple Silicon

Driver build and viewer app for using the Orbbec Astra Mini (USB `2bc5:0404`, OpenNI protocol) on **every Apple Silicon Mac (M1 and later, macOS 11 Big Sur or newer)**.
Orbbec SDK v2 does not support this model, so the open-source OpenNI2 PS1080 driver is patched for arm64 and the Orbbec USB IDs.

## Quick start (no build): NiViewer
The repo includes a prebuilt copy of NiViewer, the basic viewer that ships with OpenNI2. It runs on every Apple Silicon Mac (macOS 11+) without any setup:

1. Plug in the Astra Mini
2. Double-click `NiViewer.command` (or run `./NiViewer.command` in Terminal)

It opens depth and color side by side. Its keys are shown with `?`; `1`–`0` switch view presets and `Esc` quits.
If macOS blocks it on first launch, right-click `NiViewer.command` → Open.

## App (Astra Viewer)
Dark Qt (PySide6) UI. The camera runs on its own thread, so the window never freezes.

- Views: `Depth + Color` (640×480 @30fps) · `Depth + IR` (640×480 @30fps) · `HD Color` (1280×960 @~6.5fps, no depth)
- Hover over the depth image to see the distance at that point; color legend (near–far) at the bottom
- Laser on/off, pause (reduces heat), snapshots

| Key | Action |
|---|---|
| TAB | Color ↔ IR |
| H | HD color on/off |
| L | Laser on/off (depth stops while off) |
| P | Pause / resume (all streams off) |
| SPACE | Snapshot → `~/Pictures/Astra Viewer/` (`*_depth_mm.png` = 16-bit, value = mm) |
| Q / ESC / Cmd+Q | Quit |

Keys also work while a non-Latin input source (e.g. Korean) is active.

## Install / build
Requires: an Apple Silicon Mac and the [Python 3.11 installer from python.org](https://www.python.org/downloads/macos/)
(Homebrew Python only runs on the macOS version it was built for, so it is not used for the distributed app)

```sh
./setup.sh                          # create venv + install packages
venv/bin/python app/astra_viewer.py # run directly
./app/build.sh                      # or build the .app → ~/Applications/Astra Viewer.app
```

`app/runtime/` already contains the built drivers (arm64, macOS 11+), so you don't need to build OpenNI2 yourself.

### Version choices for macOS 11 support
Every binary bundled in the app has a minimum macOS of 11.0.
- Python 3.11 (python.org) · PySide6 6.5 (last Qt that supports macOS 11) · numpy 1.26 (`macosx_11_0_arm64` wheel forced)
- No OpenCV (color conversion, colormap and PNG saving use numpy + Qt)
- OpenNI2 / libusb built with `-mmacosx-version-min=11.0`

If another Mac shows an "unidentified developer" warning on first launch, right-click the app → Open.

### Building the driver yourself
Requires: Xcode Command Line Tools, Homebrew `libusb` (for headers)
```sh
git clone https://github.com/structureio/OpenNI2.git
cd OpenNI2 && git checkout 3b787cc8b06e4129d1c5d7daf99e04413ac42266
git apply ../astra-arm64.patch
make -C ThirdParty/PSCommon/XnLib/Source PLATFORM=Arm64 CFG=Release
make -C Source/Core PLATFORM=Arm64 CFG=Release
make -C Source/Drivers/PS1080 PLATFORM=Arm64 CFG=Release
make -C Source/Tools/NiViewer PLATFORM=Arm64 CFG=Release   # optional: basic viewer
# output: Bin/Arm64-Release/{libOpenNI2.dylib, OpenNI2/Drivers/libPS1080.dylib, NiViewer}
# copy into app/runtime, then point libPS1080's libusb path at @loader_path:
#   install_name_tool -change /opt/homebrew/opt/libusb/lib/libusb-1.0.0.dylib @loader_path/libusb-1.0.0.dylib libPS1080.dylib
#   codesign --force -s - libPS1080.dylib
# NiViewer goes in tools/ and loads libOpenNI2 from app/runtime:
#   install_name_tool -change libOpenNI2.dylib @executable_path/../app/runtime/libOpenNI2.dylib NiViewer
#   codesign --force -s - NiViewer
```

libusb (1.0.30) is also built from source for macOS 11:
```sh
CFLAGS="-arch arm64 -mmacosx-version-min=11.0 -O2" LDFLAGS="-arch arm64 -mmacosx-version-min=11.0" \
  ./configure --disable-static && make
install_name_tool -id @loader_path/libusb-1.0.0.dylib libusb/.libs/libusb-1.0.0.dylib
```

## What the patch changes (`astra-arm64.patch`)
- Build system: treats `arm64` as a 64-bit `Arm64` platform (minimum macOS 11.0), Homebrew path `/opt/homebrew`
- PS1080 driver: adds Orbbec USB IDs `2bc5:0401–0404, 0407`
- USB: ports that enumerate as bus number 0 on macOS can now be opened (stock code rejected bus 0 as an invalid path)
- OpenNI Core: fixes a crash on a NULL device when retrying after a failed device open
- NiViewer: the bundled `glh` header's `equivalent` macro broke newer libc++; standard headers are now loaded first

## Layout
- `NiViewer.command`, `tools/NiViewer` — prebuilt basic viewer, runs without building
- `app/astra_viewer.py` — app source
- `app/runtime/` — drivers bundled into the app (libOpenNI2, libPS1080, libusb)
- `app/build.sh`, `app/make_icon.py` — .app build + icon generation
- `setup.sh`, `requirements.txt` — development environment (venv)
- `test/` — low-level test code (depth_test, usbdesc)

## Hardware limits found on this device
- IR and color share one USB endpoint → can't run at the same time
- depth + IR only works when both are 640x480 (different resolutions give depth = 0)
- Color input format must be set to uncompressed YUYV (7) (the default compressed YUV is dropped as corrupt); `PS1080.ini` sets this as the default
- 1280x960 color only outputs RGB888/YUV422 and can't run with depth / 1280x720 gives a broken image
- The depth gain property has no effect; the laser property (0x1080E007) is write-only and is re-enabled whenever a stream starts

## Licenses
- OpenNI2 (`app/runtime/libOpenNI2.dylib`, `libPS1080.dylib`, `tools/NiViewer`, `astra-arm64.patch`): Apache License 2.0
- libusb (`app/runtime/OpenNI2/Drivers/libusb-1.0.0.dylib`, built from 1.0.30 source): LGPL-2.1
- Turbo colormap data: Google, Apache License 2.0
- NiViewer uses Apple's OpenGL/GLUT frameworks (deprecated by Apple but still included in macOS)
