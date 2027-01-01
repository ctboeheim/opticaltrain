"""Build a local Dock launcher using the active project virtual environment."""
import json
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
import sysconfig

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
APP = BUILD / "Optical Train.app"


def icon():
    image = QImage(1024, 1024, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    bg = QLinearGradient(100, 80, 850, 950)
    bg.setColorAt(0, QColor("#275575"))
    bg.setColorAt(1, QColor("#070d23"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(QRectF(82, 82, 860, 860), 195, 195)
    glass = QRadialGradient(435, 398, 440)
    for stop, color in [(0, "#16455e"), (.55, "#0e1c46"), (.78, "#20538c"), (1, "#60e5e1")]:
        glass.setColorAt(stop, QColor(color))
    p.setBrush(glass)
    p.setPen(QPen(QColor("#b3efff"), 20))
    p.drawEllipse(QPointF(512, 512), 326, 326)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor("#77dce7"), 8))
    p.drawEllipse(QPointF(512, 512), 277, 277)
    p.setPen(Qt.PenStyle.NoPen)
    for x, y, r in [(470, 537, 205), (646, 365, 72), (660, 632, 32), (344, 360, 21)]:
        p.setBrush(QColor("#fff7d9" if r > 100 else "#a4f5ff"))
        p.drawPolygon(QPolygonF([QPointF(x+a*r, y+b*r) for a,b in
            [(0,-1),(.16,-.16),(.86,0),(.16,.16),(0,1),(-.16,.16),(-.86,0),(-.16,-.16)]]))
    p.end()
    icons = BUILD / "OpticalTrain.iconset"
    icons.mkdir(exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            out = image.scaledToWidth(size * scale, Qt.TransformationMode.SmoothTransformation)
            if not out.save(str(icons / f"icon_{size}x{size}{suffix}.png")):
                raise OSError("Could not write application icon")
    # Modern ICNS entries contain PNG payloads, including separate Retina slots.
    chunks = []
    for tag, path in zip(("icp4", "ic11", "icp5", "ic12", "ic07", "ic13",
                          "ic08", "ic14", "ic09", "ic10"),
                         sorted(icons.glob("*.png"), key=lambda p: (
                             int(p.stem.split("_")[1].split("x")[0]), "@" in p.stem)), strict=True):
        png = path.read_bytes()
        chunks.append(struct.pack(">4sI", tag.encode(), len(png) + 8) + png)
    payload = b"".join(chunks)
    (APP / "Contents/Resources/OpticalTrain.icns").write_bytes(
        struct.pack(">4sI", b"icns", len(payload) + 8) + payload)


def main():
    if sys.prefix == sys.base_prefix or sys.platform != "darwin":
        raise SystemExit("Run on macOS using the opticaltrain virtual environment.")
    contents = APP / "Contents"
    for directory in ("MacOS", "Resources"):
        (contents / directory).mkdir(parents=True, exist_ok=True)
    info = dict(CFBundleExecutable="OpticalTrain", CFBundleName="Optical Train",
                CFBundleDisplayName="Optical Train", CFBundleIdentifier="local.opticaltrain.builder",
                CFBundlePackageType="APPL", CFBundleIconFile="OpticalTrain.icns",
                CFBundleVersion="1", CFBundleShortVersionString="0.1.0",
                NSHighResolutionCapable=True, NSPrincipalClass="NSApplication")
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    icon()
    exe = contents / "MacOS/OpticalTrain"
    subprocess.run(["clang", "-O2", "-I" + sysconfig.get_path("include"),
                    "-L" + sysconfig.get_config_var("LIBDIR"),
                    "-lpython" + sysconfig.get_config_var("VERSION"),
                    "-DPROJECT_ROOT=" + json.dumps(str(ROOT)),
                    "-DVENV_PYTHON=" + json.dumps(sys.executable),
                    ROOT / "macos/launcher.c", "-o", exe], check=True)
    subprocess.run([exe, "--help"], check=True)
    print(APP)


if __name__ == "__main__":
    main()
