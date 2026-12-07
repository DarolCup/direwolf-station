"""Classic Flydigi XUSB transport. No reset, configuration change or module unload.

Uses libusb auto-detach for interface 0 only, and releases/reattaches xpad in
finally. Based on documented classic framing, cross-checked with flydigictl,
flydigi-space-station-mac and flugdiggi. Firmware operations are not exposed.
"""
from dataclasses import dataclass
from pathlib import Path
import ctypes as ct
import ctypes.util
import os,time
from .hidraw import DeviceNotFound
from .protocol import Session,DeviceInfo,ProtocolError
from .settings import validate_blob

@dataclass
class Candidate:
    sysfs: Path
    node: str
    product: str
    driver: str


def candidates(root=Path('/sys/bus/usb/devices')):
    found=[]
    for p in sorted(root.iterdir()):
        try:
            if (p/'idVendor').read_text().strip()!='045e' or (p/'idProduct').read_text().strip()!='028e':continue
            product=(p/'product').read_text().strip()
            if 'flydigi' not in product.lower() or 'direwolf 3' not in product.lower():continue
            if (p/'bConfigurationValue').read_text().strip()!='1':continue
            iface=p/(p.name+':1.0')
            eps={(e/'bEndpointAddress').read_text().strip():(e/'bmAttributes').read_text().strip() for e in iface.glob('ep_*')}
            if eps.get('81')!='03' or eps.get('05')!='03':continue
            driver=(iface/'driver').resolve().name if (iface/'driver').exists() else ''
            node=f'/dev/bus/usb/{int((p/"busnum").read_text()):03}/{int((p/"devnum").read_text()):03}'
            found.append(Candidate(p,node,product,driver))
        except (OSError,ValueError):continue
    return found


def find_xinput():
    found=candidates()
    if not found:raise DeviceNotFound('Direwolf 3 не найден в USB DInput или XInput. Подключи геймпад по проводу.')
    if len(found)>1:raise DeviceNotFound('Подключено несколько Direwolf 3. Оставь один для настройки.')
    return found[0]


def command(cmd,*args):
    if len(args)>12:raise ValueError('XInput packet overflow')
    p=bytearray(15);p[:2]=bytes([0xa5,cmd]);p[2:2+len(args)]=bytes(args);p[14]=sum(p[:14])&255
    return bytes(p)


def allowed_packet(p):
    if len(p)!=15 or p[0]!=0xa5 or p[14]!=(sum(p[:14])&255):return False
    cmd=p[1]
    if cmd in (0x10,0x20):return not any(p[2:14])
    if cmd==0x21:return p[2]<4 and not any(p[3:14])
    if cmd==0x25:return p[2]==84 and p[3]==0xa0 and p[4]<4 and not any(p[5:14])
    if cmd==0x24:return p[12]==0xa0 and p[13]<84
    if cmd==0x50:
        if p[2]==2:return p[3]<4 and not any(p[4:14])
        if p[2]==3:return not any(p[5:14])
    return False


class Descriptor(ct.Structure):
    _fields_=[('length',ct.c_uint8),('kind',ct.c_uint8),('usb',ct.c_uint16),('cls',ct.c_uint8),('sub',ct.c_uint8),('proto',ct.c_uint8),('maxpacket',ct.c_uint8),('vid',ct.c_uint16),('pid',ct.c_uint16),('version',ct.c_uint16),('manufacturer',ct.c_uint8),('product',ct.c_uint8),('serial',ct.c_uint8),('configs',ct.c_uint8)]


