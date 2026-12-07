"""Controller diagram interaction tests; no device access."""
import os
import unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
try:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    raise unittest.SkipTest('Qt diagram tests require PySide6')
from flydigi.pad_view import DetailedPad


class DetailedPadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.pad=DetailedPad();self.pad.resize(900,540);self.pad.show();self.app.processEvents()

    def tearDown(self):
        self.pad.close()

    def position(self,key):
        x,y,_,_=self.pad.CONTROLS[key];scale,dx,dy=self.pad._transform()
        return QPoint(round(x*scale+dx),round(y*scale+dy))

    def test_control_selection_signal(self):
        seen=[];self.pad.clicked.connect(seen.append)
        for key in (18,19,4,8,12,13,14,15):
            QTest.mouseClick(self.pad,Qt.LeftButton,pos=self.position(key))
            self.assertEqual(self.pad.selected,key)
        self.assertEqual(seen,[18,19,4,8,12,13,14,15])

    def test_hitmap_scales_with_widget(self):
        for width,height in ((420,240),(660,430),(1200,460)):
            self.pad.resize(width,height);self.app.processEvents()
            for key in self.pad.CONTROLS:
                self.assertEqual(self.pad._hit(QPointF(self.position(key))),key)

    def test_background_does_not_select(self):
        seen=[];self.pad.clicked.connect(seen.append)
        QTest.mouseClick(self.pad,Qt.LeftButton,pos=QPoint(2,2))
        self.assertEqual(seen,[]);self.assertIsNone(self.pad.selected)

    def test_original_control_layout_has_only_two_rear_buttons(self):
        self.assertIn(18,self.pad.CONTROLS);self.assertIn(19,self.pad.CONTROLS)
        self.assertFalse(any(k in self.pad.CONTROLS for k in (16,17,20,21,22,23)))
        self.assertFalse(self.pad.grab().isNull())
