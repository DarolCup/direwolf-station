"""Native Qt/Wayland desktop UI; USB operations run outside the GUI thread."""
import json, os, struct, sys
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QListWidget,QStackedWidget,QComboBox,QSpinBox,QLineEdit,QFormLayout,QGroupBox,QScrollArea,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QFileDialog,QPlainTextEdit,QCheckBox,QTabWidget)
from . import controller as C
from .settings import BUTTONS,TARGETS,patch,diff

STYLE='''
QWidget { background:#10141d; color:#e4e9f2; font-family:"Noto Sans"; font-size:13px; }
QMainWindow { background:#10141d; } QLabel { background:transparent; } QLabel#title { font-size:29px; font-weight:700; }
QLabel#muted { color:#91a0b7; } QLabel#brand { color:#77dce8; font-size:19px; font-weight:800; }
QListWidget { background:#151c28; border:0; border-radius:12px; padding:8px; }
QListWidget::item { padding:17px 12px; border-radius:8px; margin:3px; }
QListWidget::item:selected { background:#254450; color:#89eef3; }
QGroupBox { background:#171e2b; border:1px solid #293447; border-radius:12px; margin-top:16px; padding:18px; }
QGroupBox::title { subcontrol-origin:margin; left:18px; color:#9cacc5; }
QPushButton { background:#273247; border:1px solid #3b4b64; border-radius:7px; padding:10px 16px; }
QPushButton:hover { background:#354760; } QPushButton:disabled { color:#627087; background:#1b2230; }
QPushButton#primary { background:#76dce7; color:#0d2229; border:0; font-weight:bold; }
QLineEdit,QSpinBox,QComboBox,QPlainTextEdit { background:#0f1520; border:1px solid #364359; border-radius:5px; padding:7px; }
QComboBox QAbstractItemView { background:#1c2635; selection-background-color:#34546a; }
QTableWidget { background:#161e2b; alternate-background-color:#1b2534; border:1px solid #2c394e; gridline-color:#2b384b; }
QHeaderView::section { background:#232f41; padding:9px; border:0; color:#aab8cf; }
QScrollArea { border:0; } QCheckBox { spacing:10px; }
'''

class Job(QThread):
    done=Signal(object); failed=Signal(str)
    def __init__(self,fn,parent): super().__init__(parent); self.fn=fn
    def run(self):
        try: self.done.emit(self.fn())
        except Exception as e: self.failed.emit(str(e))

class Pad(QWidget):
    def __init__(self): super().__init__(); self.setMinimumSize(420,265)
    def paintEvent(self,e):
        p=QPainter(self); p.setRenderHint(QPainter.Antialiasing); scale=min(self.width()/500,self.height()/290); p.translate((self.width()-500*scale)/2,(self.height()-290*scale)/2); p.scale(scale,scale)
        body=QPainterPath(); body.moveTo(115,50); body.cubicTo(160,20,340,20,385,50); body.cubicTo(420,80,480,250,425,260); body.cubicTo(390,267,345,195,330,190); body.lineTo(170,190); body.cubicTo(155,195,110,267,75,260); body.cubicTo(20,250,80,80,115,50)
        p.setPen(QPen(QColor('#465874'),2)); p.setBrush(QColor('#242f42')); p.drawPath(body)
        for x,y,r,label,color in [(145,100,32,'L3','#86dbe5'),(310,175,32,'R3','#86dbe5'),(363,125,14,'A','#80d7aa'),(391,97,14,'B','#ed929b'),(335,97,14,'X','#8fb5ff'),(363,69,14,'Y','#e4d28e'),(205,174,27,'✚','#d2dded')]:
            p.setBrush(QColor('#111925')); p.setPen(QPen(QColor(color),2)); p.drawEllipse(QRectF(x-r,y-r,2*r,2*r)); p.drawText(QRectF(x-r,y-r,2*r,2*r),Qt.AlignCenter,label)
        for x,label in [(123,'M1'),(345,'M2')]:
            p.setPen(QColor('#74dce7')); p.drawText(QRectF(x-25,225,50,25),Qt.AlignCenter,label)
        p.setPen(QColor('#9aabc1')); p.drawText(QRectF(180,88,120,25),Qt.AlignCenter,'−     ◇     +')
        p.drawText(QRectF(85,10,110,20),Qt.AlignCenter,'LT / LB'); p.drawText(QRectF(305,10,110,20),Qt.AlignCenter,'RT / RB')

