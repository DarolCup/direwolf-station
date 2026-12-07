"""Native Qt/Wayland desktop UI; USB operations run outside the GUI thread."""
import json, os, struct, sys
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QPainterPath, QLinearGradient, QRadialGradient
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QListWidget,QStackedWidget,QComboBox,QSpinBox,QLineEdit,QFormLayout,QGroupBox,QScrollArea,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QFileDialog,QPlainTextEdit,QCheckBox,QTabWidget,QTabBar,QFrame,QSizePolicy,QSlider)
from . import controller as C
from .settings import BUTTONS,TARGETS,patch,diff

STYLE='''
QWidget { background:#111315; color:#f1f3f5; font-family:"Noto Sans"; font-size:14px; }
QLabel { background:transparent; } QLabel#title { font-size:26px; font-weight:700; }
QLabel#muted { color:#b0b8c2; } QLabel#brand { font-size:16px; font-weight:700; }
QListWidget { border:0; background:#111315; padding:0; outline:0; }
QListWidget::item { padding:16px 12px; margin:4px 0; border-radius:8px; }
QListWidget::item:selected { background:#283b56; color:#f1f3f5; }
QGroupBox { background:#1b1e22; border:1px solid #454c55; border-radius:12px; margin-top:16px; padding:16px; }
QGroupBox::title { subcontrol-origin:margin; left:16px; color:#b0b8c2; }
QPushButton { background:#24282d; border:1px solid #454c55; border-radius:8px; padding:8px 16px; min-height:20px; }
QPushButton:hover { border-color:#8dbaff; } QPushButton:pressed { background:#283b56; }
QPushButton:focus,QComboBox:focus,QSpinBox:focus,QLineEdit:focus { border:2px solid #8dbaff; }
QPushButton:disabled { color:#b0b8c2; background:#1b1e22; }
QPushButton#primary { background:#8dbaff; color:#111315; font-weight:700; }
QPushButton#primary:pressed { background:#b0b8c2; }
QLineEdit,QSpinBox,QComboBox,QPlainTextEdit { background:#24282d; border:1px solid #454c55; border-radius:8px; padding:8px; }
QComboBox QAbstractItemView { background:#24282d; selection-background-color:#283b56; }
QTableWidget { background:#1b1e22; border:0; gridline-color:#454c55; }
QHeaderView::section { background:#1b1e22; color:#b0b8c2; padding:12px; border:0; }
QScrollArea { border:0; } QCheckBox { spacing:8px; }
QTabWidget::pane { border:0; padding-top:8px; }
QTabBar::tab { background:#1b1e22; padding:12px 16px; border-bottom:2px solid #454c55; }
QTabBar::tab:selected { border-bottom-color:#8dbaff; }
'''

class Job(QThread):
    done=Signal(object); failed=Signal(str)
    def __init__(self,fn,parent): super().__init__(parent); self.fn=fn
    def run(self):
        try: self.done.emit(self.fn())
        except Exception as e: self.failed.emit(str(e))

