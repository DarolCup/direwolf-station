import os,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
try:
    from PySide6.QtWidgets import QApplication,QMessageBox
except ImportError:
    raise unittest.SkipTest('Qt GUI tests require PySide6')
from unittest.mock import patch
from pathlib import Path
from flydigi.gui import Window,STYLE
from flydigi.protocol import DeviceInfo
from flydigi.settings import validate_blob
class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]);cls.app.setStyleSheet(STYLE)
    def setUp(self):
        self.noauto=patch.object(Window,'reload',lambda self:None);self.noauto.start()
        self.w=Window();self.w.show()
        cfg=validate_blob((Path(__file__).parent/'fixtures/direwolf3_slot0_840.bin').read_bytes())
        self.w.loaded((DeviceInfo(95,b'\0'*4,'5.3.1.4',(0,0),4,2,1,5),cfg),0)
        self.w.set_busy(False);self.app.processEvents()
    def tearDown(self):
        self.w.cfg=None;self.w.close();self.noauto.stop()
    def test_initial_no_mutations(self):self.assertEqual(self.w.collect(),{})
    def test_key_only_change(self):
        self.w.key_widgets[18][0].setCurrentIndex(self.w.key_widgets[18][0].findData(4))
        self.assertEqual(self.w.collect(),{'keys':{'18':[4,0,0]}})
    def test_all_pages_render(self):
        for i in range(self.w.nav.count()):self.w.nav.setCurrentRow(i);self.app.processEvents();self.assertFalse(self.w.grab().isNull())
    def test_slot_change_blocks_apply(self):
        self.w.set_busy(False);self.assertTrue(self.w.apply_button.isEnabled());self.w.slot.setCurrentIndex(1);self.assertFalse(self.w.apply_button.isEnabled())
    def test_busy_blocks_edits_and_close(self):
        self.w.set_busy(True);self.assertFalse(self.w.stack.isEnabled());self.assertFalse(self.w.slot.isEnabled());self.assertFalse(self.w.apply_button.isEnabled())
    def test_macro_builder_roundtrip(self):
        from flydigi.macro_ui import MacroBuilder
        builder=self.w.findChild(MacroBuilder);builder.store()
        changes=self.w.collect();self.assertEqual(changes['macros'][0],{'key':18,'mode':1,'actions':[[0,4,1],[100,4,0]]})

    def test_gyro_presets_and_disable(self):
        self.w.gyro_preset('fps')
        self.assertEqual(self.w.collect()['motion'],[2,8,0,8,25,20,0,0])
        self.w.gyro_preset('racing')
        self.assertEqual(self.w.collect()['motion'],[1,8,0,8,25,20,1,0])
        self.w.gyro_preset('off')
        self.assertEqual(self.w.collect()['motion'][0],0)

    def test_quick_mapping_sync_and_discard(self):
        quick=self.w.quick[18];quick.setCurrentIndex(quick.findData(4))
        self.assertEqual(self.w.collect(),{'keys':{'18':[4,0,0]}})
        source=self.w.key_widgets[18][0];source.setCurrentIndex(source.findData(5))
        self.assertEqual(quick.currentData(),5)
        self.w.discard();self.assertEqual(self.w.collect(),{})
        self.assertEqual(quick.currentData(),255)
    def test_grouped_navigation(self):
        self.assertEqual(self.w.nav.count(),6)
        self.assertEqual(self.w.stack.count(),6)
        self.assertEqual(self.w.stack.widget(5).count(),4)
    def test_reference_tabs_and_profile_sync(self):
        self.w.tabs.setCurrentIndex(3)
        self.assertEqual(self.w.stack.currentIndex(),3)
        self.w.profiles.setCurrentRow(1)
        self.assertEqual(self.w.slot.currentData(),1)
        self.assertFalse(self.w.apply_button.isEnabled())
    def test_test_shortcut_routes_to_tester(self):
        self.w.show_test()
        self.assertEqual(self.w.stack.currentIndex(),5)
        self.assertEqual(self.w.service.currentIndex(),2)

    def test_macro_draft_cannot_be_silently_saved(self):
        from flydigi.macro_ui import MacroBuilder
        b=self.w.findChild(MacroBuilder);b.table.cellWidget(1,0).setValue(500)
        with self.assertRaises(ValueError):self.w.collect()
        self.w.discard();self.assertEqual(self.w.collect(),{});self.assertFalse(b.dirty)
    def test_profile_mismatch_blocks_editor_and_restores(self):
        self.w.slot.setCurrentIndex(1);self.assertFalse(self.w.stack.isEnabled())
        self.w.slot.setCurrentIndex(0);self.assertTrue(self.w.stack.isEnabled())
        self.assertEqual(self.w.collect(),{})
    def test_busy_locks_ram_and_artwork(self):
        self.w.set_busy(True)
        for control in (self.w.ram,self.w.pad,self.w.profiles,self.w.tabs):self.assertFalse(control.isEnabled())
    def test_pad_selects_mapping_without_edit(self):
        self.w.select_control(18)
        self.assertEqual(self.w.nav.currentRow(),1);self.assertEqual(self.w.pad.selected,18)
        self.assertEqual(self.w.collect(),{})
    def test_curve_drag_updates_only_curve_editor(self):
        from flydigi.curve_view import ResponseCurve
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt,QPointF
        self.w.nav.setCurrentRow(2);self.app.processEvents()
        curve=next(c for c in self.w.findChildren(ResponseCurve) if c.controls is self.w.fields['left_stick'])
        start=curve.pos(curve.points()[1]).toPoint();end=curve.pos((32,80)).toPoint()
        QTest.mousePress(curve,Qt.LeftButton,pos=start);QTest.mouseMove(curve,end);QTest.mouseRelease(curve,Qt.LeftButton,pos=end)
        changes=self.w.collect();self.assertEqual(set(changes),{'left_stick'})
        self.assertEqual(changes['left_stick'][0],3)
        self.assertAlmostEqual(changes['left_stick'][2],32,delta=1)
        self.assertAlmostEqual(changes['left_stick'][3],80,delta=1)
        self.assertAlmostEqual(curve.plot().width(),curve.plot().height())