class Curve(QWidget):
    def __init__(self,controls,scale): super().__init__(); self.controls=controls; self.scale=scale; self.setMinimumHeight(155)
    def paintEvent(self,e):
        p=QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r=self.rect().adjusted(20,15,-20,-20); p.setPen(QColor('#354258'))
        for i in range(5):
            x=r.left()+r.width()*i/4; y=r.top()+r.height()*i/4
            p.drawLine(int(x),r.top(),int(x),r.bottom()); p.drawLine(r.left(),int(y),r.right(),int(y))
        vals=[c.currentData() if isinstance(c,QComboBox) else c.value() for c in self.controls]
        pts=[(vals[1],0),(vals[2],vals[3]),(vals[4],vals[5]),(vals[6],self.scale)]
        path=QPainterPath()
        for i,(x,y) in enumerate(pts):
            px=r.left()+x/self.scale*r.width(); py=r.bottom()-y/self.scale*r.height()
            if i==0:path.moveTo(px,py)
            else:path.lineTo(px,py)
        p.setPen(QPen(QColor('#76dce7'),3)); p.drawPath(path)

def combo(items):
    w=QComboBox()
    for value,label in items.items():w.addItem(label,value)
    return w

def number(lo=0,hi=255):
    w=QSpinBox();w.setRange(lo,hi);return w

def label(text,muted=False):
    w=QLabel(text);w.setWordWrap(True)
    if muted:w.setObjectName('muted')
    return w

