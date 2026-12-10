"""Astra Viewer - Orbbec Astra Mini viewer for Apple Silicon Macs (macOS 11+).

Uses the open-source OpenNI2 PS1080 driver (patched for arm64 + Orbbec USB IDs).
UI is Qt (PySide6); the camera runs in a worker thread so the window never blocks.

Views:
  depth + color   640x480 @ 30fps each
  depth + IR      640x480 @ 30fps each
  HD color        1280x960 @ ~6.5fps, no depth

Keys (work with the Korean input source too):
  TAB color <-> IR   H HD   L laser   P pause   SPACE snapshot   Q / ESC quit
  Hover the depth view to read the distance under the cursor.

Hardware limits of this unit (found by testing):
  - IR and color share one USB endpoint, so they never run together.
  - Depth + IR only works when both are 640x480.
  - Color needs the uncompressed YUYV input format; the default compressed
    format is dropped as corrupt by the driver.
  - 1280x960 color only offers RGB888/YUV422 output and refuses to start
    while depth is running.
"""
import ctypes
import os
import queue
import sys
import time

import numpy as np
from openni import openni2
from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

# --- paths -----------------------------------------------------------------
if getattr(sys, "frozen", False):          # running inside the .app
    BASE = sys._MEIPASS
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.path.join(BASE, "runtime")    # libOpenNI2 + OpenNI2/Drivers
SNAP_DIR = os.path.expanduser("~/Pictures/Astra Viewer")

# --- PS1080 driver properties ----------------------------------------------
INPUT_FORMAT = 0x10800001    # image stream input format
UNCOMPRESSED_YUYV = 7
EMITTER_STATE = 0x1080E007   # laser projector on/off (set only)

W, H = 640, 480


# =============================================================================
# camera
# =============================================================================
def video_mode(fmt, w=W, h=H):
    return openni2.VideoMode(pixelFormat=fmt, resolutionX=w, resolutionY=h, fps=30)


class Camera:
    """Owns the device and the (at most two) running streams."""

    def __init__(self):
        self.dev = openni2.Device.open_any()
        self.depth = None
        self.side = None        # color or IR stream
        self.kind = None        # "color" | "ir" | "hd" | None (paused)
        self.laser = True

    def _stop(self, stream):
        if stream is not None:
            stream.stop()
            stream.close()

    def stop_all(self):
        self._stop(self.side)
        self._stop(self.depth)
        self.side = self.depth = None
        self.kind = None

    def set_view(self, kind):
        self._stop(self.side)
        self.side = None

        if kind == "hd":
            self._stop(self.depth)
            self.depth = None
        elif self.depth is None:
            self.depth = self.dev.create_depth_stream()
            self.depth.set_video_mode(video_mode(openni2.PIXEL_FORMAT_DEPTH_1_MM))
            self.depth.start()

        if kind == "ir":
            s = self.dev.create_ir_stream()
            s.set_video_mode(video_mode(openni2.PIXEL_FORMAT_GRAY16))
        else:
            s = self.dev.create_color_stream()
            s.set_property(INPUT_FORMAT, ctypes.c_uint64(UNCOMPRESSED_YUYV))
            if kind == "hd":
                s.set_video_mode(video_mode(openni2.PIXEL_FORMAT_RGB888, 1280, 960))
            else:
                s.set_video_mode(video_mode(openni2.PIXEL_FORMAT_YUYV))
        s.start()
        self.side, self.kind = s, kind
        if self.depth is not None:
            self.set_laser(self.laser)  # starting a stream can turn the projector back on

    def set_laser(self, on):
        self.laser = on
        try:
            self.dev.set_property(EMITTER_STATE, ctypes.c_uint64(1 if on else 0))
        except Exception:
            pass

    def close(self):
        self.stop_all()
        self.dev.close()


