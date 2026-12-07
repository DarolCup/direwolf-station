"""Original scalable controller artwork for the Space Station-style workspace.

This is a diagram, not a photograph or a hardware test. Selecting a physical
control only emits its identifier; this widget never communicates with USB.
"""
from __future__ import annotations

import math
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QLinearGradient, QRadialGradient, QFont
from PySide6.QtWidgets import QWidget


class DetailedPad(QWidget):
    clicked = Signal(int)
    W, H = 660.0, 430.0
    # ControllerKey ids; stick selection uses its physical click id.
    CONTROLS = {
        12: (143, 39, 26, 'LT'), 13: (517, 39, 26, 'RT'),
        10: (173, 90, 43, 'LB'), 11: (487, 90, 43, 'RB'),
        14: (205, 194, 43, 'L3'), 15: (408, 266, 42, 'R3'),
        8: (484, 167, 16, 'Y'), 7: (451, 200, 16, 'X'),
        5: (517, 200, 16, 'B'), 4: (484, 233, 16, 'A'),
        0: (283, 243, 16, '↑'), 3: (250, 276, 16, '←'),
        1: (316, 276, 16, '→'), 2: (283, 309, 16, '↓'),
        6: (276, 153, 20, '−'), 9: (395, 153, 20, '+'),
        18: (267, 393, 25, 'M1'), 19: (394, 393, 25, 'M2'),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 240)
        self.setMouseTracking(True)
        self.setAccessibleName('Схема Direwolf 3')
        self.setAccessibleDescription('Выбор кнопки на схеме открывает её настройку. M1 и M2 показаны под корпусом.')
        self.selected = None
        self._hovered = None

    def set_selected(self, key):
        self.selected = key
        self.update()

    def setSelected(self, key):
        self.set_selected(key)

    def _transform(self):
        scale = min(self.width() / self.W, self.height() / self.H)
        return scale, (self.width()-self.W*scale)/2, (self.height()-self.H*scale)/2

    def _hit(self, point):
        scale, dx, dy = self._transform()
        x, y = (point.x()-dx)/scale, (point.y()-dy)/scale
        for key, (cx, cy, r, _) in self.CONTROLS.items():
            if key in (10, 11):
                if abs(x-cx)<44 and abs(y-cy)<16: return key
            elif key in (6, 9, 18, 19):
                if abs(x-cx)<r and abs(y-cy)<17: return key
            elif (x-cx)**2+(y-cy)**2 <= (r+3)**2:
                return key
        return None

    def mouseMoveEvent(self, event):
        hovered = self._hit(event.position())
        if hovered != self._hovered:
            self._hovered = hovered
            self.setCursor(Qt.PointingHandCursor if hovered is not None else Qt.ArrowCursor)
            self.setToolTip(self.CONTROLS[hovered][3] if hovered is not None else '')
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hovered = None
        self.unsetCursor()
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            key = self._hit(event.position())
            if key is not None:
                self.set_selected(key)
                self.clicked.emit(key)
        super().mouseReleaseEvent(event)

    @staticmethod
    def _linear(top, bottom, y1=110, y2=375):
        g = QLinearGradient(0, y1, 0, y2)
        g.setColorAt(0, QColor(top)); g.setColorAt(1, QColor(bottom))
        return g

    def _rim(self, key):
        return '#6f8aff' if key in (self.selected, self._hovered) else '#71747c'

    @staticmethod
    def _body():
        b=QPainterPath(); b.moveTo(170,117)
        b.cubicTo(201,93,255,109,282,113)
        b.cubicTo(311,116,350,116,379,113)
        b.cubicTo(408,109,459,93,490,117)
        b.cubicTo(514,138,541,212,550,274)
        b.cubicTo(557,321,562,357,541,375)
        b.cubicTo(512,400,485,373,462,342)
        b.cubicTo(442,314,437,307,409,306)
        b.cubicTo(356,304,306,304,253,306)
        b.cubicTo(225,307,220,314,200,342)
        b.cubicTo(177,373,150,400,121,375)
        b.cubicTo(100,357,105,321,112,274)
        b.cubicTo(121,212,146,138,170,117)
        b.closeSubpath(); return b

    def paintEvent(self, event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        scale, dx, dy=self._transform();p.translate(dx,dy);p.scale(scale,scale)
        font=QFont('Noto Sans');font.setPixelSize(13);p.setFont(font)
        p.setPen(Qt.NoPen)
        glow=QRadialGradient(330,385,300);glow.setColorAt(0,QColor(40,52,105,110));glow.setColorAt(.65,QColor(31,39,70,50));glow.setColorAt(1,QColor(25,26,27,0))
        p.setBrush(glow);p.drawEllipse(QRectF(20,155,620,305))
        # External shoulder outlines retain the reference's clear labelled anatomy.
        for key, flip in ((12,False),(13,True)):
            x,y,r,name=self.CONTROLS[key]
            path=QPainterPath();path.moveTo(x-25,y+27);path.cubicTo(x-23,y-8,x-15,y-30,x,y-30);path.cubicTo(x+15,y-30,x+23,y-8,x+25,y+27);path.lineTo(x-25,y+27)
            p.setBrush(self._linear('#292b2e','#17191c',9,66));p.setPen(QPen(QColor(self._rim(key)),1.6));p.drawPath(path)
            p.setPen(QColor('#9a9ea7'));p.drawText(QRectF(x-24,y-17,48,32),Qt.AlignCenter,name)
        for key in (10,11):
            x,y,r,name=self.CONTROLS[key]
            p.setPen(QPen(QColor(self._rim(key)),1.4));p.setBrush(self._linear('#252729','#1a1c1e',72,107));p.drawRoundedRect(QRectF(x-43,y-15,86,30),7,7)
            p.setPen(QColor('#9a9ea7'));p.drawText(QRectF(x-43,y-15,86,30),Qt.AlignCenter,name)
        # Small shoulder shell peeking out behind the main faceplate.
        shoulder=QPainterPath();shoulder.moveTo(172,119);shoulder.cubicTo(187,90,221,94,249,110);shoulder.lineTo(411,110);shoulder.cubicTo(439,94,473,90,488,119)
        p.setBrush(self._linear('#2a2b2e','#121314'));p.setPen(QPen(QColor('#66696e'),1.2));p.drawPath(shoulder)
        body=self._body()
        p.save();p.translate(0,5);p.setPen(QPen(QColor(0,0,0,95),9));p.setBrush(QColor(0,0,0,95));p.drawPath(body);p.restore()
        shell=self._linear('#242528','#0e1017');shell.setColorAt(.3,QColor('#17191e'));shell.setColorAt(.77,QColor('#1e2231'))
        p.setPen(QPen(QColor('#6f727a'),1.5));p.setBrush(shell);p.drawPath(body)
        # Faceplate highlight, then grip shadow under a body clip.
        p.save();p.setClipPath(body)
        sheen=QRadialGradient(321,131,230);sheen.setColorAt(0,QColor(104,108,119,32));sheen.setColorAt(1,QColor(0,0,0,0));p.setBrush(sheen);p.setPen(Qt.NoPen);p.drawRect(QRectF(95,105,475,285))
        for cx in (133,528):
            shadow=QRadialGradient(cx,322,135);shadow.setColorAt(0,QColor(0,0,0,125));shadow.setColorAt(1,QColor(0,0,0,0));p.setBrush(shadow);p.drawEllipse(QRectF(cx-135,185,270,270))
        # Restrained stippling on the two grips, clipped to their outer regions.
        p.setPen(QPen(QColor(145,150,164,18),.7))
        for x in range(117,550,5):
            for y in range(245,376,5):
                if (x<180 or x>481) and (x+y)%3: p.drawPoint(QPointF(x,y))
        p.restore()
        # Seams follow the palm supports and inner saddle.
        seam=QPainterPath();seam.moveTo(127,367);seam.cubicTo(159,369,187,317,213,302);seam.cubicTo(233,289,429,289,449,302);seam.cubicTo(475,317,503,369,535,367)
        p.setPen(QPen(QColor('#454953'),1));p.setBrush(Qt.NoBrush);p.drawPath(seam)
        for offset,color,width in [(0,'#34373d',6),(2,'#191b20',2)]:
            p.setPen(QPen(QColor(color),width));p.drawLine(QPointF(217,118+offset),QPointF(331,187+offset));p.drawLine(QPointF(331,187+offset),QPointF(445,118+offset))
        # Original neutral product mark, not Flydigi's proprietary emblem.
        p.setPen(QColor('#737883'));mark=QFont(font);mark.setPixelSize(11);mark.setLetterSpacing(QFont.AbsoluteSpacing,1.3);p.setFont(mark);p.drawText(QRectF(278,128,105,25),Qt.AlignCenter,'DIREWOLF');p.setFont(font)
        # Sticks: socket, ridged rubber edge, concave cap and crosshair.
        for key in (14,15):
            x,y,r,name=self.CONTROLS[key]
            p.setPen(QPen(QColor('#0d1015'),5));p.setBrush(QColor('#292d34'));p.drawEllipse(QRectF(x-r,y-r,2*r,2*r))
            socket=QRadialGradient(x-9,y-14,r);socket.setColorAt(0,QColor('#51565d'));socket.setColorAt(.55,QColor('#292d32'));socket.setColorAt(1,QColor('#111419'))
            p.setPen(QPen(QColor(self._rim(key)),1.6));p.setBrush(socket);p.drawEllipse(QRectF(x-r+3,y-r+3,2*r-6,2*r-6))
            p.setPen(QPen(QColor('#626872'),1))
            for i in range(72):
                a=i*math.pi/36
                p.drawLine(QPointF(x+(r-9)*math.cos(a),y+(r-9)*math.sin(a)),QPointF(x+(r-4)*math.cos(a),y+(r-4)*math.sin(a)))
            cap=QRadialGradient(x+5,y+7,r-12);cap.setColorAt(0,QColor('#272b30'));cap.setColorAt(.7,QColor('#191c21'));cap.setColorAt(1,QColor('#3b4149'))
            p.setBrush(cap);p.setPen(QPen(QColor('#81858d'),1));p.drawEllipse(QRectF(x-r+14,y-r+14,2*r-28,2*r-28))
            p.setPen(QPen(QColor('#4a515b'),.8));p.drawLine(QPointF(x-15,y),QPointF(x+15,y));p.drawLine(QPointF(x,y-15),QPointF(x,y+15))
            p.setPen(QColor('#a0a5ae'));p.drawText(QRectF(x-18,y-12,36,24),Qt.AlignCenter,name)
            if key == self.selected or key == self._hovered:
                p.setPen(QPen(QColor('#6f8aff'),2));p.setBrush(Qt.NoBrush);p.drawEllipse(QRectF(x-r-3,y-r-3,2*r+6,2*r+6))
        # Recessed d-pad foundation behind its four directions.
        d=QPainterPath();d.addRoundedRect(QRectF(263,224,40,104),8,8);d.addRoundedRect(QRectF(230,257,106,38),8,8)
        p.setPen(QPen(QColor('#464a53'),1));p.setBrush(QColor('#12151b'));p.drawPath(d.simplified())
        for key in (0,1,2,3,4,5,7,8):
            x,y,r,name=self.CONTROLS[key]
            fill=QLinearGradient(x,y-r,x,y+r);fill.setColorAt(0,QColor('#3b3e43'));fill.setColorAt(.3,QColor('#282c31'));fill.setColorAt(1,QColor('#1a1d22'))
            p.setBrush(fill);p.setPen(QPen(QColor(self._rim(key)),1.5));p.drawEllipse(QRectF(x-r,y-r,2*r,2*r))
            p.setPen(QPen(QColor('#15181d'),.8));p.drawEllipse(QRectF(x-r+2,y-r+2,2*r-4,2*r-4))
            p.setPen(QColor('#b2b5bc'));p.drawText(QRectF(x-r,y-r,2*r,2*r),Qt.AlignCenter,name)
        for key in (6,9):
            x,y,r,name=self.CONTROLS[key]
            p.save();p.translate(x,y);p.rotate(39 if key==6 else -39)
            p.setBrush(self._linear('#383c42','#171a20',-10,10));p.setPen(QPen(QColor(self._rim(key)),1.3));p.drawRoundedRect(QRectF(-20,-10,40,20),9,9)
            p.setPen(QColor('#9198a2'));p.drawText(QRectF(-20,-10,40,20),Qt.AlignCenter,name);p.restore()
        # Rear controls are diagram callouts beneath the shell, not extra face buttons.
        for key in (18,19):
            x,y,r,name=self.CONTROLS[key]
            p.setPen(QPen(QColor('#3d424e'),.8));p.drawLine(QPointF(x,y-20),QPointF(x,354))
            p.setPen(QPen(QColor(self._rim(key)),1.4));p.setBrush(self._linear('#2e323a','#191c24',378,411));p.drawRoundedRect(QRectF(x-25,y-16,50,32),7,7)
            p.setPen(QColor('#8396ec'));p.drawText(QRectF(x-25,y-16,50,32),Qt.AlignCenter,name)
        p.end()
