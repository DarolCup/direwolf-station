import ctypes as ct
import tempfile,unittest
from pathlib import Path
from unittest.mock import MagicMock
from flydigi.xinput import command,allowed_packet,reply,XSession,USBLink,candidates
from flydigi.protocol import ProtocolError
RAW=(Path(__file__).parent/'fixtures/direwolf3_slot0_840.bin').read_bytes()

def packet(cmd,index=0,data=b''):
    r=bytearray(32);r[14]=0xa5;r[15]=cmd;r[16]=index;r[17:17+len(data)]=data;return bytes(r)

class Link:
    def __init__(self):self.queue=[];self.sent=[];self.bad_ack=False;self.omit=False;self.active=0
    def drain(self):self.queue=[]
    def write_report(self,p):
        self.sent.append(p)
        if p[1]==0x20:self.queue=[packet(0x20,self.active)]
        elif p[1]==0x21:self.queue=[packet(0x22,i,RAW[i*10:(i+1)*10]) for i in range(83 if self.omit else 84)]
        elif p[1]==0x25:self.queue=[packet(0x25)]
        elif p[1]==0x24:self.queue=[packet(0x24,p[13]+(2 if self.bad_ack else 1))]
        elif p[1]==0x50 and p[2]==2:self.queue=[packet(0x50,2,bytes([0x12,0x34,p[3]]))]
    def read_report(self,timeout):return self.queue.pop(0) if self.queue else None

class ProtocolTests(unittest.TestCase):
    def test_exact_framing(self):
        self.assertEqual(command(0x10),bytes([0xa5,0x10]+[0]*12+[0xb5]))
        self.assertEqual(command(0x50,2,0)[14],0xf7)
    def test_allowlist(self):
        for p in (command(0x10),command(0x21,0),command(0x25,84,160,0),command(0x24,*range(10),160,83),command(0x50,2,0),command(0x50,3,1,2)):
            self.assertTrue(allowed_packet(p))
        for p in (command(0xf5),command(0xd0),command(0x50,5,0),command(0x21,4),command(0x25,79,160,0),command(0x24,*range(10),160,84),b'\0'*15):
            self.assertFalse(allowed_packet(p))
    def test_ignore_gameplay_reports(self):
        self.assertFalse(reply(bytes(32),0));self.assertFalse(reply(b'\xa5\x10',0x10));self.assertTrue(reply(packet(0x10),0x10))
    def test_read_exact_profile(self):self.assertEqual(XSession(Link()).read_config_blob(0),RAW)
    def test_incomplete_profile(self):
        link=Link();link.omit=True
        with self.assertRaises(ProtocolError):XSession(link).read_config_blob(0,timeout=0.01)
    def test_refuse_inactive_slot(self):
        link=Link();link.active=1
        with self.assertRaises(ProtocolError):XSession(link).write_config_blob(RAW,0)
        self.assertEqual([p[1] for p in link.sent],[0x20])
    def test_write_exact_acks(self):
        link=Link();XSession(link).write_config_blob(RAW)
        self.assertEqual(len([p for p in link.sent if p[1]==0x24]),84)
        self.assertTrue(all(allowed_packet(p) for p in link.sent))
    def test_later_ack_rejected_without_retry(self):
        link=Link();link.bad_ack=True
        with self.assertRaises(ProtocolError):XSession(link).write_config_blob(RAW,timeout=0.01)
        self.assertEqual(len([p for p in link.sent if p[1]==0x24]),1)
    def test_random_id(self):self.assertEqual(XSession(Link()).get_random_id(0),0x1234)
    def test_driver_cleanup_even_on_error(self):
        link=USBLink.__new__(USBLink);link.lib=MagicMock();link.handle=ct.c_void_p(1);link.ctx=ct.c_void_p(2);link.fd=None;link.claimed=True;link.was_active=True
        link.lib.libusb_release_interface.return_value=0;link.lib.libusb_kernel_driver_active.return_value=0;link.lib.libusb_attach_kernel_driver.return_value=0
        with self.assertRaises(RuntimeError):
            with link:raise RuntimeError('read failed')
        link.lib.libusb_release_interface.assert_called_once();link.lib.libusb_attach_kernel_driver.assert_called_once();link.lib.libusb_close.assert_called_once();link.lib.libusb_exit.assert_called_once()
        link.close();link.lib.libusb_close.assert_called_once()
    def test_driver_restore_failure_not_silent(self):
        link=USBLink.__new__(USBLink);link.lib=MagicMock();link.handle=ct.c_void_p(1);link.ctx=ct.c_void_p(2);link.fd=None;link.claimed=True;link.was_active=True
        link.lib.libusb_release_interface.return_value=0;link.lib.libusb_kernel_driver_active.return_value=0;link.lib.libusb_attach_kernel_driver.return_value=-1
        with self.assertRaises(OSError):link.close()
        link.lib.libusb_close.assert_called_once()
    def test_real_xbox_excluded(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'1-2';p.mkdir()
            for k,v in {'idVendor':'045e','idProduct':'028e','product':'Xbox 360 Controller'}.items():(p/k).write_text(v)
            self.assertEqual(candidates(root),[])
