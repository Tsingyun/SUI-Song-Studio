import numpy as np
from PySide6.QtCore import Qt,Signal,QRectF,QPointF
from PySide6.QtGui import QColor,QPainter,QPen
from PySide6.QtWidgets import QWidget,QToolTip
from .domain import stamp


class Wave(QWidget):
    seek=Signal(int)
    changing=Signal(int,int)
    bounds=Signal(int,int)
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(112)
        self.setMaximumHeight(175)
        self.setMouseTracking(True)
        self.data=np.array([])
        self.pos=0
        self.length=self.span=1
        self.left=0
        self.drag=None
        self.a=self.b=self.anchor=0
        self.suggestions=[]

    def fit(self):
        padding=max(1000,(self.b-self.a)//8)
        self.span=min(self.length,self.b-self.a+2*padding)
        self.left=max(0,min(self.length-self.span,self.a-padding))
        self.update()

    def region(self,start,end,anchor=None):
        self.anchor=start if anchor is None else anchor
        self.a,self.b=start,end
        self.update()

    def at(self,x):
        return min(self.length,max(0,int(self.left+self.span*x/max(1,self.width()))))

    def x(self,t):
        return round((t-self.left)*self.width()/self.span)

    def follow(self,t):
        self.pos=t
        if self.drag is None and not self.left<=t<=self.left+self.span:
            self.left=max(0,min(self.length-self.span,t-self.span//3))
        self.update()

    def zoom(self,scale,ratio=.5):
        span=min(self.length,max(1000,int(self.span*scale)))
        self.left=max(0,min(self.length-span,int(self.left+(self.span-span)*ratio)))
        self.span=span
        self.update()

    def wheelEvent(self,event):
        if event.modifiers()&Qt.ShiftModifier:
            self.left=max(0,min(self.length-self.span,self.left-int(event.angleDelta().y()*self.span/800)))
            self.update()
        else:
            self.zoom(.72 if event.angleDelta().y()>0 else 1/.72,event.position().x()/self.width())

    def mousePressEvent(self,e):
        x=e.position().x()
        self.drag='a' if abs(x-self.x(self.a))<9 else 'b' if abs(x-self.x(self.b))<9 else 'p'
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self,e):
        x=e.position().x()
        self.setCursor(Qt.SizeHorCursor if min(abs(x-self.x(self.a)),abs(x-self.x(self.b)))<9 else Qt.CrossCursor)
        if not self.drag:
            QToolTip.showText(e.globalPosition().toPoint(),stamp(self.at(x)),self)
            return
        t=self.at(x)
        if self.drag=='a':
            self.a=max(0,min(t,self.b-500))
            t=self.a
        if self.drag=='b':
            self.b=min(self.length,max(t,self.a+500))
            t=self.b
        if self.drag in ("a","b"):self.changing.emit(self.a,self.b)
        self.seek.emit(t)
        self.update()

    def mouseReleaseEvent(self,e):
        if self.drag in ('a','b'):
            self.bounds.emit(self.a,self.b)
        self.drag=None

    def paintEvent(self,event):
        p=QPainter(self)
        w,h=self.width(),self.height()
        p.fillRect(self.rect(),QColor('#f6f7f9'))
        if self.length<=1:
            p.setPen(QColor('#8694a9'))
            p.drawText(self.rect(),Qt.AlignCenter,'导入录播后，在此拖动切点 · 滚轮缩放')
            return
        a,b=self.x(self.a),self.x(self.b)
        top=30
        p.fillRect(a,top,b-a,h-top,QColor('#deedff'))
        step=next((n for n in [100,250,500,1000,2000,5000,10000,15000,30000,60000,120000,300000,600000,1800000]
                   if n*w/self.span>=90),3600000)
        font=p.font()
        font.setFamily('Consolas')
        font.setPixelSize(12)
        p.setFont(font)
        for t in range((self.left//step)*step,self.left+self.span,step):
            x=self.x(t)
            p.setPen(QColor('#d7dce5'))
            p.drawLine(x,19,x,h)
            for j in range(1,5):
                xx=self.x(t+step*j//5)
                p.drawLine(xx,21,xx,25)
            p.setPen(QColor('#666d7b'))
            if 0<=x<w-53:p.drawText(x+3,15,stamp(t) if step<1000 else stamp(t)[:-4])
        for x,y,*_ in self.suggestions:
            p.fillRect(self.x(x),26,max(2,self.x(y)-self.x(x)),2,QColor('#e19b37'))
        mid=(h+top)//2
        if len(self.data):
            lo=self.left//10
            hi=min(len(self.data),(self.left+self.span)//10+1)
            if hi>lo:
                data=self.data[lo:hi]
                stride=max(1,int(self.span/(10*w)))
                peaks=np.maximum.reduceat(data,np.arange(0,len(data),stride))
                for i,v in enumerate(peaks):
                    x=self.x((lo+i*stride)*10)
                    y=max(1,round(float(v)**.65*(h-top-8)*.5))
                    p.setPen(QColor('#3981da' if a<=x<b else '#95a5bc'))
                    p.drawLine(x,mid-y,x,mid+y)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for x,sign in [(a,1),(b,-1)]:
            p.fillRect(x-1,top,2,h-top,QColor('#1264cb'))
            p.setBrush(QColor('#1264cb'))
            p.drawRoundedRect(QRectF(x-5+sign*4,top,10,23),3,3)
            p.fillRect(x+sign*4,top+6,1,11,QColor('white'))
        zero=self.x(self.anchor)
        p.setBrush(QColor('#118566'))
        p.fillRect(zero-1,h-20,2,20,QColor('#118566'))
        p.drawPolygon([QPointF(zero,h-20),QPointF(zero+13,h-20),QPointF(zero+9,h-15),QPointF(zero+13,h-10),QPointF(zero,h-10)])
        x=self.x(self.pos)
        p.setBrush(QColor('#eb483e'))
        p.fillRect(x-1,21,2,h-21,QColor('#eb483e'))
        p.drawPolygon([QPointF(x-6,16),QPointF(x+6,16),QPointF(x+6,22),QPointF(x,28),QPointF(x-6,22)])
        p.end()