# --- frame conversion (all outputs are RGB uint8, numpy only) ----------------
# Turbo colormap (Google, Apache-2.0), 256 x RGB; index 0 = dark blue ... 255 = dark red
TURBO_LUT = np.frombuffer(bytes.fromhex(
    "30123b32154333184a341b51351e5836215f37246638276d392a733a2d793b2f803c32863d358b3e38913f3b973f3e9c"
    "4040a24143a74146ac4249b1424bb5434eba4451bf4454c34456c74559cb455ccf455ed34661d64664da4666dd4669e0"
    "466be3476ee64771e94773eb4776ee4778f0477bf2467df44680f64682f84685fa4687fb458afc458cfd448ffe4391fe"
    "4294ff4196ff4099ff3e9bfe3d9efe3ba0fd3aa3fc38a5fb37a8fa35abf833adf731aff52fb2f42eb4f22cb7f02ab9ee"
    "28bceb27bee925c0e723c3e422c5e220c7df1fc9dd1ecbda1ccdd81bd0d51ad2d21ad4d019d5cd18d7ca18d9c818dbc5"
    "18ddc218dec018e0bd19e2bb19e3b91ae4b61ce6b41de7b21fe9af20eaac22ebaa25eca727eea42aefa12cf09e2ff19b"
    "32f29835f39438f4913cf58e3ff68a43f78746f8844af8804ef97d52fa7a55fa7659fb735dfc6f61fc6c65fd6969fd66"
    "6dfe6271fe5f75fe5c79fe597dff5680ff5384ff5188ff4e8bff4b8fff4992ff4796fe4499fe429cfe409ffd3fa1fd3d"
    "a4fc3ca7fc3aa9fb39acfb38affa37b1f936b4f836b7f735b9f635bcf534bef434c1f334c3f134c6f034c8ef34cbed34"
    "cdec34d0ea34d2e935d4e735d7e535d9e436dbe236dde037dfdf37e1dd37e3db38e5d938e7d739e9d539ebd339ecd13a"
    "eecf3aefcd3af1cb3af2c93af4c73af5c53af6c33af7c13af8be39f9bc39faba39fbb838fbb637fcb336fcb136fdae35"
    "fdac34fea933fea732fea431fea130fe9e2ffe9b2dfe992cfe962bfe932afe9029fd8d27fd8a26fc8725fc8423fb8122"
    "fb7e21fa7b1ff9781ef9751df8721cf76f1af66c19f56918f46617f36315f26014f15d13f05b12ef5811ed5510ec530f"
    "eb500eea4e0de84b0ce7490ce5470be4450ae2430ae14109df3f08dd3d08dc3b07da3907d83706d63506d43305d23105"
    "d02f05ce2d04cc2b04ca2a04c82803c52603c32503c12302be2102bc2002b91e02b71d02b41b01b21a01af1801ac1701"
    "a91601a71401a41301a112019e10019b0f01980e01950d01920b018e0a018b09028808028507028106027e05027a0403"
), np.uint8).reshape(256, 3)


def yuyv_to_rgb(yuyv):
    """YUYV 4:2:2 (h, w, 2) -> RGB, BT.601 limited range."""
    y = yuyv[:, :, 0].astype(np.float32) - 16
    u = np.repeat(yuyv[:, 0::2, 1], 2, axis=1).astype(np.float32) - 128
    v = np.repeat(yuyv[:, 1::2, 1], 2, axis=1).astype(np.float32) - 128
    y *= 1.164
    rgb = np.empty(yuyv.shape[:2] + (3,), np.float32)
    rgb[..., 0] = y + 1.596 * v
    rgb[..., 1] = y - 0.392 * u - 0.813 * v
    rgb[..., 2] = y + 2.017 * u
    return np.clip(rgb, 0, 255).astype(np.uint8)


def depth_array(f):
    return np.frombuffer(f.get_buffer_as_uint16(), dtype=np.uint16).reshape(f.height, f.width).copy()


def colorize_depth(a):
    """Auto-ranged turbo colormap, near = red, far = blue, no data = dark."""
    nz = a[a > 0]
    lo, hi = np.percentile(nz, [2, 98]) if nz.size else (0, 4000)
    norm = np.clip((a.astype(np.float32) - lo) / max(hi - lo, 1) * 255, 0, 255).astype(np.uint8)
    rgb = TURBO_LUT[255 - norm]                             # near = red, far = blue
    rgb[a == 0] = (22, 23, 26)
    return rgb, float(lo), float(hi), nz.size / a.size


