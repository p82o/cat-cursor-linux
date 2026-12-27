"""Overlay geometry regression tests. Run with QT_QPA_PLATFORM=offscreen."""
import os
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from catcursor.overlay import OverlaySurface


class OverlayGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_monitor_coverage(self):
        for desktop, xwayland, inset in (("GNOME", True, 1), ("GNOME", False, 0), ("KDE", True, 0)):
            with self.subTest(desktop=desktop, xwayland=xwayland), \
                    patch.dict(os.environ, XDG_CURRENT_DESKTOP=desktop), \
                    patch("catcursor.overlay.xwayland", return_value=xwayland), \
                    patch("catcursor.overlay.is_wayland", return_value=False):
                screen = Mock()
                screen.geometry.return_value = QRect(0, 0, 3440, 1440)
                surface = OverlaySurface(screen)
                self.addCleanup(surface.close)
                expected = QRect(0, 0, 3440, 1440 - inset)
                self.assertEqual(surface.geometry(), expected)
                self.assertEqual(surface.sync_geometry(), expected)

                screen.geometry.return_value = QRect(-1920, 120, 1920, 1080)
                expected = QRect(-1920, 120, 1920, 1080 - inset)
                self.assertEqual(surface.sync_geometry(), expected)
                self.assertEqual(surface.geometry(), expected)


if __name__ == "__main__":
    unittest.main()
