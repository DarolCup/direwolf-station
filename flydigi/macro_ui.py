"""Visual builder for ordinary button macros, with JSON kept as interchange format."""
import json
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QSpinBox,QPushButton,QTableWidget,QHeaderView,QMessageBox,QLabel
from .settings import BUTTONS

class MacroBuilder(QWidget):
    def __init__(self,editor):
        super().__init__();self.editor=editor;self.dirty=False;l=QVBoxLayout(self);row=QHBoxLayout()
        self.trigger=QComboBox()
        for k in (18,19,*[k for k in BUTTONS if k not in (18,19)]):self.trigger.addItem(BUTTONS[k],k)
        self.mode=QComboBox()
        for k,v in {1:'Один раз',2:'Пока удерживаешь',3:'Переключатель'}.items():self.mode.addItem(v,k)
        row.addWidget(QLabel('Запуск'));row.addWidget(self.trigger);row.addWidget(self.mode)
        load=QPushButton('Загрузить');load.clicked.connect(self.load);row.addWidget(load);l.addLayout(row)
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['Задержка, мс','Кнопка','Действие']);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);l.addWidget(self.table)
        row=QHBoxLayout()
        for name,fn in [('＋ Шаг',self.add),('− Шаг',self.remove),('В список макросов',self.store),('Удалить макрос',self.delete)]:
            b=QPushButton(name);b.clicked.connect(fn);row.addWidget(b)
        l.addLayout(row);self.add();self.add(delay=100,event=0);self.dirty=False
        self.mode.currentIndexChanged.connect(self.mark_dirty)
        l.addWidget(QLabel('После «В список макросов» нажми общую кнопку «Сохранить».'))
    def add(self,checked=False,delay=0,key=4,event=1):
        r=self.table.rowCount();self.table.insertRow(r);self.table.setRowHeight(r,42)
        d=QSpinBox();d.setRange(0,655350);d.setSingleStep(10);d.setValue(delay)
        k=QComboBox()
        for code,name in BUTTONS.items():k.addItem(name,code)
        k.setCurrentIndex(k.findData(key));e=QComboBox();e.addItem('Нажать',1);e.addItem('Отпустить',0);e.setCurrentIndex(e.findData(event))
        for col,w in enumerate((d,k,e)):
            self.table.setCellWidget(r,col,w)
            (w.valueChanged if isinstance(w,QSpinBox) else w.currentIndexChanged).connect(self.mark_dirty)
        self.dirty=True
    def remove(self):
        r=self.table.currentRow()
        if r>=0:self.table.removeRow(r);self.dirty=True
    def load(self):
        try:
            data=json.loads(self.editor.toPlainText());m=next((m for m in data if m['key']==self.trigger.currentData()),None)
            if m is None:raise ValueError('У этой кнопки пока нет макроса.')
            self.mode.setCurrentIndex(self.mode.findData(m['mode']));self.table.setRowCount(0)
            for delay,key,event in m['actions']:
                if key not in BUTTONS or event not in (0,1):raise ValueError('Этот макрос содержит расширенные события. Используй JSON-редактор.')
                self.add(delay=delay,key=key,event=event)
            self.dirty=False
        except Exception as e:QMessageBox.warning(self,'Макрос',str(e))
    def store(self):
        try:
            data=json.loads(self.editor.toPlainText());key=self.trigger.currentData();data=[m for m in data if m['key']!=key]
            actions=[[self.table.cellWidget(r,0).value(),self.table.cellWidget(r,1).currentData(),self.table.cellWidget(r,2).currentData()] for r in range(self.table.rowCount())]
            data.append({'key':key,'mode':self.mode.currentData(),'actions':actions});self.editor.setPlainText(json.dumps(data,ensure_ascii=False,indent=2));self.dirty=False
        except Exception as e:QMessageBox.warning(self,'Макрос',str(e))
    def delete(self):
        try:
            data=json.loads(self.editor.toPlainText());data=[m for m in data if m['key']!=self.trigger.currentData()];self.editor.setPlainText(json.dumps(data,ensure_ascii=False,indent=2));self.dirty=False
        except Exception as e:QMessageBox.warning(self,'Макрос',str(e))

    def mark_dirty(self,*args):self.dirty=True
    def reset_from_editor(self):
        data=json.loads(self.editor.toPlainText() or '[]')
        m=next((m for m in data if m['key']==self.trigger.currentData()),None)
        self.table.setRowCount(0)
        if m and all(k in BUTTONS and e in (0,1) for d,k,e in m['actions']):
            self.mode.setCurrentIndex(self.mode.findData(m['mode']))
            for d,k,e in m['actions']:self.add(delay=d,key=k,event=e)
        else:
            self.add();self.add(delay=100,event=0)
        self.dirty=False
