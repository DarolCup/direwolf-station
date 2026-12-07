"""Conservative, byte-preserving editors for the measured fp3 v3.1 profile."""
from .blob import GamepadConfig, ConfigError, Macro, MacroAction

BUTTONS = {0:'↑',1:'→',2:'↓',3:'←',4:'A',5:'B',6:'Select',7:'X',8:'Y',9:'Start',10:'LB',11:'RB',12:'LT',13:'RT',14:'L3',15:'R3',18:'M1',19:'M2'}
TARGETS = {255:'Как на кнопке', **BUTTONS, 32:'Макрос'}
# Every editable byte is explicitly allowlisted. Firmware commands are not used.
EDITABLE = frozenset([*(13+k*3+j for k in BUTTONS for j in range(3)), *range(109,154), *range(230,768), *range(770,790)])

def validate_blob(raw):
    if len(raw) != 840 or raw[:3] != bytes([1,3,84]):
        raise ConfigError('Поддерживается только профиль Direwolf 3: 840 байт, версия 3.1, 84 пакета.')
    return GamepadConfig(raw)

def integer(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ConfigError(f'Число должно быть в диапазоне {lo}…{hi}')
    return value

def patch(cfg, changes):
    """Apply structured changes; untouched fields, including unknown bytes, stay intact."""
    out = validate_blob(cfg.to_bytes())
    for key, value in changes.items():
        if key == 'title':
            if not isinstance(value,str) or len(value.encode('utf-16-le')) > 20:
                raise ConfigError('Имя профиля: не более 10 символов UTF-16.')
            out.title = value
        elif key == 'keys':
            for source, entry in value.items():
                source = int(source)
                if source not in BUTTONS or len(entry)!=3 or entry[0] not in TARGETS:
                    raise ConfigError('Недопустимая кнопка или назначение.')
                target, mode, freq = entry
                integer(mode,0,2); integer(freq,0,255)
                if bool(mode) != bool(freq) or (freq and target not in BUTTONS):
                    raise ConfigError('Turbo требует обычную кнопку, режим 1/2 и частоту 1…255.')
                out.set_mapping(source,target,turbo_enable=mode,turbo_freq=freq)
        elif key in ('left_stick','right_stick','left_trigger','right_trigger'):
            if len(value)!=7: raise ConfigError('Кривая должна содержать 7 параметров.')
            stick='stick' in key
            for v in value: integer(v,0,127 if stick else 255)
            integer(value[0],0,3 if stick else 0)
            if value[1]>=value[6] or value[2]>value[4] or value[3]>value[5]:
                raise ConfigError('Начало диапазона должно быть меньше конца; точки кривой должны возрастать.')
            off={'left_stick':109,'right_stick':116,'left_trigger':123,'right_trigger':130}[key]
            out.raw[off:off+7]=bytes(value)
        elif key=='motion':
            if len(value)!=8: raise ConfigError('Нужно 8 параметров гироскопа.')
            for v in value: integer(v,0,255)
            if value[0] not in (0,1,2) or value[2] not in (0,1) or value[6] not in (0,1):
                raise ConfigError('Неподдерживаемый режим гироскопа.')
            if any(value[i] not in (*BUTTONS,255) for i in (1,7)):
                raise ConfigError('Недопустимая кнопка включения гироскопа.')
            for i in (3,4,5):integer(value[i],0,100)
            out.raw[137:145]=bytes(value)
        elif key=='vibration':
            if len(value)!=9: raise ConfigError('Нужно 9 параметров вибрации.')
            for v in value: integer(v,0,255)
            if any(value[i] not in (0,255) for i in (0,1,5)) or value[2]>value[3] or value[6]>value[7]:
                raise ConfigError('Недопустимый диапазон вибрации.')
            integer(value[4],0,100); integer(value[8],0,100)
            out.raw[145:154]=bytes(value)
        elif key=='macros':
            if not isinstance(value,list) or len(value)>5: raise ConfigError('Не более 5 макросов.')
            macros=[]; used=set(); total=6
            for m in value:
                k=m['key']; mode=m['mode']
                if k not in BUTTONS or k in used: raise ConfigError('Кнопки макросов должны быть уникальны.')
                used.add(k); integer(mode,1,3)
                actions=[]; ticks=0; held=set()
                for a in m['actions']:
                    delay,button,event=a
                    integer(delay,0,655350)
                    if delay%10 or button not in BUTTONS or event not in (0,1):
                        raise ConfigError('Шаг: задержка кратна 10 мс, обычная кнопка, событие 0/1.')
                    ticks+=delay//10
                    if ticks>65535: raise ConfigError('Макрос слишком длинный.')
                    if event==1: held.add(button)
                    else: held.discard(button)
                    actions.append(MacroAction(delay,button,event))
                if held or not actions: raise ConfigError('Макрос должен завершаться отпусканием всех кнопок.')
                total+=4+4*len(actions)
                macros.append(Macro(k,mode,actions))
            if total>538: raise ConfigError('Макросы не помещаются в память профиля (538 байт).')
            out.encode_macros(macros)
            # Unbind deleted macros, bind the ones explicitly edited.
            for k in BUTTONS:
                if out.entry(k)[0]==32 and k not in used: out.reset_key(k)
            for k in used: out.set_mapping(k,32)
        else: raise ConfigError(f'Неизвестный параметр: {key}')
    for k in BUTTONS:
        if out.entry(k)[0]==32 and k not in {m.key for m in out.macros()}:
            raise ConfigError(f'Для {BUTTONS[k]} не задан макрос.')
    return out

def diff(a,b):
    if len(a)!=len(b): raise ConfigError('Размер профиля изменился.')
    return [i for i,(x,y) in enumerate(zip(a,b)) if x!=y]

def equivalent(a,b):
    return len(a)==len(b) and all(x==y for i,(x,y) in enumerate(zip(a,b)) if i not in (225,226))