def library():
    name=ct.util.find_library('usb-1.0')
    if not name:raise OSError('Нужна библиотека libusb-1.0 (пакет libusb).')
    lib=ct.CDLL(name);ptr=ct.c_void_p
    signatures={
      'init':([ct.POINTER(ptr)],ct.c_int),'exit':([ptr],None),
      'wrap_sys_device':([ptr,ct.c_ssize_t,ct.POINTER(ptr)],ct.c_int),
      'close':([ptr],None),'get_device':([ptr],ptr),
      'get_device_descriptor':([ptr,ct.POINTER(Descriptor)],ct.c_int),
      'get_string_descriptor_ascii':([ptr,ct.c_uint8,ct.c_void_p,ct.c_int],ct.c_int),
      'kernel_driver_active':([ptr,ct.c_int],ct.c_int),
      'set_auto_detach_kernel_driver':([ptr,ct.c_int],ct.c_int),
      'claim_interface':([ptr,ct.c_int],ct.c_int),'release_interface':([ptr,ct.c_int],ct.c_int),
      'attach_kernel_driver':([ptr,ct.c_int],ct.c_int),
      'interrupt_transfer':([ptr,ct.c_ubyte,ct.c_void_p,ct.c_int,ct.POINTER(ct.c_int),ct.c_uint],ct.c_int),
      'error_name':([ct.c_int],ct.c_char_p),
    }
    for name,(args,result) in signatures.items():
        fn=getattr(lib,'libusb_'+name);fn.argtypes=args;fn.restype=result
    return lib

class USBLink:
    def __init__(self,device):
        self.device=device;self.lib=library();self.ctx=ct.c_void_p();self.handle=ct.c_void_p();self.fd=None;self.claimed=False;self.was_active=False
        try:
            # Refuse unknown drivers and already detached devices (another configurator may own it).
            current=(device.sysfs/(device.sysfs.name+':1.0')/'driver')
            if not current.exists() or current.resolve().name!='xpad':
                raise ProtocolError('USB-интерфейс не принадлежит xpad. Закрой другие конфигураторы или переподключи геймпад.')
            self.check(self.lib.libusb_init(ct.byref(self.ctx)),'libusb init')
            try:self.fd=os.open(device.node,os.O_RDWR|os.O_CLOEXEC)
            except PermissionError as e:raise PermissionError('Нет доступа к USB XInput. Выполни setup-udev.sh из папки проекта и переподключи геймпад.') from e
            self.check(self.lib.libusb_wrap_sys_device(self.ctx,self.fd,ct.byref(self.handle)),'open USB')
            desc=Descriptor();self.check(self.lib.libusb_get_device_descriptor(self.lib.libusb_get_device(self.handle),ct.byref(desc)),'USB identity')
            buf=ct.create_string_buffer(256);n=self.lib.libusb_get_string_descriptor_ascii(self.handle,desc.product,buf,256);self.check(n,'USB product')
            product=buf.raw[:n].decode('utf-8',errors='replace')
            if (desc.vid,desc.pid)!=(0x045e,0x028e) or product!=device.product:
                raise ProtocolError('USB-устройство изменилось; операция отменена.')
            active=self.lib.libusb_kernel_driver_active(self.handle,0);self.check(active,'driver status')
            if active!=1:raise ProtocolError('xpad не активен; захват отменён.')
            self.was_active=True
            self.check(self.lib.libusb_set_auto_detach_kernel_driver(self.handle,1),'auto-detach')
            self.check(self.lib.libusb_claim_interface(self.handle,0),'claim interface 0');self.claimed=True
        except BaseException:
            self.close();raise
    def check(self,code,action):
        if code<0:raise OSError(f'{action}: {self.lib.libusb_error_name(code).decode()}')
    def write_report(self,packet):
        if not allowed_packet(packet):raise ValueError('XInput command blocked by configuration allowlist')
        buf=ct.create_string_buffer(packet);n=ct.c_int()
        self.check(self.lib.libusb_interrupt_transfer(self.handle,0x05,buf,len(packet),ct.byref(n),750),'USB write')
        if n.value!=len(packet):raise OSError('Short XInput write')
    def read_report(self,timeout=1.0):
        buf=ct.create_string_buffer(64);n=ct.c_int()
        code=self.lib.libusb_interrupt_transfer(self.handle,0x81,buf,64,ct.byref(n),max(1,int(timeout*1000)))
        if code==-7:return None
        self.check(code,'USB read');return buf.raw[:n.value]
    def drain(self):
        deadline=time.monotonic()+0.05
        while time.monotonic()<deadline:
            if self.read_report(0.005) is None:break
    def close(self):
        problem=None
        if self.handle:
            if self.claimed:
                code=self.lib.libusb_release_interface(self.handle,0);self.claimed=False
                if code<0 and code!=-4:problem=f'USB release: {code}'
            # libusb auto-attach is expected; explicitly check and repair a failed auto-attach.
            if self.was_active:
                active=self.lib.libusb_kernel_driver_active(self.handle,0)
                if active==0:
                    code=self.lib.libusb_attach_kernel_driver(self.handle,0)
                    if code<0 and code!=-4:problem=f'Не удалось вернуть xpad ({code}). Переподключи USB-кабель.'
                elif active<0 and active!=-4:problem=f'Не удалось проверить возврат xpad ({active}).'
            self.lib.libusb_close(self.handle);self.handle=ct.c_void_p()
        if self.fd is not None:os.close(self.fd);self.fd=None
        if self.ctx:self.lib.libusb_exit(self.ctx);self.ctx=ct.c_void_p()
        if problem:raise OSError(problem)
    def __enter__(self):return self
    def __exit__(self,*args):self.close()


