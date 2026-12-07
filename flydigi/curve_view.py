"""Editable native response graph. Changes only the editor's bound controls."""
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPainter,QPen,QColor,QPainterPath
from PySide6.QtWidgets import QWidget,QToolTip

class ResponseCurve(QWidget):
    def __init__(self,controls,scale):
        super().__init__();self.controls=controls;self.scale=scale;self.drag=None
        self.setMinimumSize(200,240);self.setMouseTracking(True)
        self.setAccessibleName('Кривая чувствительности');self.setToolTip('Перетащи точку; точные значения доступны в «Опорных точках».')
    def plot(self):
        r=QRectF(self.rect()).adjusted(36,24,-16,-36);side=min(r.width(),r.height())
        return QRectF(r.left()+(r.width()-side)/2,r.top(),side,side)
    def points(self):
        v=[w.currentData() if hasattr(w,'currentData') else w.value() for w in self.controls]
        return [(v[1],0),(v[2],v[3]),(v[4],v[5]),(v[6],self.scale)]
    def pos(self,point):
        r=self.plot();return QPointF(r.left()+point[0]/self.scale*r.width(),r.bottom()-point[1]/self.scale*r.height())
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);r=self.plot()
        p.fillRect(r,QColor('#191a1b'))
        for i in range(11):
            v=i/10;p.setPen(QPen(QColor('#303338'),1));x=r.left()+v*r.width();y=r.bottom()-v*r.height()
            p.drawLine(QPointF(x,r.top()),QPointF(x,r.bottom()));p.drawLine(QPointF(r.left(),y),QPointF(r.right(),y))
            p.setPen(QColor('#aeb3bc'));p.drawText(QRectF(r.left()-34,y-8,28,16),Qt.AlignRight|Qt.AlignVCenter,str(i*10))
            if i%2==0:p.drawText(QRectF(x-14,r.bottom()+8,28,18),Qt.AlignCenter,str(i*10))
        p.setPen(QPen(QColor('#454c55'),1,Qt.DashLine));p.drawLine(r.bottomLeft(),r.topRight())
        path=QPainterPath()
        for i,point in enumerate(self.points()):
            if i==0:path.moveTo(self.pos(point))
            else:path.lineTo(self.pos(point))
        p.setPen(QPen(QColor('#a9b5d7'),2));p.drawPath(path)
        for i,point in enumerate(self.points()):
            pt=self.pos(point);p.setPen(QPen(QColor('#f1f3f5'),1));p.setBrush(QColor('#4668ee') if i in (1,2) else QColor('#454c55'));p.drawEllipse(pt,4,4)
        p.setPen(QColor('#aeb3bc'));p.drawText(QRectF(r.left(),0,r.width(),20),Qt.AlignCenter,'Отклик, %')
    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        for i in (1,2):
            if (self.pos(self.points()[i])-e.position()).manhattanLength()<20:self.drag=i;self.setCursor(Qt.ClosedHandCursor);return
    def mouseMoveEvent(self,e):
        if self.drag is None:
            near=any((self.pos(self.points()[i])-e.position()).manhattanLength()<20 for i in (1,2));self.setCursor(Qt.OpenHandCursor if near else Qt.ArrowCursor);return
        r=self.plot();x=round((e.position().x()-r.left())/r.width()*self.scale);y=round((r.bottom()-e.position().y())/r.height()*self.scale)
        points=self.points();other=points[2 if self.drag==1 else 1]
        x=max(0,min(self.scale,x));y=max(0,min(self.scale,y))
        if self.drag==1:x=min(x,other[0]);y=min(y,other[1])
        else:x=max(x,other[0]);y=max(y,other[1])
        if self.controls[0].findData(3)>=0:self.controls[0].setCurrentIndex(self.controls[0].findData(3))
        off=2 if self.drag==1 else 4;self.controls[off].setValue(x);self.controls[off+1].setValue(y);self.update()
    def mouseReleaseEvent(self,e):self.drag=None;self.setCursor(Qt.ArrowCursor)