from .pad_view import DetailedPad as Pad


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
        super().__init__();self.setWindowTitle('Direwolf Station');self.resize(1440,940);self.setMinimumSize(1000,760)
        self.cfg=None;self.info=None;self.loaded_slot=None;self.job=None;self.fields={};self.initial={};self.jsfd=None
        root=QWidget();self.setCentralWidget(root);outer=QHBoxLayout(root);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        sidebar=QFrame();sidebar.setObjectName('sidebar');sidebar.setFixedWidth(240);side=QVBoxLayout(sidebar);side.setContentsMargins(20,24,20,20);side.setSpacing(24)
        brand=label('Direwolf Station');brand.setObjectName('brand');side.addWidget(brand)
        side.addWidget(label('Моё устройство',True));device=label('Direwolf 3');device.setObjectName('device');side.addWidget(device)
        side.addWidget(label('Встроенные конфигурации',True));self.profiles=QListWidget();self.profiles.setObjectName('profiles')
        self.profiles.addItems([f'{i+1}    Профиль {i+1}' for i in range(4)]);self.profiles.setCurrentRow(0);side.addWidget(self.profiles,1)
        self.slot=combo({i:f'Профиль {i+1}' for i in range(4)});self.slot.hide()
        self.profiles.currentRowChanged.connect(self.slot.setCurrentIndex);self.slot.currentIndexChanged.connect(self.profiles.setCurrentRow)
        self.read_button=QPushButton('Прочитать геймпад');self.read_button.clicked.connect(self.reload);side.addWidget(self.read_button)
        backup_button=QPushButton('Резервные копии');backup_button.clicked.connect(self.open_backups);side.addWidget(backup_button)
        side.addWidget(label('USB · DInput / XInput',True));outer.addWidget(sidebar)
        main=QVBoxLayout();main.setContentsMargins(0,0,0,0);main.setSpacing(0);outer.addLayout(main,1)
        hero=QWidget();hero.setObjectName('hero');hero.setMinimumHeight(260);hero.setMaximumHeight(500);hv=QHBoxLayout(hero);hv.setContentsMargins(24,8,24,8)
        hv.addStretch(1);self.pad=Pad();self.pad.clicked.connect(self.select_control);self.pad.setMinimumWidth(420);hv.addWidget(self.pad,4);hv.addStretch(1)
        test=QPushButton('Тест');test.clicked.connect(self.show_test);hv.addWidget(test,0,Qt.AlignTop);main.addWidget(hero,5)
        self.nav=QListWidget();self.nav.hide();self.nav.currentRowChanged.connect(self.navigate)
        self.heading=label('');self.heading.hide();self.tabs=QTabBar();self.tabs.setExpanding(True);self.tabs.setDrawBase(False);main.addWidget(self.tabs)
        self.stack=QStackedWidget();main.addWidget(self.stack,5)
        self.overview();self.buttons_page();self.curve_page(True);self.curve_page(False);self.motion_page();self.vibration_page();self.macros_page();self.tester_page();self.backups_page();self.organize_pages();self.bind_quick();self.keys.currentCellChanged.connect(self.table_selection)
        self.tabs.currentChanged.connect(self.nav.setCurrentRow);self.nav.currentRowChanged.connect(self.tabs.setCurrentIndex)
        bottom=QWidget();footer=QHBoxLayout(bottom);footer.setContentsMargins(24,12,24,12);footer.setSpacing(12)
        self.status=label('Подключи геймпад и прочитай профиль.',True);self.changes=label('',True);text=QVBoxLayout();text.addWidget(self.status);text.addWidget(self.changes);footer.addLayout(text,1)
        self.ram=QCheckBox('Временно');self.ram.setToolTip('Не сохранять после отключения питания');footer.addWidget(self.ram)
        self.discard_button=QPushButton('Отменить');self.discard_button.clicked.connect(self.discard);footer.addWidget(self.discard_button)
        self.apply_button=QPushButton('Сохранить');self.apply_button.setObjectName('primary');self.apply_button.clicked.connect(self.apply_changes);footer.addWidget(self.apply_button);main.addWidget(bottom)
        self.slot.currentIndexChanged.connect(self.slot_changed);self.nav.setCurrentRow(0);self.set_busy(False)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll_js);self.timer.start(30)
        self.edit_timer=QTimer(self);self.edit_timer.timeout.connect(self.update_pending);self.edit_timer.start(250)
        from PySide6.QtGui import QShortcut,QKeySequence
        QShortcut(QKeySequence('Ctrl+S'),self,activated=lambda:self.apply_changes() if self.apply_button.isEnabled() else None)
        QTimer.singleShot(100,self.auto_connect)
    def select_control(self,key):
        if self.cfg is None or self.loaded_slot!=self.slot.currentData():
            self.status.setText('Сначала прочитай выбранный профиль.');return
        self.pad.set_selected(key)
        if key in (14,15) and self.nav.currentRow()==2:
            self.curve_sides['stick'].setCurrentIndex(0 if key==14 else 1);return
        self.nav.setCurrentRow(1)
        row=list(BUTTONS).index(key);self.keys.setCurrentCell(row,0);self.keys.scrollToItem(self.keys.item(row,0))
        self.key_widgets[key][0].setFocus()
    def table_selection(self,row,col,*args):
        if row>=0:self.pad.set_selected(list(BUTTONS)[row])
    def show_test(self):
        self.nav.setCurrentRow(5);self.service.setCurrentIndex(2)
    def page(self,description):
        content=QWidget();layout=QVBoxLayout(content);layout.setSpacing(15);
        if description:layout.addWidget(label(description,True))
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(content);self.stack.addWidget(scroll);return layout
    def group(self,layout,title):
        box=QGroupBox(title);form=QFormLayout(box);form.setSpacing(12);layout.addWidget(box);return form
    def overview(self):
        l=self.page('В XInput чтение и сохранение временно отключают геймпад от игры.')
        self.device_text=label('Подключи Direwolf 3 по USB и нажми «Прочитать геймпад».');l.addWidget(self.device_text)
        f=self.group(l,'Задние кнопки');self.quick={}
        for k in (18,19):
            w=combo(TARGETS);self.quick[k]=w;f.addRow(BUTTONS[k],w)
        f=self.group(l,'Гироскоп');row=QHBoxLayout()
        for title,mode in [('Выключить','off'),('Шутер','fps'),('Гонки','racing')]:
            b=QPushButton(title);b.clicked.connect(lambda checked=False,mode=mode:self.gyro_preset(mode));row.addWidget(b)
        f.addRow(row);self.gyro_summary=label('');f.addRow(self.gyro_summary)
        details=QPushButton('Настроить чувствительность и кнопку');details.clicked.connect(lambda:self.nav.setCurrentRow(3));f.addRow(details)
        f=self.group(l,'Профиль');self.title_edit=QLineEdit();self.title_edit.setMaxLength(10);f.addRow('Название',self.title_edit)
        l.addStretch()
    def organize_pages(self):
        pages=[self.stack.widget(i) for i in range(9)]
        for page in pages:self.stack.removeWidget(page)
        self.service=QTabWidget()
        for i,name in [(6,'Макросы'),(5,'Вибрация'),(7,'Тест'),(8,'Копии')]:self.service.addTab(pages[i],name)
        for page in (pages[0],pages[1],pages[2],pages[4],pages[3],self.service):self.stack.addWidget(page)
        names=['Общие','Кнопки','Джойстик','Гироскоп','Триггер','Ещё']
        self.nav.addItems(names)
        for name in names:self.tabs.addTab(name)
    def bind_quick(self):
        for k,quick in self.quick.items():
            source=self.key_widgets[k][0]
            quick.currentIndexChanged.connect(lambda index,k=k:self.sync_combo(self.quick[k],self.key_widgets[k][0]))
            source.currentIndexChanged.connect(lambda index,k=k:self.sync_combo(self.key_widgets[k][0],self.quick[k]))
    def sync_combo(self,source,target):
        value=source.currentData()
        if target.currentData()!=value:self.set_value(target,value)
    def discard(self):
        if self.cfg:self.populate(self.cfg);self.status.setText('Изменения отменены.');self.update_pending()
    def update_pending(self):
        if not self.cfg:return
        try:sections=len(self.collect());text=f'Изменены разделы: {sections}' if sections else 'Нет несохранённых изменений'
        except Exception:sections=1;text='Проверь макросы: есть черновик или ошибка формата'
        self.changes.setText(text);self.discard_button.setEnabled(bool(sections) and not (self.job and self.job.isRunning()))
        motion=self.values(self.fields['motion']);self.gyro_summary.setText('Выключен' if motion[0]==0 else f'{"Шутер" if motion[6]==0 else "Гонки"} · {"правый" if motion[0]==2 else "левый"} стик · {BUTTONS.get(motion[1],str(motion[1]))} · {"удержание" if motion[2] else "переключение"}')
    def buttons_page(self):
        l=self.page('Кнопки Direwolf 3. Turbo: 1 — пока удерживаешь, 2 — переключатель. Частота — значение протокола, не измеренные Гц.')
        self.keys=QTableWidget(len(BUTTONS),4);self.keys.setHorizontalHeaderLabels(['Кнопка','Назначение','Turbo','Частота']);self.keys.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.keys.verticalHeader().hide();self.keys.setMinimumHeight(420);self.key_widgets={}
        for row,(k,name) in enumerate(BUTTONS.items()):
            item=QTableWidgetItem(name);item.setFlags(Qt.ItemIsEnabled);self.keys.setItem(row,0,item)
            widgets=[combo(TARGETS),combo({0:'Выключен',1:'При удержании',2:'Переключатель'}),number()]
            for col,w in enumerate(widgets,1):self.keys.setCellWidget(row,col,w)
            self.keys.setRowHeight(row,40);self.key_widgets[k]=widgets
        l.addWidget(self.keys)
    def curve_page(self,stick):
        l=self.page('')
        sides=QTabWidget();l.addWidget(sides)
        if not hasattr(self,'curve_sides'):self.curve_sides={}
        self.curve_sides['stick' if stick else 'trigger']=sides
        for side,caption in [('left','Левый'),('right','Правый')]:
            key=side+('_stick' if stick else '_trigger');box=QWidget();v=QHBoxLayout(box);v.setContentsMargins(24,16,24,16);v.setSpacing(24)
            controls=[combo({0:'По умолчанию',1:'Мгновенно',2:'Задержка',3:'Пользовательская'}) if stick else combo({0:'Обычный'})]+[number(0,127 if stick else 255) for _ in range(6)]
            left=QVBoxLayout();left.setSpacing(16);left.addWidget(label('Кривая чувствительности',True))
            if stick:
                presets=QGridLayout();presets.setSpacing(8)
                for index,text in enumerate(['По умолчанию','Мгновенно','Задержка','Своя кривая']):
                    button=QPushButton(text);button.setObjectName('curvePreset');button.setCheckable(True);button.setChecked(index==0)
                    button.clicked.connect(lambda checked=False,index=index,c=controls[0]:(c.setCurrentIndex(index),c.activated.emit(index)))
                    controls[0].currentIndexChanged.connect(lambda value,index=index,b=button:b.setChecked(value==index))
                    presets.addWidget(button,index//2,index%2)
                left.addLayout(presets);controls[0].hide()
            else:left.addWidget(controls[0])
            advanced=QGroupBox('Опорные точки');advanced.setCheckable(True);advanced.setChecked(False);form=QFormLayout(advanced)
            for i,name in zip(range(2,6),['Точка 1 · X','Точка 1 · Y','Точка 2 · X','Точка 2 · Y']):form.addRow(name,controls[i]);form.setRowVisible(controls[i],False)
            advanced.toggled.connect(lambda visible,f=form,cs=controls:[f.setRowVisible(cs[i],visible) for i in range(2,6)])
            left.addWidget(advanced);left.addStretch();v.addLayout(left,1)
            from .curve_view import ResponseCurve
            curve=ResponseCurve(controls,127 if stick else 255);curve.setMinimumWidth(180);curve.setMinimumHeight(340);curve.setMaximumHeight(360);v.addWidget(curve,1,Qt.AlignTop)
            right=QVBoxLayout();right.setSpacing(16);right.addWidget(label('Активная зона '+('стика' if stick else 'триггера')))
            for i,name in [(1,'Центр · мёртвая зона'),(6,'Край · конец диапазона')]:
                right.addWidget(label(name,True));right.addWidget(controls[i]);slider=QSlider(Qt.Horizontal);slider.setRange(0,127 if stick else 255);slider.valueChanged.connect(controls[i].setValue);controls[i].valueChanged.connect(slider.setValue);right.addWidget(slider)
            right.addWidget(label('Шкала: 0…'+('127' if stick else '255'),True));right.addStretch();v.addLayout(right,1)
            if stick:
                def preset(index,widgets=controls):
                    mode=widgets[0].currentData()
                    if mode==3:return
                    x,y={0:(63,63),1:(64,96),2:(64,32)}[mode]
                    for widget,value in zip(widgets[2:6],(x,y,127,127)):widget.setValue(value)
                controls[0].activated.connect(preset)
            self.fields[key]=controls;sides.addTab(box,caption+(' стик' if stick else ' триггер'))
            for w in controls:(w.currentIndexChanged if isinstance(w,QComboBox) else w.valueChanged).connect(curve.update)
        l.addStretch()
    def motion_page(self):
        l=self.page('Гироскоп обрабатывает сам геймпад: поворот → правый стик для прицеливания, наклон → левый стик для руля. Кнопка активации работает на геймпаде; приложение можно закрыть после сохранения.')
        row=QHBoxLayout()
        for title,mode in [('Выключить', 'off'),('Шутер · переключать Y','fps'),('Гонки · переключать Y','racing')]:
            b=QPushButton(title);b.clicked.connect(lambda checked=False,mode=mode:self.gyro_preset(mode));row.addWidget(b)
        l.addLayout(row)
        l.addWidget(label('Быстрые настройки изменяют редактор. Для записи нажми «Сохранить». В режиме удержания движение действует, пока нажата выбранная кнопка; в режиме переключения повторное нажатие выключает гироскоп.',True))
        f=self.group(l,'Гироскоп');controls=[combo({0:'Выключен',1:'Левый стик',2:'Правый стик'}),combo({255:'Нет',**BUTTONS}),combo({0:'Переключение',1:'Удержание'}),number(),number(),number(),combo({0:'FPS',1:'Гонки'}),combo({255:'Нет',**BUTTONS})]
        for name,w in zip(['Назначение','Кнопка включения','Активация','Компенсация мёртвой зоны','Чувствительность X','Чувствительность Y','Режим','Вторая кнопка'],controls):f.addRow(name,w)
        self.fields['motion']=controls
        advanced=QCheckBox('Дополнительные параметры')
        for i in (3,7):f.setRowVisible(controls[i],False)
        advanced.toggled.connect(lambda visible:[f.setRowVisible(controls[i],visible) for i in (3,7)])
        l.addWidget(advanced);l.addStretch()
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
        l=self.page('Перед каждой записью создаётся полная копия профиля. Импорт сначала загружает изменения в редактор; запись выполняется только через «Сохранить».')
        for title,handler in [('Экспортировать прочитанный профиль',self.export),('Импортировать настройки из копии',self.import_backup),('Открыть папку резервных копий',self.open_backups)]:
            b=QPushButton(title);b.clicked.connect(handler);l.addWidget(b)
        l.addWidget(label('Папка копий: '+str(C.DATA/'backups'),True))
        l.addWidget(label('Безопасность: только Direwolf 3 и профиль 3.1; проверка изменений; резервная копия; контроль RAM до сохранения; полное повторное чтение. Неизвестные байты, служебные поля и прошивка защищены.'))
        l.addWidget(label('Нет функций прошивки/DFU, смены драйверов, сброса устройства и произвольных HID-команд. LED/RGB и адаптивные триггеры других моделей не предлагаются как функции Direwolf 3.',True));l.addStretch()
    def navigate(self,row):
        if row>=0:self.stack.setCurrentIndex(row);self.heading.setText(self.nav.item(row).text())
    def slot_changed(self):
        self.apply_button.setEnabled(False);self.stack.setEnabled(self.cfg is not None and self.loaded_slot==self.slot.currentData());self.status.setText(f'Выбран профиль {self.slot.currentData()+1}. Сначала прочитай его; прежние правки сохранены в редакторе.')
    def set_busy(self,busy):
        self.ram.setEnabled(not busy);self.tabs.setEnabled(not busy);self.pad.setEnabled(not busy);self.read_button.setText('Обмен…' if busy else 'Прочитать геймпад');self.apply_button.setText('Подожди…' if busy else 'Сохранить');self.discard_button.setEnabled(not busy and self.cfg is not None);self.read_button.setEnabled(not busy);self.slot.setEnabled(not busy);self.profiles.setEnabled(not busy);self.stack.setEnabled(not busy and self.cfg is not None and self.loaded_slot==self.slot.currentData())
        self.apply_button.setEnabled(not busy and self.cfg is not None and self.loaded_slot==self.slot.currentData())
    def run_job(self,fn,callback):
        if self.job and self.job.isRunning():return
        self.set_busy(True);self.status.setText('Обмен данными с геймпадом…')
        self.job=Job(fn,self);self.job.done.connect(callback);self.job.failed.connect(self.error);self.job.finished.connect(lambda:self.set_busy(False));self.job.start()
    def gyro_preset(self,mode):
        controls=self.fields['motion']
        if mode=='off':self.set_value(controls[0],0);return
        vals=[2,8,0,8,25,20,0,0] if mode=='fps' else [1,8,0,8,25,20,1,0]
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
        self.device_text.setText(f'{self.info.model_name} · USB {self.info.mode} · прошивка {self.info.firmware}\nПрофиль {slot+1} · настройки загружены')
        self.status.setText(f'Профиль прочитан через {self.info.mode}. '+('xpad возвращён, геймпад доступен играм.' if self.info.mode=='XInput' else 'Можно редактировать настройки.'));self.changes.setText('На геймпад ничего не записано.');self.update_pending()
    def populate(self,cfg):
        self.title_edit.setText(cfg.title);self.profiles.item(self.loaded_slot).setText(f'{self.loaded_slot+1}    {cfg.title or "Профиль"}');self.initial={'title':cfg.title,'keys':{}}
        for k,widgets in self.key_widgets.items():
            entry=list(cfg.entry(k));self.initial['keys'][str(k)]=entry
            for w,v in zip(widgets,entry):self.set_value(w,v)
        offsets={'left_stick':109,'right_stick':116,'left_trigger':123,'right_trigger':130,'motion':137,'vibration':145}
        for key,controls in self.fields.items():
            vals=list(cfg.raw[offsets[key]:offsets[key]+len(controls)]);self.initial[key]=vals
            for w,v in zip(controls,vals):self.set_value(w,v)
        data=[{'key':m.key,'mode':m.enable,'actions':[[a.duration_ms,a.key,a.event] for a in m.actions]} for m in cfg.macros()]
        self.initial['macros']=data;self.macro_edit.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
        from .macro_ui import MacroBuilder
        builder=self.findChild(MacroBuilder)
        if builder:builder.reset_from_editor()
    def set_value(self,w,v):
        if isinstance(w,QComboBox):
            idx=w.findData(v)
            if idx<0:w.addItem(f'Сохранено: {v}',v);idx=w.count()-1
            w.setCurrentIndex(idx)
        else:w.setValue(v)
    def values(self,widgets):return [w.currentData() if isinstance(w,QComboBox) else w.value() for w in widgets]
    def collect(self):
        from .macro_ui import MacroBuilder
        builder=self.findChild(MacroBuilder)
        if builder and builder.dirty:raise ValueError('Есть черновик макроса. Нажми «В список макросов» перед сохранением или отмени изменения.')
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
            if QMessageBox.question(self,'Применить настройки',f'Профиль {self.loaded_slot+1}: {n} изменённых байт, {mode}.\nРазделы: {', '.join({'keys':'Кнопки','motion':'Гироскоп','title':'Название','left_stick':'Левый стик','right_stick':'Правый стик','left_trigger':'LT','right_trigger':'RT','vibration':'Вибрация','macros':'Макросы'}.get(k,k) for k in changes)}\nКопия будет сохранена автоматически. Продолжить?')!=QMessageBox.Yes:return
            self.run_job(lambda:C.apply(self.cfg.to_bytes(),new.to_bytes(),self.loaded_slot,persist),self.applied)
        except Exception as e:self.error(str(e))
    def applied(self,result):
        path,self.cfg=result;self.populate(self.cfg);self.status.setText('Запись и повторное чтение совпали. '+('XInput / xpad восстановлен.' if self.info.mode=='XInput' else ''));self.status.setToolTip('Резервная копия: '+str(path));self.changes.setText('Копия: '+str(path))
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
            old_initial=self.initial;self.populate(saved);self.initial=old_initial;self.profiles.item(self.loaded_slot).setText(f'{self.loaded_slot+1}    {self.cfg.title or "Профиль"}')
            self.status.setText('Настройки импортированы в редактор. Нажми «Сохранить» для записи.')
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


# Reference-led desktop shell: flat surfaces, blue underline, profile rail.
STYLE += '''
QWidget { background:#191a1b; }
QFrame#sidebar { background:#202223; }
QFrame#sidebar QLabel { background:transparent; }
QWidget#hero { background:#191a1b; }
QLabel#device { font-size:18px; }
QGroupBox { background:#1c1e1f; border:0; border-radius:4px; }
QListWidget#profiles { background:#202223; }
QListWidget#profiles::item { padding:16px 8px; margin:4px 0; border:1px solid transparent; border-radius:6px; }
QListWidget#profiles::item:selected { background:#242938; border:1px solid #4668ee; }
QTabBar::tab { background:#1c1e1f; color:#b0b8c2; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:#f1f3f5; border-bottom:2px solid #4668ee; }
QPushButton { background:#232526; border:1px solid #454c55; border-radius:6px; }
QPushButton#primary { background:#4668ee; color:#ffffff; }
QPushButton:hover { border-color:#6f8aff; }
QLineEdit,QComboBox,QSpinBox,QPlainTextEdit { background:#202223; border-radius:4px; }
QPushButton#curvePreset:checked { background:#283044; border-color:#6f8aff; }
QSlider::groove:horizontal { height:4px; background:#454c55; border-radius:2px; }
QSlider::sub-page:horizontal { background:#4668ee; border-radius:2px; }
QSlider::handle:horizontal { width:12px; margin:-6px 0; background:#6f8aff; border:1px solid #b0b8c2; border-radius:3px; }
'''

if __name__=='__main__':raise SystemExit(main())

