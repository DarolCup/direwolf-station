"""Single transaction entry point, shared by GUI and CLI."""
from contextlib import contextmanager
from pathlib import Path
import fcntl, hashlib, json, os, time
from .hidraw import Hidraw, find_dinput, DeviceNotFound
from .protocol import Session, ProtocolError
from .settings import validate_blob, diff, equivalent, EDITABLE

DATA = Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))/'direwolf-station'

@contextmanager
def connect():
    DATA.mkdir(parents=True,exist_ok=True)
    with (DATA/'device.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise ProtocolError('Геймпад занят другим экземпляром Direwolf Station.')
        try:
            dev=find_dinput(); link=Hidraw(dev); session_type=Session
        except DeviceNotFound:
            from .xinput import USBLink, XSession, find_xinput
            link=USBLink(find_xinput()); session_type=XSession
        with link:
            s=session_type(link); info=s.get_device_info()
            if info.device_id not in (95,97): raise ProtocolError('Запись разрешена только для Direwolf 3 (95/97).')
            yield s,info

def slot_check(slot):
    if type(slot) is not int or slot not in range(4): raise ValueError('Профиль: 0…3')

def read(slot=0):
    slot_check(slot)
    with connect() as (s,info): return info,validate_blob(s.read_config_blob(slot))

def backup(raw, info, slot):
    folder=DATA/'backups'; folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'{time.time_ns()}-slot{slot}.json'
    data={'format':'direwolf-station-1','device_id':info.device_id,'slot':slot,'sha256':hashlib.sha256(raw).hexdigest(),'blob':raw.hex()}
    with path.open('x') as f:
        json.dump(data,f,indent=2); f.flush(); os.fsync(f.fileno())
    return path

def load_backup(path, device_id):
    d=json.loads(Path(path).read_text())
    raw=bytes.fromhex(d['blob'])
    if d.get('format')!='direwolf-station-1' or d.get('device_id')!=device_id or hashlib.sha256(raw).hexdigest()!=d.get('sha256'):
        raise ValueError('Резервная копия повреждена или создана для другой модели.')
    return validate_blob(raw)

def apply(expected, proposed, slot=0, persist=True):
    slot_check(slot); validate_blob(expected); validate_blob(proposed)
    changed=diff(expected,proposed)
    if not set(changed)<=EDITABLE: raise ValueError('Изменение защищённых/неизвестных полей запрещено.')
    if not changed: return None,validate_blob(expected)
    with connect() as (s,info):
        current=s.read_config_blob(slot)
        if current!=expected: raise ProtocolError('Профиль изменился после чтения. Загрузите его заново.')
        path=backup(current,info,slot)
        try:
            # Require successful version read BEFORE any write. Never guess a save id.
            rid=s.get_random_id(slot) if persist else None
            if persist and rid is None: raise ProtocolError('Нет ответа с версией профиля; запись отменена.')
            s.write_config_blob(proposed,slot)
            check=s.read_config_blob(slot)
            if not equivalent(proposed,check): raise ProtocolError('Проверка RAM не совпала; сохранение отменено.')
            if persist:
                if not s.save(rid): raise ProtocolError('Нет подтверждения сохранения. Состояние неизвестно; перечитайте профиль.')
                check=s.read_config_blob(slot)
                if not equivalent(proposed,check): raise ProtocolError('Проверка сохранённого профиля не совпала.')
            return path,validate_blob(check)
        except Exception as exc:
            raise ProtocolError(f'{exc}\nРезервная копия: {path}\nАвтоматическая повторная запись не выполнялась.') from exc

def restore_patch(current, saved):
    # Copy only known editable regions; keep device-specific/version/reserved fields.
    raw=bytearray(current)
    for i in EDITABLE: raw[i]=saved[i]
    return bytes(raw)
