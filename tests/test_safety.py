import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch as mock, MagicMock
from flydigi.settings import *
from flydigi import controller as C
from flydigi.protocol import Session,ProtocolError,save_to_flash
from flydigi.hidraw import Hidraw

RAW=(Path(__file__).parent/'fixtures/direwolf3_slot0_840.bin').read_bytes()
class SettingsTests(unittest.TestCase):
    def test_roundtrip(self):self.assertEqual(patch(validate_blob(RAW),{}).to_bytes(),RAW)
    def test_changes_isolated(self):
        edited=patch(validate_blob(RAW),{'keys':{'18':[4,0,0]}}).to_bytes()
        self.assertEqual(diff(RAW,edited),[67]);self.assertEqual(edited[67],4)
    def test_bad_size_version(self):
        for b in (RAW[:-10],bytes(840),b'\x02'+RAW[1:]):
            with self.assertRaises(ValueError):validate_blob(b)
    def test_ranges(self):
        for change in ({'keys':{'20':[4,0,0]}},{'keys':{'18':[4,1,-1]}},{'left_stick':[0,120,0,0,127,127,100]},{'title':'😀'*6},{'vibration':[0,0,0,255,101,0,0,255,100]},{'unknown':0}):
            with self.assertRaises(ValueError):patch(validate_blob(RAW),change)
    def test_fields_preserve_unknowns(self):
        for name,val,lo,hi in [('left_stick',[3,5,63,64,127,127,125],109,116),('left_trigger',[0,10,0,0,255,255,240],123,130),('motion',[2,12,1,8,20,20,0,255],137,145),('vibration',[0,0,60,255,45,0,80,255,45],145,154),('title','Тест',770,790)]:
            b=patch(validate_blob(RAW),{name:val}).to_bytes()
            self.assertTrue(set(diff(RAW,b))<=set(range(lo,hi)))
    def test_macros_roundtrip(self):
        macro={'key':18,'mode':1,'actions':[[0,4,1],[100,4,0]]}
        b=patch(validate_blob(RAW),{'macros':[macro]})
        self.assertEqual(b.entry(18)[0],32);m=b.macros()[0]
        self.assertEqual([(a.duration_ms,a.key,a.event) for a in m.actions],[(0,4,1),(100,4,0)])
        self.assertEqual(m.key,18)
    def test_macro_limits(self):
        for actions in ([[0,4,1]],[[1,4,1],[100,4,0]],[[0,4,1],[100,4,0]]*70,[[655350,4,1],[10,4,0]]):
            with self.assertRaises(ValueError):patch(validate_blob(RAW),{'macros':[{'key':18,'mode':1,'actions':actions}]})
    def test_title_unicode(self):
        b=patch(validate_blob(RAW),{'title':'😀'*5});self.assertEqual(b.title,'😀'*5)
    def test_save_id_wrap(self):
        link=MagicMock();s=Session(link);s._read_matching=lambda *x:bytes([4,0,0,80,3,1])
        self.assertTrue(s.save(65535));self.assertEqual(link.write_report.call_args.args[0],save_to_flash(0))
    def test_command_firewall(self):
        link=Hidraw.__new__(Hidraw);link.report_length=64;link.fd=-1
        for command in (bytes([5,0xf5]),bytes([5,0x50,5]),bytes([5,0xa0]),bytes([0,0xeb])):
            with mock('os.write') as write:
                with self.assertRaises(ValueError):link.write_report(command)
                write.assert_not_called()

class Transactions(unittest.TestCase):
    def setup_session(self,reads):
        self.s=MagicMock();self.s.read_config_blob.side_effect=reads;self.s.get_random_id.return_value=65535;self.s.save.return_value=True
        self.info=MagicMock(device_id=95)
        cm=MagicMock();cm.__enter__.return_value=(self.s,self.info)
        return mock.object(C,'connect',return_value=cm)
    def changed(self):return patch(validate_blob(RAW),{'keys':{'18':[4,0,0]}}).to_bytes()
    def test_stale_snapshot_no_write(self):
        with self.setup_session([self.changed()]):
            with self.assertRaises(ProtocolError):C.apply(RAW,self.changed())
            self.s.write_config_blob.assert_not_called()
    def test_unknown_byte_no_connect(self):
        b=bytearray(RAW);b[800]^=1
        with mock.object(C,'connect') as con:
            with self.assertRaises(ValueError):C.apply(RAW,bytes(b))
            con.assert_not_called()
    def test_missing_random_id_no_write(self):
        with self.setup_session([RAW]),mock.object(C,'backup',return_value=Path('backup')):
            self.s.get_random_id.return_value=None
            with self.assertRaises(ProtocolError):C.apply(RAW,self.changed())
            self.s.write_config_blob.assert_not_called()
    def test_bad_readback_no_save(self):
        with self.setup_session([RAW,RAW]),mock.object(C,'backup',return_value=Path('backup')):
            with self.assertRaises(ProtocolError):C.apply(RAW,self.changed())
            self.s.save.assert_not_called()
    def test_ack_failure_no_save(self):
        with self.setup_session([RAW]),mock.object(C,'backup',return_value=Path('backup')):
            self.s.write_config_blob.side_effect=ProtocolError('ack missing')
            with self.assertRaises(ProtocolError):C.apply(RAW,self.changed())
            self.s.save.assert_not_called()
    def test_success_and_backup(self):
        new=self.changed()
        with self.setup_session([RAW,new,new]),mock.object(C,'backup',return_value=Path('backup')) as backup:
            path,cfg=C.apply(RAW,new)
            backup.assert_called_once_with(RAW,self.info,0);self.s.save.assert_called_once_with(65535);self.assertEqual(cfg.to_bytes(),new)
    def test_ram_never_saves(self):
        new=self.changed()
        with self.setup_session([RAW,new]),mock.object(C,'backup',return_value=Path('backup')):
            C.apply(RAW,new,persist=False);self.s.save.assert_not_called();self.s.get_random_id.assert_not_called()
    def test_backup_integrity(self):
        with tempfile.TemporaryDirectory() as d,mock.object(C,'DATA',Path(d)):
            info=MagicMock(device_id=95);path=C.backup(RAW,info,0)
            self.assertEqual(C.load_backup(path,95).to_bytes(),RAW)
            with self.assertRaises(ValueError):C.load_backup(path,97)
            data=json.loads(path.read_text());data['blob']='00'+data['blob'][2:];path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):C.load_backup(path,95)
if __name__=='__main__':unittest.main()
