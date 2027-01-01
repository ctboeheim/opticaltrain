"""Symbolic equipment drawings in a local 92 × 92 coordinate system."""
import re

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QLinearGradient, QPen

BLUE = "#77d9ff"
METAL = "#70879d"
EDGE = "#354b61"


def cylinder(p, x, half, width, color, radius=2):
    base = QColor(color)
    fill = QLinearGradient(0, -half, 0, half)
    for stop, tint in ((0, base.darker(155)), (.18, base.lighter(145)),
                       (.47, base), (.85, base.darker(165)), (1, base.darker(120))):
        fill.setColorAt(stop, tint)
    p.setPen(QPen(QColor("#0a1423"), 1))
    p.setBrush(fill)
    p.drawRoundedRect(QRectF(x, -half, width, 2 * half), radius, radius)


def radius(end):
    """Use interface diameter as a visual cue, never as a housing measurement."""
    sizes = {"SCT": 50.8, "Eyepiece125": 31.75, "Eyepiece2": 50.8, "CS": 25.4}
    diameters = []
    for c in end:
        if re.fullmatch(r"M[0-9.]+", c.label):
            diameters.append(float(c.label[1:]))
        elif c.label in sizes:
            diameters.append(sizes[c.label])
    return max(12, min(33, max(diameters, default=42) * .48))


def thread(p, x, half, width):
    cylinder(p, x, half, width, METAL, 1)
    for offset in range(1, width, 3):
        cylinder(p, x + offset, half, 1.3, EDGE, .4)


def ring(p, part, plate=False):
    """Slightly oblique view exposes the bore and the thin threaded edge."""
    outer = max(radius(part.tel), radius(part.cam)) + (6 if plate else 1)
    bore = min(radius(part.tel), radius(part.cam), outer - 4)
    depth = 12 if plate else 8
    front = depth / 2
    # Show the female face on the corresponding end.
    p.save()
    if any(c.gender == "male" for c in part.cam):
        p.scale(-1, 1)
    cylinder(p, -front-3, outer, depth+3, EDGE, 3)
    for x in range(-int(front), int(front), 2):
        p.setPen(QPen(QColor("#879cae"), .9))
        p.drawEllipse(QRectF(x-5, -outer, 10, 2*outer))
    if plate:
        cylinder(p, -front, outer, depth, METAL, 1)
    rim = QLinearGradient(0, -outer, 0, outer)
    for stop, color in ((0, "#bed0dc"), (.32, "#42566b"), (.7, "#28394c"), (1, "#8ea3b6")):
        rim.setColorAt(stop, QColor(color))
    p.setBrush(rim)
    p.setPen(QPen(QColor("#a9bdd0"), 1))
    p.drawEllipse(QRectF(front-6, -outer, 12, 2*outer))
    p.setBrush(QColor("#102031"))
    p.setPen(QPen(QColor("#0b111f"), 1.6))
    p.drawEllipse(QRectF(front-4.5, -bore, 9, 2*bore))
    p.setPen(QPen(QColor("#647c93"), 1))
    p.drawArc(QRectF(front-3, -bore, 7, 2*bore), -85*16, 170*16)
    p.restore()


def adapter(p, part):
    name = re.sub(r"[\s‐‑–-]", "", part.name.casefold())
    length = part.length()
    if "visualback" in name:
        cylinder(p, -37, 28, 19, EDGE)
        cylinder(p, -31, 29, 5, METAL)
        cylinder(p, -18, 20, 53, METAL)
        cylinder(p, 27, 22, 9, EDGE)
        p.fillRect(QRectF(12, -32, 5, 14), QColor("#a6b5c4"))
        p.fillRect(QRectF(6, -37, 17, 8), QColor(EDGE))
    elif "plate" in name:
        ring(p, part, plate=True)
    elif ("stepdown" in name or "stepup" in name or "recessed" in name
          or (length is not None and length <= 3)):
        ring(p, part)
    else:
        # Compress long extensions so even the longest fits the diagram cell.
        width = 42 if length is None else min(82, 16 + length * 1.5)
        left, right = radius(part.tel), radius(part.cam)
        half = max(left, right) + 2
        cylinder(p, -width/2+3, half-2, width-6, EDGE)
        for direction, end, size in ((-1, part.tel, left), (1, part.cam, right)):
            p.save()
            p.scale(direction, 1)
            if any(c.gender == "male" for c in end):
                thread(p, width/2-9, size, 9)
                cylinder(p, width/2-12, half, 3, METAL, 1)
            else:
                collar = min(width/2, 18 if "tadapter" in name else 8)
                cylinder(p, width/2-collar, half+3, collar, METAL)
                cylinder(p, width/2-4, half+3, 2, EDGE, 1)
            p.restore()


def instrument(p, item):
    """Representative housings, in a local coordinate system centred on the axis."""
    kind = item.component.type.removeprefix("type_")
    metal, edge = "#657e99", "#374d66"
    p.save()
    if item.flipped:
        p.scale(-1, 1)
    if kind in ("telescope", "refractor", "camera_lens", "guide_scope"):
        cylinder(p, -43, 34, 68, "#c2d1de", 4)
        cylinder(p, -44, 38, 11, edge)
        cylinder(p, -43, 31, 3, BLUE)
        cylinder(p, 16, 37, 11, edge)
        cylinder(p, 27, 19, 14, metal)
        cylinder(p, -33, 34, 3, "#f8a54a")
    elif kind in ("camera", "dslr"):
        cylinder(p, -42, 17, 17, metal)
        cylinder(p, -29, 32, 64, "#d45b43", 5)
        cylinder(p, 29, 31, 10, edge)
        cylinder(p, -28, 31, 5, "#f79965")
        for x in range(6, 26, 4):
            cylinder(p, x, 29, 2, "#8c382e")
        cylinder(p, -14, 15, 4, "#ffdc82")
    elif kind in ("filter_wheel", "filter_holder", "oag", "rotator", "focuser"):
        cylinder(p, -38, 17, 76, metal)
        wheel = kind == "filter_wheel"
        half = 46 if wheel else 30
        cylinder(p, -22, half, 44, edge, 5)
        cylinder(p, -16, half, 6, "#ef8061")
        cylinder(p, 14, half, 5, metal)
        if not wheel:
            p.setBrush(QColor("#547189"))
            p.drawRoundedRect(QRectF(-8, -41, 28, 18), 3, 3)
    elif kind in ("adapter", "spacer", "extender"):
        adapter(p, item.component)
    elif kind in ("reducer", "flattener", "corrector"):
        cylinder(p, -23, 26, 37, edge)
        thread(p, 14, 22, 10)
        cylinder(p, -22, 28, 7, metal)
        cylinder(p, 8, 27, 5, metal)
        p.setBrush(QColor("#82e3ed"))
        p.drawEllipse(QRectF(-9, -21, 9, 42))
    elif kind in ("barlow", "eyepiece"):
        cylinder(p, -41, 15, 35, "#a8bdcc")
        cylinder(p, -30, 14, 7, metal)
        cylinder(p, -9, 23, 39, edge)
        if kind == "eyepiece":
            cylinder(p, -5, 26, 28, "#283e52")
            cylinder(p, 25, 21, 15, metal)
        else:
            thread(p, 29, 14, 10)
        cylinder(p, -10, 24, 4, metal)
        p.setBrush(QColor("#82e3ed"))
        p.drawEllipse(QRectF(-6, -15, 6, 30))
    else:
        cylinder(p, -23, 21, 46, metal)
        cylinder(p, -17, 23, 34, edge)
    p.restore()