class Window(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('Direwolf Station');self.resize(1200,820)
        self.cfg=None;self.info=None;self.loaded_slot=None;self.job=None;self.fields={};self.initial={};self.jsfd=None
        root=QWidget();self.setCentralWidget(root);outer=QHBoxLayout(root);outer.setContentsMargins(20,20,20,20);outer.setSpacing(22)
        side=QVBoxLayout(); brand=label('◈  DIREWOLF\n     STATION');brand.setObjectName('brand');side.addWidget(brand)
        side.addWidget(label('LINUX · NATIVE HID',True));self.nav=QListWidget();self.nav.setFixedWidth(210)
        self.nav.addItems(['Обзор','Кнопки и Turbo','Стики','Триггеры','Гироскоп','Вибрация','Макросы','Тест геймпада','Копии и сведения']);side.addWidget(self.nav)
        side.addWidget(label('Direwolf 3 · USB\nDInput / XInput\nБез обновления прошивки',True));outer.addLayout(side)
        main=QVBoxLayout();outer.addLayout(main,1)
        head=QHBoxLayout();self.heading=label('Direwolf 3');self.heading.setObjectName('title');head.addWidget(self.heading);head.addStretch()
        self.slot=combo({i:f'Профиль {i+1}' for i in range(4)});head.addWidget(self.slot)
        self.read_button=QPushButton('Подключить / перечитать');self.read_button.clicked.connect(self.reload);head.addWidget(self.read_button);main.addLayout(head)
        self.status=label('Подключи геймпад по USB. Поддерживаются DInput и XInput.',True);main.addWidget(self.status)
        self.stack=QStackedWidget();main.addWidget(self.stack,1);self.nav.currentRowChanged.connect(self.navigate)
        self.overview();self.buttons_page();self.curve_page(True);self.curve_page(False);self.motion_page();self.vibration_page();self.macros_page();self.tester_page();self.backups_page()
        footer=QHBoxLayout();self.changes=label('Изменения применяются только кнопкой справа.',True);footer.addWidget(self.changes,1)
        self.ram=QCheckBox('Только RAM');self.ram.setToolTip('Не сохранять после отключения питания');footer.addWidget(self.ram)
        self.apply_button=QPushButton('Применить к геймпаду');self.apply_button.setObjectName('primary');self.apply_button.clicked.connect(self.apply_changes);footer.addWidget(self.apply_button);main.addLayout(footer)
        self.slot.currentIndexChanged.connect(self.slot_changed);self.nav.setCurrentRow(0);self.set_busy(False)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll_js);self.timer.start(30)
        QTimer.singleShot(100,self.auto_connect)
    def page(self,description):
        content=QWidget();layout=QVBoxLayout(content);layout.setSpacing(15);layout.addWidget(label(description,True))
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(content);self.stack.addWidget(scroll);return layout
    def group(self,layout,title):
        box=QGroupBox(title);form=QFormLayout(box);form.setSpacing(12);layout.addWidget(box);return form
    def overview(self):
        l=self.page('Настройка профиля в DInput или XInput. В XInput геймпад временно отключается от игры на время чтения/записи; после операции xpad возвращается автоматически.')
        l.addWidget(Pad());self.device_text=label('Устройство ещё не прочитано.');l.addWidget(self.device_text)
        f=self.group(l,'Профиль');self.title_edit=QLineEdit();self.title_edit.setMaxLength(10);f.addRow('Название',self.title_edit)
        l.addWidget(label('Доступно: M1/M2, назначения и Turbo, кривые стиков и триггеров, гироскоп, вибрация и макросы. Для игры можно вернуться в XInput сочетанием O + X.'))
        l.addWidget(label('В XInput редактируется только активный профиль. Не запускай обмен во время игры. Прошивка, облако и драйверная эмуляция клавиатуры/мыши не поддерживаются.',True));l.addStretch()
    def buttons_page(self):
        l=self.page('Кнопки Direwolf 3. Turbo: 1 — пока удерживаешь, 2 — переключатель. Частота — значение протокола, не измеренные Гц.')
        self.keys=QTableWidget(len(BUTTONS),4);self.keys.setHorizontalHeaderLabels(['Кнопка','Назначение','Turbo','Частота']);self.keys.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.keys.verticalHeader().hide();self.keys.setMinimumHeight(650);self.key_widgets={}
        for row,(k,name) in enumerate(BUTTONS.items()):
            item=QTableWidgetItem(name);item.setFlags(Qt.ItemIsEnabled);self.keys.setItem(row,0,item)
            widgets=[combo(TARGETS),combo({0:'Выключен',1:'При удержании',2:'Переключатель'}),number()]
            for col,w in enumerate(widgets,1):self.keys.setCellWidget(row,col,w)
            self.keys.setRowHeight(row,40);self.key_widgets[k]=widgets
        l.addWidget(self.keys)
    def curve_page(self,stick):
        l=self.page(('Стики: шкала 0…127. ' if stick else 'Триггеры: шкала 0…255. ')+'График показывает опорные точки, а не измеренный отклик. Неизменённые параметры сохраняются точно.')
        row=QHBoxLayout();l.addLayout(row)
        for side,caption in [('left','Левый'),('right','Правый')]:
            key=side+('_stick' if stick else '_trigger');box=QGroupBox(caption);v=QVBoxLayout(box);f=QFormLayout();controls=[]
            if stick:c=combo({0:'Стандартная',1:'Быстрая',2:'Медленная',3:'Своя'})
            else:c=combo({0:'Обычный триггер'})
            controls.append(c);f.addRow('Режим',c)
            for name in ['Мёртвая зона','Точка 1 · X','Точка 1 · Y','Точка 2 · X','Точка 2 · Y','Конец диапазона']:
                w=number(0,127 if stick else 255);controls.append(w);f.addRow(name,w)
            if stick:
                def preset(index,widgets=controls):
                    mode=widgets[0].currentData()
                    if mode==3:return
                    x,y={0:(63,63),1:(64,96),2:(64,32)}[mode]
                    for widget,value in zip(widgets[2:6],(x,y,127,127)):widget.setValue(value)
                c.activated.connect(preset)
            self.fields[key]=controls;curve=Curve(controls,127 if stick else 255);v.addWidget(curve);v.addLayout(f);row.addWidget(box)
            for w in controls:
                (w.currentIndexChanged if isinstance(w,QComboBox) else w.valueChanged).connect(curve.update)
        l.addStretch()
    def motion_page(self):
        l=self.page('Гироскоп обрабатывает сам геймпад: поворот → правый стик для прицеливания, наклон → левый стик для руля. Кнопка активации работает на геймпаде; приложение можно закрыть после сохранения.')
        row=QHBoxLayout()
        for title,mode in [('Выключить', 'off'),('Шутер · удерживать LT','fps'),('Гонки · переключать Y','racing')]:
            b=QPushButton(title);b.clicked.connect(lambda checked=False,mode=mode:self.gyro_preset(mode));row.addWidget(b)
        l.addLayout(row)
        l.addWidget(label('Быстрые настройки изменяют редактор. Для записи нажми «Применить». В режиме удержания движение действует, пока нажата выбранная кнопка; в режиме переключения повторное нажатие выключает гироскоп.',True))
        f=self.group(l,'Гироскоп');controls=[combo({0:'Выключен',1:'Левый стик',2:'Правый стик'}),combo({255:'Нет',**BUTTONS}),combo({0:'Переключение',1:'Удержание'}),number(),number(),number(),combo({0:'FPS',1:'Гонки'}),combo({255:'Нет',**BUTTONS})]
        for name,w in zip(['Назначение','Кнопка включения','Активация','Компенсация мёртвой зоны','Чувствительность X','Чувствительность Y','Режим','Вторая кнопка'],controls):f.addRow(name,w)
        self.fields['motion']=controls;l.addStretch()
    def vibration_page(self):
        l=self.page('Диапазоны моторов: 0…255; сила: 0…100. Изменения касаются сохранённых настроек, тестовая вибрация не запускается.')
        f=self.group(l,'Вибрация');controls=[]
        for name,kind in [('Общая вибрация','on'),('Левый мотор','on'),('Левый минимум','byte'),('Левый максимум','byte'),('Левая сила','percent'),('Правый мотор','on'),('Правый минимум','byte'),('Правый максимум','byte'),('Правая сила','percent')]:
            w=combo({0:'Включена',255:'Выключена'}) if kind=='on' else number(0,100 if kind=='percent' else 255);controls.append(w);f.addRow(name,w)
        self.fields['vibration']=controls;l.addStretch()
    def macros_page(self):
        l=self.page('До 5 встроенных макросов. Редактор JSON: key — кнопка запуска; mode: 1 однократно, 2 удержание, 3 переключатель. Шаг: [задержка мс, код кнопки, 1 нажать / 0 отпустить]. Задержка кратна 10 мс.')
        l.addWidget(label('Коды: '+', '.join(f'{v}={k}' for k,v in BUTTONS.items()),True))
        self.macro_edit=QPlainTextEdit();self.macro_edit.setMinimumHeight(320)
        from .macro_ui import MacroBuilder
        tabs=QTabWidget();tabs.addTab(MacroBuilder(self.macro_edit),'Конструктор');tabs.addTab(self.macro_edit,'JSON / весь список');l.addWidget(tabs)
        b=QPushButton('Добавить пример: M1 → A');b.clicked.connect(self.macro_example);l.addWidget(b)
        l.addWidget(label('Макросы редактируют весь список. Переполнение памяти, зажатые кнопки и неподдерживаемые события отклоняются. Неизменённые макросы не перекодируются.',True));l.addStretch()
    def macro_example(self):
        try:
            data=json.loads(self.macro_edit.toPlainText() or '[]')
            if any(m['key']==18 for m in data):raise ValueError('Макрос M1 уже существует.')
            data.append({'key':18,'mode':1,'actions':[[0,4,1],[100,4,0]]});self.macro_edit.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
        except Exception as e:self.error(str(e))
    def tester_page(self):
        l=self.page('Тест стандартного Linux joystick API. Чтение без захвата устройства и без команд геймпаду. M1/M2 могут отображаться как назначенные кнопки.')
        self.live=QPlainTextEdit();self.live.setReadOnly(True);l.addWidget(self.live)
        b=QPushButton('Найти геймпад для теста');b.clicked.connect(self.open_js);l.addWidget(b);l.addStretch()
    def backups_page(self):
        l=self.page('Перед каждой записью создаётся полная копия профиля. Импорт сначала загружает изменения в редактор; запись выполняется только через «Применить».')
        for title,handler in [('Экспортировать прочитанный профиль',self.export),('Импортировать настройки из копии',self.import_backup),('Открыть папку резервных копий',self.open_backups)]:
            b=QPushButton(title);b.clicked.connect(handler);l.addWidget(b)
        l.addWidget(label('Папка копий: '+str(C.DATA/'backups'),True))
        l.addWidget(label('Безопасность: только Direwolf 3 и профиль 3.1; проверка изменений; резервная копия; контроль RAM до сохранения; полное повторное чтение. Неизвестные байты, служебные поля и прошивка защищены.'))
        l.addWidget(label('Нет функций прошивки/DFU, смены драйверов, сброса устройства и произвольных HID-команд. LED/RGB и адаптивные триггеры других моделей не предлагаются как функции Direwolf 3.',True));l.addStretch()
    def navigate(self,row):self.stack.setCurrentIndex(row);self.heading.setText(self.nav.item(row).text() if row else 'Direwolf 3')
    def slot_changed(self):
        self.apply_button.setEnabled(False);self.status.setText('Выбран другой слот. Нажми «Подключить / перечитать». Чтение слота может менять текущий профиль устройства.')
    def set_busy(self,busy):
        self.read_button.setEnabled(not busy);self.slot.setEnabled(not busy);self.stack.setEnabled(not busy)
        self.apply_button.setEnabled(not busy and self.cfg is not None and self.loaded_slot==self.slot.currentData())
    def run_job(self,fn,callback):
        if self.job and self.job.isRunning():return
        self.set_busy(True);self.status.setText('Обмен данными с геймпадом…')
        self.job=Job(fn,self);self.job.done.connect(callback);self.job.failed.connect(self.error);self.job.finished.connect(lambda:self.set_busy(False));self.job.start()
    def gyro_preset(self,mode):
        controls=self.fields['motion']
        if mode=='off':self.set_value(controls[0],0);return
        vals=[2,12,1,8,25,20,0,255] if mode=='fps' else [1,8,0,8,25,20,1,255]
        for w,v in zip(controls,vals):self.set_value(w,v)
    def auto_connect(self):
        from .xinput import candidates
        if candidates():
            self.status.setText('Обнаружен XInput. Нажми «Подключить / перечитать»: во время обмена игра временно потеряет геймпад.')
        else:self.reload()
    def reload(self):
        if self.cfg:
            try:dirty=bool(self.collect())
            except Exception:dirty=True
            if dirty and QMessageBox.question(self,'Несохранённые изменения','Перечитать профиль и отбросить изменения?')!=QMessageBox.Yes:return
        slot=self.slot.currentData();self.run_job(lambda:C.read(slot),lambda result:self.loaded(result,slot))
    def loaded(self,result,slot):
        self.info,self.cfg=result;self.loaded_slot=slot;self.populate(self.cfg)
        self.device_text.setText(f'{self.info.model_name} · USB {self.info.mode} · прошивка {self.info.firmware}\nПрофиль {slot+1} · 840 байт · протокол 3.1 · батарея: код {self.info.battery} (не проценты)')
        self.status.setText(f'Профиль прочитан через {self.info.mode}. '+('xpad возвращён, геймпад доступен играм.' if self.info.mode=='XInput' else 'Можно редактировать настройки.'));self.changes.setText('На геймпад ничего не записано.')
    def populate(self,cfg):
        self.title_edit.setText(cfg.title);self.initial={'title':cfg.title,'keys':{}}
        for k,widgets in self.key_widgets.items():
            entry=list(cfg.entry(k));self.initial['keys'][str(k)]=entry
            for w,v in zip(widgets,entry):self.set_value(w,v)
        offsets={'left_stick':109,'right_stick':116,'left_trigger':123,'right_trigger':130,'motion':137,'vibration':145}
        for key,controls in self.fields.items():
            vals=list(cfg.raw[offsets[key]:offsets[key]+len(controls)]);self.initial[key]=vals
            for w,v in zip(controls,vals):self.set_value(w,v)
        data=[{'key':m.key,'mode':m.enable,'actions':[[a.duration_ms,a.key,a.event] for a in m.actions]} for m in cfg.macros()]
        self.initial['macros']=data;self.macro_edit.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
    def set_value(self,w,v):
        if isinstance(w,QComboBox):
            idx=w.findData(v)
            if idx<0:w.addItem(f'Сохранено: {v}',v);idx=w.count()-1
            w.setCurrentIndex(idx)
        else:w.setValue(v)
    def values(self,widgets):return [w.currentData() if isinstance(w,QComboBox) else w.value() for w in widgets]
    def collect(self):
        data={'title':self.title_edit.text(),**{k:self.values(w) for k,w in self.fields.items()}}
        data={k:v for k,v in data.items() if v!=self.initial[k]}
        keys={str(k):self.values(w) for k,w in self.key_widgets.items() if self.values(w)!=self.initial['keys'][str(k)]}
        if keys:data['keys']=keys
        macros=json.loads(self.macro_edit.toPlainText())
        if macros!=self.initial['macros']:data['macros']=macros
        return data
    def apply_changes(self):
        try:
            changes=self.collect();new=patch(self.cfg,changes);n=len(diff(self.cfg.to_bytes(),new.to_bytes()))
            if not n:self.status.setText('Нет изменений для записи.');return
            persist=not self.ram.isChecked();mode='сохранение в память' if persist else 'только RAM'
            if QMessageBox.question(self,'Применить настройки',f'Профиль {self.loaded_slot+1}: {n} изменённых байт, {mode}.\nРазделы: {", ".join(changes)}\nКопия будет сохранена автоматически. Продолжить?')!=QMessageBox.Yes:return
            self.run_job(lambda:C.apply(self.cfg.to_bytes(),new.to_bytes(),self.loaded_slot,persist),self.applied)
        except Exception as e:self.error(str(e))
    def applied(self,result):
        path,self.cfg=result;self.populate(self.cfg);self.status.setText('Запись и повторное чтение совпали. '+('XInput / xpad восстановлен.' if self.info.mode=='XInput' else ''));self.changes.setText('Копия: '+str(path))
    def export(self):
        if not self.cfg:return self.error('Сначала прочитай профиль.')
        path=C.backup(self.cfg.to_bytes(),self.info,self.loaded_slot);self.status.setText('Экспорт: '+str(path))
    def import_backup(self):
        if not self.cfg:return self.error('Сначала прочитай профиль.')
        path,_=QFileDialog.getOpenFileName(self,'Импорт',str(C.DATA/'backups'),'Копии (*.json)')
        if not path:return
        try:
            saved=C.load_backup(path,self.info.device_id)
            # Keep current snapshot as concurrency baseline; imported values become pending edits.
            old_initial=self.initial;self.populate(saved);self.initial=old_initial
            self.status.setText('Настройки импортированы в редактор. Нажми «Применить» для записи.')
        except Exception as e:self.error(str(e))
    def open_backups(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        p=C.DATA/'backups';p.mkdir(parents=True,exist_ok=True);QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
    def open_js(self):
        if self.jsfd is not None:os.close(self.jsfd);self.jsfd=None
        self.axes={};self.pressed=set()
        for p in sorted(Path('/sys/class/input').glob('js*')):
            try:
                name=(p/'device/name').read_text().strip()
                usb=(p/'device').resolve()
                is_flydigi=any((parent/'product').is_file() and 'flydigi' in (parent/'product').read_text().lower() for parent in (usb,*usb.parents))
                if 'flydigi' not in name.lower() and not is_flydigi:continue
                self.jsfd=os.open('/dev/input/'+p.name,os.O_RDONLY|os.O_NONBLOCK);self.jsname=name;return
            except OSError:continue
        self.live.setPlainText('Доступный joystick Flydigi не найден. Проверь режим и права /dev/input/js*.')
    def poll_js(self):
        if self.jsfd is None:return
        try:
            for _ in range(128):
                b=os.read(self.jsfd,8)
                if len(b)!=8:raise OSError('Устройство отключено')
                _,value,kind,index=struct.unpack('IhBB',b);kind&=0x7f
                if kind==2:self.axes[index]=value
                elif kind==1:
                    if value:self.pressed.add(index)
                    else:self.pressed.discard(index)
        except BlockingIOError:pass
        except OSError:
            os.close(self.jsfd);self.jsfd=None;self.live.setPlainText('Геймпад отключён. Нажми «Найти геймпад для теста».');return
        self.live.setPlainText(self.jsname+'\n\nНажаты кнопки: '+str(sorted(self.pressed))+'\n\n'+'\n'.join(f'Ось {k}: {v:+6d}' for k,v in sorted(self.axes.items())))
    def error(self,message):self.status.setText('Операция не завершена.');QMessageBox.warning(self,'Direwolf Station',message)
    def closeEvent(self,e):
        if self.job and self.job.isRunning():self.status.setText('Дождись завершения обмена перед закрытием.');e.ignore();return
        if self.cfg:
            try:dirty=bool(self.collect())
            except Exception:dirty=True
            if dirty and QMessageBox.question(self,'Выход','Закрыть без сохранения изменений?')!=QMessageBox.Yes:e.ignore();return
        if self.jsfd is not None:os.close(self.jsfd)
        e.accept()

def main():
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet(STYLE);window=Window();window.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