def convert_side(f, kind):
    if kind == "ir":  # 10-bit IR, stretched for contrast
        a = np.frombuffer(f.get_buffer_as_uint16(), dtype=np.uint16).reshape(f.height, f.width)
        lo, hi = np.percentile(a, [1, 99.5])
        g = np.clip((a.astype(np.float32) - lo) / max(hi - lo, 1) * 255, 0, 255).astype(np.uint8)
        return np.repeat(g[:, :, None], 3, axis=2)
    buf = f.get_buffer_as_uint8()
    if kind == "hd":
        return np.frombuffer(buf, dtype=np.uint8).reshape(f.height, f.width, 3).copy()
    yuyv = np.frombuffer(buf, dtype=np.uint8).reshape(f.height, f.width, 2)
    return yuyv_to_rgb(yuyv)


class CameraWorker(QThread):
    """Runs the device in the background. Commands go in through send()."""
    frames = Signal(object)        # dict with the latest images
    status = Signal(str)           # "searching" | "color" | "ir" | "hd" | "paused"
    message = Signal(str)          # one-off messages for the toast

    def __init__(self):
        super().__init__()
        self.cmds = queue.Queue()
        self.running = True

    def send(self, *cmd):
        self.cmds.put(cmd)

    def run(self):
        openni2.initialize(RUNTIME)
        cam = None
        while self.running and cam is None:
            try:
                cam = Camera()
            except Exception:
                self.status.emit("searching")
                for _ in range(15):
                    if not self.running:
                        return
                    time.sleep(0.1)
        try:
            self.loop(cam)
        finally:
            try:
                cam.close()
                openni2.unload()
            except Exception:
                pass

    def loop(self, cam):
        last = "color"
        cam.set_view(last)
        self.status.emit(last)
        depth = side = None
        fps_t, n, fps = time.time(), 0, 0.0

        while self.running:
            # ---- commands from the UI
            while not self.cmds.empty():
                cmd = self.cmds.get()
                try:
                    if cmd[0] == "view":
                        if cmd[1] != "hd":
                            last = cmd[1]
                        if cmd[1] != cam.kind:
                            depth = side = None
                            cam.set_view(cmd[1])
                    elif cmd[0] == "pause":
                        depth = side = None
                        cam.stop_all()
                    elif cmd[0] == "resume":
                        cam.set_view(last)
                    elif cmd[0] == "laser":
                        cam.set_laser(cmd[1])
                except Exception as e:
                    self.message.emit(f"Camera error: {e}")
                self.status.emit(cam.kind or "paused")

            if cam.kind is None:
                time.sleep(0.05)
                continue

            # ---- frames
            got = False
            try:
                if cam.depth is not None and openni2.wait_for_any_stream([cam.depth], timeout=0.02) is not None:
                    depth = depth_array(cam.depth.read_frame())
                    got = True
                if cam.side is not None and openni2.wait_for_any_stream([cam.side], timeout=0.02) is not None:
                    side = convert_side(cam.side.read_frame(), cam.kind)
                    n += 1
                    got = True
            except Exception as e:
                self.message.emit(f"Camera error: {e}")
                time.sleep(0.2)
            if time.time() - fps_t >= 1:
                fps, fps_t, n = n / (time.time() - fps_t), time.time(), 0
            if not got:
                continue

            out = {"kind": cam.kind, "side": side, "fps": fps, "depth": depth, "laser": cam.laser}
            if depth is not None:
                out["depth_rgb"], out["lo"], out["hi"], out["valid"] = colorize_depth(depth)
            self.frames.emit(out)


# =============================================================================
# UI
# =============================================================================
BG = "#0f1012"
CARD = "#17181b"
LINE = "#26272c"
TEXT = "#ececee"
MUTED = "#8e8f96"
ACCENT = "#0a84ff"