def reply(r,cmd,minlen=17):return len(r)>=minlen and r[14] in (0xa5,0x5a) and r[15]==cmd

class XSession(Session):
    def get_device_info(self,timeout=2.0):
        r=self.request(command(0x10),lambda r:reply(r,0x10,27),timeout)
        if r is None:raise ProtocolError('Нет XInput device-info ответа.')
        lo,hi=r[21:23]
        info=DeviceInfo(r[16],bytes(r[17:21]),f'{hi>>4}.{hi&15}.{lo>>4}.{lo&15}',(lo,hi),r[23],r[24],r[25],r[26])
        info.mode='XInput';return info
    def active_slot(self):
        for attempt in range(4):
            r=self.request(command(0x20),lambda r:reply(r,0x20) and r[16]<4,1.0)
            if r is not None:return r[16]
            # After a full write the fp3 may ignore its first status request.
            # Retry a read-only query; never resend a configuration transaction.
            time.sleep(0.15)
        raise ProtocolError('Не удалось определить текущий профиль XInput. Запись запрещена.')
    def require_active(self,slot):
        if slot not in range(4):raise ValueError('Slot 0…3')
        active=self.active_slot()
        if active!=slot:raise ProtocolError(f'В XInput безопасно редактируется только активный профиль {active+1}. Выбери его в программе.')
    def read_config_blob(self,slot=0,timeout=5.0):
        self.require_active(slot);self.link.drain();self.link.write_report(command(0x21,slot));parts={};deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            r=self.link.read_report(min(0.35,max(0.001,deadline-time.monotonic())))
            if r is None or not reply(r,0x22,27):continue
            i=r[16]
            if i>=84:raise ProtocolError('Unexpected XInput parcel index')
            data=bytes(r[17:27])
            if i in parts and parts[i]!=data:raise ProtocolError('Conflicting XInput parcels')
            parts[i]=data
            if len(parts)==84:
                raw=b''.join(parts[i] for i in range(84));validate_blob(raw);return raw
        raise ProtocolError(f'Неполный XInput профиль: {len(parts)}/84 пакетов; запись запрещена.')
    def write_config_blob(self,blob,slot=0,retries=1,timeout=1.0):
        validate_blob(blob);self.require_active(slot)
        packets=[command(0x25,84,0xa0,slot)]+[command(0x24,*blob[i*10:(i+1)*10],0xa0,i) for i in range(84)]
        for i,p in enumerate(packets):
            self.link.drain();self.link.write_report(p)
            pred=(lambda r:reply(r,0x23) or reply(r,0x25)) if i==0 else (lambda r:reply(r,0x24) and r[16]==i)
            if self._read_matching(pred,timeout) is None:raise ProtocolError(f'Нет XInput ACK пакета {i}/84. Автоповтор отключён.')
    def get_random_id(self,slot=0,timeout=2.0):
        r=self.request(command(0x50,2,slot),lambda r:reply(r,0x50,20) and r[16]==2 and r[19]==slot,timeout)
        return None if r is None else (r[17]<<8)|r[18]
    def save(self,random_id,timeout=3.0):
        value=(random_id+1)&65535
        r=self.request(command(0x50,3,value>>8,value&255),lambda r:reply(r,0x50,18) and r[16]==3,timeout)
        if r is None or r[17]!=1:return False
        # Vendor firmware may commit after acknowledging. Keep xpad detached until settled.
        time.sleep(8)
        return True
    def enter_xinput(self):raise ProtocolError('Устройство уже в XInput.')
