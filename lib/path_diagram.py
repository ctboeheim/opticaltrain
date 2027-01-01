"""Interactive, telescope-to-sensor schematic of the current draft."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QScrollArea, QToolTip, QWidget

from .connection import Status
from .catalog import describe_end
from .instruments import instrument


JOINTS = {
    Status.COMPATIBLE: ("✓", "#5fe2b6", "Fits"),
    Status.INCOMPATIBLE: ("×", "#ff817c", "Mismatch"),
    Status.UNKNOWN: ("?", "#ffcd72", "Unknown"),
}
INK = "#e6effb"
MUTED = "#a4bad2"
BLUE = "#77d9ff"
DARK = "#101e30"


def dimension(value):
    return "—" if value is None else f"{value:g} mm"


class PathDiagram(QWidget):
    selected = Signal(int)
    edit = Signal(int)

    def __init__(self):
        super().__init__()
        self.items = ()
        self.joints = []
        self.current = -1
        self.start = self.end = -1
        self.actual = None
        self.setMinimumHeight(294)
        self.setMouseTracking(True)
        self.setAccessibleName("Optical path, telescope to camera")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_path(self, stack, start, end, actual):
        self.items = stack.items
        self.joints = stack.joints()
        self.start, self.end, self.actual = start, end, actual
        self.setMinimumWidth(max(480, 114 * len(self.items) + 36))
        self.update()

    def geometry_for_path(self):
        count = max(1, len(self.items))
        width = min(210, (self.width() - 36) / count)
        return (self.width() - count * width) / 2, width

    def center(self, i):
        origin, width = self.geometry_for_path()
        return QPointF(origin + (i + .5) * width, self.height() / 2 - 3)

    def hit(self, point):
        origin, width = self.geometry_for_path()
        i = int((point.x() - origin) // width)
        return i if 0 <= i < len(self.items) else -1

    def mousePressEvent(self, event):
        i = self.hit(event.position())
        if event.button() == Qt.MouseButton.LeftButton and i >= 0:
            self.selected.emit(i)

    def mouseDoubleClickEvent(self, event):
        i = self.hit(event.position())
        if event.button() == Qt.MouseButton.LeftButton and i >= 0:
            self.edit.emit(i)

    def keyPressEvent(self, event):
        key = event.key()
        if self.items and key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            offset = 1 if key == Qt.Key.Key_Right else -1
            self.selected.emit(max(0, min(self.current + offset, len(self.items) - 1)))
        elif self.current >= 0 and key in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self.edit.emit(self.current)
        else:
            super().keyPressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position()
        i = self.hit(pos)
        self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
        if i < 0:
            QToolTip.hideText()
            return
        origin, width = self.geometry_for_path()
        boundary = round((pos.x() - origin) / width)
        if 0 < boundary < len(self.items) and abs(pos.x() - origin - boundary * width) < 14:
            joint = self.joints[boundary - 1]
            desc = f"{JOINTS[joint.match.status][2]} · {joint.match.reason}"
            desc += f"\n{', '.join(joint.left.cam) or '—'}  →  {', '.join(joint.right.tel) or '—'}"
        else:
            item = self.items[i]
            part = item.component
            desc = (f"{i+1}. {part.brand} {part.name}\nTelescope   {', '.join(item.tel) or '—'}"
                    f"\nCamera   {', '.join(item.cam) or '—'}\nLength   {dimension(part.length())}")
        QToolTip.showText(event.globalPosition().toPoint(), desc, self)

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.paint_path(p)
        finally:
            p.end()

    def paint_path(self, p):
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(DARK))

        def text(x, y, width, value, color=INK, size=12, bold=False):
            font = self.font()
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(QColor(color))
            value = p.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, int(width))
            p.drawText(QRectF(x-width/2, y-10, width, 20), Qt.AlignmentFlag.AlignCenter, value)

        if not self.items:
            text(w/2, h/2, w-20, "Select a catalog component and click Insert to start the path.", MUTED, 14)
            return
        origin, width = self.geometry_for_path()
        axis = self.center(0).y()
        text(91, 17, 160, "TELESCOPE   →   CAMERA", BLUE, 11, True)
        text(w-98, 17, 182, "Schematic · not to scale", MUTED, 11)
        if w > 680:
            for n, (symbol, color, label) in enumerate(JOINTS.values()):
                text(w/2 + (n-1)*100, 17, 99, f"{symbol}  {label}", color, 12)
        if 0 <= self.current < len(self.items):
            x = self.center(self.current).x()
            p.setBrush(QColor("#1c3854"))
            p.setPen(QPen(QColor("#4585af"), 1))
            p.drawRoundedRect(QRectF(x-width/2+4, 34, width-8, h-91), 8, 8)
        p.setPen(QPen(QColor("#4d748d"), 2))
        p.drawLine(QPointF(origin, axis), QPointF(w-origin, axis))
        for i, item in enumerate(self.items):
            x = self.center(i).x()
            part = item.component
            text(x, 48, width-14, f"{i+1}   {part.brand}", BLUE if i == self.current else MUTED, 11)
            # Use two lines for long names, keeping the complete name in the tooltip.
            font = self.font()
            font.setPixelSize(12)
            font.setBold(True)
            p.setFont(font)
            words = part.name.split()
            first = words.pop(0) if words else "—"
            while words and p.fontMetrics().horizontalAdvance(first+" "+words[0]) < width-12:
                first += " " + words.pop(0)
            text(x, 65, width-12, first, INK, 12, True)
            rest = " ".join(words)
            size = 11 if p.fontMetrics().horizontalAdvance(rest) > width-12 else 12
            text(x, 80, width-12, rest, INK, size, True)
            p.save()
            p.translate(x, axis)
            p.scale(1, min(1, (axis-101)/46))
            instrument(p, item)
            p.restore()
            left = describe_end(item.tel, {}) or "—"
            right = describe_end(item.cam, {}) or "—"
            ends = f"{left} → {right}"
            text(x, h-94, width-8, ends, MUTED, 10 if len(ends) > 16 and width < 150 else 11)
            text(x, h-73, width-12, ("↔  " if item.flipped else "") + dimension(part.length()),
                 BLUE if i == self.current else INK, 13, True)

        p.setPen(QPen(QColor("#a8ebff"), 1.5, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(origin, axis), QPointF(w-origin, axis))
        p.setBrush(QColor(BLUE))
        p.setPen(Qt.PenStyle.NoPen)
        tip = w-origin+6
        p.drawPolygon(QPolygonF([QPointF(tip, axis), QPointF(tip-10, axis-5), QPointF(tip-10, axis+5)]))
        for i, joint in enumerate(self.joints, 1):
            symbol, color, _ = JOINTS[joint.match.status]
            x = origin + width*i
            p.setBrush(QColor(DARK))
            p.setPen(QPen(QColor(color), 1.5))
            p.drawEllipse(QPointF(x, axis), 10, 10)
            text(x, axis, 20, symbol, color, 14, True)

        if 0 <= self.start < self.end < len(self.items):
            a, b = origin+(self.start+1)*width, origin+(self.end+1)*width
            y = h-42
            p.setPen(QPen(QColor(BLUE), 1.5))
            p.drawLine(QPointF(a, y), QPointF(b, y))
            for x in (a, b):
                p.drawLine(QPointF(x, y-7), QPointF(x, y+7))
            mid = max(90, min(w-90, (a+b)/2))
            text(mid, h-21, 180, f"Backfocus   {dimension(self.actual)}", BLUE, 13, True)
        else:
            message = "Choose backfocus start and end in the builder" if min(self.start, self.end) < 0 else "Start must precede end"
            text(w/2, h-28, w-20, message, MUTED)


class PathScroll(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.Window)
        self.setMinimumSize(480, 316)
        self.canvas = PathDiagram()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setWidget(self.canvas)

    def select(self, index):
        self.canvas.current = index
        self.canvas.update()
        if index >= 0 and self.isVisible():
            point = self.canvas.center(index)
            self.ensureVisible(int(point.x()), int(point.y()), 64, 60)