STYLE = f"""
QWidget#root {{ background: {BG}; }}
QLabel {{ color: {TEXT}; }}
QLabel#title {{ font-size: 15px; font-weight: 600; }}
QLabel#status {{ color: {MUTED}; font-size: 12px; }}
QLabel#hint {{ color: #5d5e64; font-size: 11px; }}
QLabel#toast {{ color: {TEXT}; font-size: 12px; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; }}
QLabel#cardTitle {{ color: {MUTED}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel#chip {{ color: #c8c9ce; background: #222327; border-radius: 7px; padding: 3px 9px; font-size: 11px; }}
QFrame#seg {{ background: #1b1c1f; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#seg QPushButton {{ background: transparent; color: #a3a4aa; border: none; border-radius: 7px;
                         padding: 6px 16px; font-size: 12px; font-weight: 500; }}
QFrame#seg QPushButton:hover {{ color: {TEXT}; }}
QFrame#seg QPushButton:checked {{ background: #3a3b41; color: white; }}
QPushButton#tool {{ background: #1b1c1f; border: 1px solid {LINE}; color: #d6d7da; border-radius: 10px;
                   padding: 7px 14px; font-size: 12px; }}
QPushButton#tool:hover {{ background: #232428; }}
QPushButton#tool:checked {{ background: #3a2a10; border-color: #7a5212; color: #ffb547; }}
QPushButton#tool:disabled, QFrame#seg QPushButton:disabled {{ color: #4a4b50; }}
QPushButton#accent {{ background: {ACCENT}; border: none; color: white; border-radius: 10px;
                     padding: 7px 16px; font-size: 12px; font-weight: 600; }}
QPushButton#accent:hover {{ background: #2b95ff; }}
QPushButton#accent:disabled {{ background: #1d3350; color: #6d7f99; }}
"""

# turbo colours for the legend: near (red) on the left -> far (blue) on the right
TURBO = TURBO_LUT[::-1]


def to_qimage(rgb):
    h, w, _ = rgb.shape
    rgb = np.ascontiguousarray(rgb)
    return QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


def save_png(path, arr):
    """RGB uint8 (h, w, 3) or 16-bit grayscale (h, w) -> PNG."""
    arr = np.ascontiguousarray(arr)
    h, w = arr.shape[:2]
    if arr.ndim == 2:
        img = QImage(arr.data, w, h, 2 * w, QImage.Format.Format_Grayscale16)
    else:
        img = QImage(arr.data, w, h, 3 * w, QImage.Format.Format_RGB888)
    img.save(path, "PNG")


def meters(mm):
    return f"{mm / 1000:.2f} m"


def pill(p, text, at, fg=QColor("white"), bg=QColor(0, 0, 0, 170)):
    """Rounded label whose left-centre sits at `at`."""
    fm = p.fontMetrics()
    r = QRectF(at.x(), at.y() - 12, fm.horizontalAdvance(text) + 18, 24)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(r, 12, 12)
    p.setPen(fg)
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
    return r


class VideoView(QWidget):
    """Draws an image scaled to fit with rounded corners, plus optional overlays."""

    def __init__(self, placeholder, aspect=4 / 3):
        super().__init__()
        self.img = None
        self.placeholder = placeholder
        self.aspect = aspect
        self.overlay = None          # callable(painter, target_rect)
        self.mouse = None
        self.setMouseTracking(True)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_image(self, rgb):
        self.img = None if rgb is None else to_qimage(rgb)
        self.update()

    def set_placeholder(self, text):
        self.placeholder = text
        self.update()

    def target(self):
        r = QRectF(self.rect())
        w = min(r.width(), r.height() * self.aspect)
        h = w / self.aspect
        return QRectF(r.x() + (r.width() - w) / 2, r.y() + (r.height() - h) / 2, w, h)

    def mouseMoveEvent(self, e):
        self.mouse = e.position()
        self.update()

    def leaveEvent(self, e):
        self.mouse = None
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        t = self.target()
        path = QPainterPath()
        path.addRoundedRect(t, 10, 10)
        p.fillPath(path, QColor("#0b0c0e"))
        if self.img is None:
            p.setPen(QColor(MUTED))
            p.drawText(t, Qt.AlignmentFlag.AlignCenter, self.placeholder)
            return
        p.setClipPath(path)
        p.drawImage(t, self.img)
        p.setClipping(False)
        if self.overlay:
            self.overlay(p, t)


