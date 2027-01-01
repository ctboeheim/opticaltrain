import unittest

from PySide6.QtGui import QImage, QPainter

from lib import Component, Placement
from lib.instruments import instrument


def render(name, length, flipped=False):
    part = Component(name, type="type_adapter", optical_length=length, reversible=True,
                     tel=["M54::male"], cam=["M42::female"])
    image = QImage(100, 100, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    painter.translate(50, 50)
    instrument(painter, Placement(part, flipped))
    painter.end()
    return image


class InstrumentTests(unittest.TestCase):
    def test_thin_ring_and_extension(self):
        def width(image):
            return sum(image.pixelColor(x, 50).alpha() > 0 for x in range(100))

        ring = width(render("M54→M42 Stepdown", 0))
        spacer = width(render("Spacer", 15))
        tube = width(render("T-Adapter", 50))
        self.assertGreater(ring, 0)
        self.assertLess(ring, spacer)
        self.assertLess(spacer, tube)

    def test_flip_moves_ring_face(self):
        normal = render("Step-down ring", 0)
        flipped = render("Step-down ring", 0, True)
        self.assertNotEqual(normal, flipped)