class Legend(QWidget):
    """Turbo gradient with the current near / far range."""

    def __init__(self):
        super().__init__()
        self.lo = self.hi = None
        self.setFixedHeight(30)

    def set_range(self, lo, hi):
        self.lo, self.hi = lo, hi
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = p.font()
        f.setPixelSize(11)
        p.setFont(f)
        lbl_w = 64
        bar = QRectF(lbl_w, 11, self.width() - 2 * lbl_w, 8)
        g = QLinearGradient(bar.topLeft(), bar.topRight())
        for i in range(0, 256, 15):
            r, gg, b = TURBO[i]
            g.setColorAt(i / 255, QColor(int(r), int(gg), int(b)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(bar, 4, 4)
        p.setPen(QColor(MUTED))
        near = meters(self.lo) if self.lo is not None else "—"
        far = meters(self.hi) if self.hi is not None else "—"
        p.drawText(QRectF(0, 0, lbl_w - 8, 30), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, near)
        p.drawText(QRectF(self.width() - lbl_w + 8, 0, lbl_w, 30),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, far)


class Card(QFrame):
    def __init__(self, title, view, footer=None):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)
        head = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setObjectName("cardTitle")
        head.addWidget(self.title)
        head.addStretch()
        self.chips = []
        for _ in range(2):
            c = QLabel()
            c.setObjectName("chip")
            c.hide()
            head.addWidget(c)
            self.chips.append(c)
        lay.addLayout(head)
        lay.addWidget(view, 1)
        if footer is not None:
            lay.addWidget(footer)

    def set_chips(self, *texts):
        for c, t in zip(self.chips, list(texts) + [None] * 2):
            c.setVisible(bool(t))
            if t:
                c.setText(t)


def button(text, name="tool", checkable=False, tip=None):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCheckable(checkable)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # keep Space/Tab for shortcuts
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    return b


# macOS virtual key codes -> action (layout independent, so Korean input works)
MAC_KEYS = {48: "tab", 4: "h", 37: "l", 35: "p", 49: "space", 12: "q", 53: "esc"}
QT_KEYS = {Qt.Key.Key_Tab: "tab", Qt.Key.Key_H: "h", Qt.Key.Key_L: "l", Qt.Key.Key_P: "p",
           Qt.Key.Key_Space: "space", Qt.Key.Key_Q: "q", Qt.Key.Key_Escape: "esc"}


class MainWindow(QMainWindow):
    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self.kind = "searching"
        self.last = None             # latest frame dict
        self.setWindowTitle("Astra Viewer")
        self.resize(1360, 660)
        self.setMinimumSize(760, 420)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 14, 18, 12)
        outer.setSpacing(14)

        # ---- top bar
        top = QHBoxLayout()
        top.setSpacing(10)
        title = QLabel("Astra Viewer")
        title.setObjectName("title")
        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        self.state_lbl = QLabel()
        self.state_lbl.setObjectName("status")
        top.addWidget(title)
        top.addSpacing(6)
        top.addWidget(self.dot)
        top.addWidget(self.state_lbl)
        top.addStretch()

        seg = QFrame()
        seg.setObjectName("seg")
        seg_lay = QHBoxLayout(seg)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(2)
        self.views = QButtonGroup(self)
        self.view_btn = {}
        for kind, label, tip in [("color", "Depth + Color", "Tab"), ("ir", "Depth + IR", "Tab"),
                                 ("hd", "HD Color", "H · 1280×960, ~6.5fps, no depth")]:
            b = button(label, name="", checkable=True, tip=tip)
            self.views.addButton(b)
            seg_lay.addWidget(b)
            self.view_btn[kind] = b
            b.clicked.connect(lambda _=False, k=kind: self.choose_view(k))
        top.addWidget(seg)
        top.addStretch()

        self.laser_btn = button("Laser on", checkable=True, tip="L · infrared pattern projector")
        self.laser_btn.clicked.connect(self.toggle_laser)
        self.pause_btn = button("Pause", checkable=True, tip="P · turns off all streams (lets the camera cool)")
        self.pause_btn.clicked.connect(self.toggle_pause)
        self.snap_btn = button("Snapshot", name="accent", tip="Space · ~/Pictures/Astra Viewer")
        self.snap_btn.clicked.connect(self.snapshot)
        for b in (self.laser_btn, self.pause_btn, self.snap_btn):
            top.addWidget(b)
        outer.addLayout(top)

        # ---- cards
        self.depth_view = VideoView("Waiting for camera…")
        self.depth_view.overlay = self.draw_depth_overlay
        self.legend = Legend()
        self.depth_card = Card("DEPTH", self.depth_view, self.legend)
        self.side_view = VideoView("Waiting for camera…")
        spacer = QWidget()
        spacer.setFixedHeight(self.legend.height())    # keeps both images the same size
        self.side_card = Card("COLOR", self.side_view, spacer)
        cards = QHBoxLayout()
        cards.setSpacing(14)
        cards.addWidget(self.depth_card, 1)
        cards.addWidget(self.side_card, 1)
        outer.addLayout(cards, 1)

        # ---- bottom line
        bottom = QHBoxLayout()
        self.toast = QLabel()
        self.toast.setObjectName("toast")
        hint = QLabel("Tab Color/IR   ·   H HD   ·   L Laser   ·   P Pause   ·   Space Snapshot   ·   Q Quit"
                      "        Hover over the depth view to see the distance")
        hint.setObjectName("hint")
        bottom.addWidget(self.toast)
        bottom.addStretch()
        bottom.addWidget(hint)
        outer.addLayout(bottom)
        self.toast_timer = QTimer(self, singleShot=True, timeout=lambda: self.toast.clear())

        worker.frames.connect(self.on_frames)
        worker.status.connect(self.on_status)
        worker.message.connect(self.show_toast)
        self.on_status("searching")

    # ---- worker -> UI
    def on_status(self, kind):
        self.kind = kind
        live = kind in ("color", "ir", "hd")
        color, text = {
            "searching": ("#ff9f0a", "Looking for camera · plug it in or close other apps using it"),
            "paused": ("#8e8f96", "Paused · camera streams off"),
        }.get(kind, ("#30d158", "Connected · Astra Mini"))
        self.dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        self.state_lbl.setText(text)

        for k, b in self.view_btn.items():
            b.setEnabled(kind != "searching")
            b.setChecked(k == kind)
        if not live:
            self.views.setExclusive(False)   # allow "nothing selected" while paused
            for b in self.view_btn.values():
                b.setChecked(False)
            self.views.setExclusive(True)
        self.pause_btn.setEnabled(kind != "searching")
        self.pause_btn.setChecked(kind == "paused")
        self.pause_btn.setText("Resume" if kind == "paused" else "Pause")
        self.laser_btn.setEnabled(kind in ("color", "ir"))
        self.snap_btn.setEnabled(live)

        self.depth_card.setVisible(kind != "hd")
        self.side_card.title.setText({"ir": "INFRARED", "hd": "HD COLOR"}.get(kind, "COLOR"))
        self.side_view.aspect = 4 / 3
        self.last = None
        self.depth_view.set_image(None)
        self.side_view.set_image(None)
        msg = {"searching": "Waiting for camera…", "paused": "Paused · press P or Resume"}.get(kind, "Starting…")
        self.depth_view.set_placeholder(msg)
        self.side_view.set_placeholder(msg)
        self.depth_card.set_chips()
        self.side_card.set_chips()
        self.legend.set_range(None, None)

    def on_frames(self, f):
        if f["kind"] != self.kind:
            return                    # stale frame from before a view switch
        self.last = f
        if f["side"] is not None:
            self.side_view.set_image(f["side"])
            h, w = f["side"].shape[:2]
            self.side_card.set_chips(f"{w}×{h}", f"{f['fps']:.1f} fps")
        if f.get("depth_rgb") is not None:
            self.depth_view.set_image(f["depth_rgb"])
            self.legend.set_range(f["lo"], f["hi"])
            if f["laser"]:
                self.depth_card.set_chips(f"valid {f['valid'] * 100:.0f}%")
            else:
                self.depth_card.set_chips("Laser off")
        self.laser_btn.setChecked(not f["laser"])
        self.laser_btn.setText("Laser on" if f["laser"] else "Laser off")

    def draw_depth_overlay(self, p, t):
        f = self.last
        if not f or f.get("depth") is None:
            return
        a = f["depth"]
        h, w = a.shape
        m = self.depth_view.mouse
        if m is not None and t.contains(m):
            pt = m
        else:
            pt = t.center()
        x = min(w - 1, max(0, int((pt.x() - t.x()) / t.width() * w)))
        y = min(h - 1, max(0, int((pt.y() - t.y()) / t.height() * h)))
        mm = int(a[y, x])
        font = QFont(p.font())
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QPen(QColor(0, 0, 0, 140), 4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(pt, 9, 9)
        p.setPen(QPen(QColor("white"), 2))
        p.drawEllipse(pt, 9, 9)
        label = meters(mm) if mm else "no reading"
        at = QPointF(pt.x() + 16, pt.y())
        if at.x() + 110 > t.right():
            at = QPointF(pt.x() - 16 - p.fontMetrics().horizontalAdvance(label) - 18, pt.y())
        pill(p, label, at)

    def show_toast(self, text, ms=3000):
        self.toast.setText(text)
        self.toast_timer.start(ms)

    # ---- UI -> worker
    def choose_view(self, kind):
        if self.kind == "searching":
            return
        self.worker.send("view", kind)

    def toggle_laser(self):
        if self.last and self.kind in ("color", "ir"):
            on = not self.last["laser"]
            self.worker.send("laser", on)
            self.show_toast("Laser on" if on else "Laser off · depth measurement stops", 2000)

    def toggle_pause(self):
        if self.kind == "paused":
            self.worker.send("resume")
        elif self.kind != "searching":
            self.worker.send("pause")

    def snapshot(self):
        f = self.last
        if not f:
            return
        os.makedirs(SNAP_DIR, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if f["side"] is not None:
            save_png(f"{SNAP_DIR}/{stamp}_{f['kind']}.png", f["side"])
        if f.get("depth") is not None:
            save_png(f"{SNAP_DIR}/{stamp}_depth_mm.png", f["depth"])   # 16-bit, value = mm
            save_png(f"{SNAP_DIR}/{stamp}_depth_view.png", f["depth_rgb"])
        self.show_toast(f"Saved · ~/Pictures/Astra Viewer/{stamp}_*.png")

    # ---- keyboard
    def event(self, e):
        if e.type() == e.Type.KeyPress and not e.isAutoRepeat():
            key = MAC_KEYS.get(e.nativeVirtualKey()) or QT_KEYS.get(e.key())
            if key and not e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier):
                self.on_key(key)
                return True
        return super().event(e)

    def on_key(self, key):
        if key in ("q", "esc"):
            self.close()
        elif key == "tab" and self.kind in ("color", "ir"):
            self.choose_view("ir" if self.kind == "color" else "color")
        elif key == "h" and self.kind in ("color", "ir", "hd"):
            self.choose_view("color" if self.kind == "hd" else "hd")
        elif key == "l":
            self.toggle_laser()
        elif key == "p":
            self.toggle_pause()
        elif key == "space" and self.snap_btn.isEnabled():
            self.snapshot()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Astra Viewer")
    app.setStyleSheet(STYLE)
    worker = CameraWorker()
    win = MainWindow(worker)
    win.show()
    worker.start()
    app.exec()                         # returns on Q / ESC / close button / Cmd+Q / Dock quit

    win.hide()                         # disappear right away; stopping streams takes ~2s
    app.processEvents()
    worker.running = False
    worker.wait(5000)
    os._exit(0)


if __name__ == "__main__":
    main()
