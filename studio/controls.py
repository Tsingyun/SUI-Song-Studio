"""Workspace controls. Keep Qt focus, input methods and keyboard navigation."""
from PySide6.QtCore import Qt,QSize,QRect,QPoint
from PySide6.QtGui import QPainter,QColor,QPen,QFont,QFontMetrics
from PySide6.QtWidgets import (QComboBox,QListView,QStyledItemDelegate,QStyle,QWidget,QHBoxLayout,
    QPushButton,QButtonGroup,QSpinBox,QCheckBox,QAbstractItemView,QLabel,QSizePolicy)
from .design import icon


class Choice(QComboBox):
    def __init__(self):
        super().__init__()
        self.setView(QListView())
        self.setMinimumHeight(34)
        self.view().setSpacing(1)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self,e):
        if self.view().isVisible():super().wheelEvent(e)
        else:e.ignore()

    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor('#f0f1f4' if not self.underMouse() else '#e7e9ed'))
        p.setPen(QPen(QColor('#2783ec'),1.5) if self.hasFocus() else Qt.NoPen)
        p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),7,7)
        p.setPen(QColor('#22252b'))
        text=self.fontMetrics().elidedText(self.currentText(),Qt.ElideRight,self.width()-37)
        p.drawText(self.rect().adjusted(11,0,-24,0),Qt.AlignVCenter|Qt.AlignLeft,text)
        x,y=self.width()-16,self.height()//2
        p.setPen(QPen(QColor('#555a65'),1.6,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        for sign in [-1,1]:
            p.drawPolyline([QPoint(x-3,y+2*sign),QPoint(x,y+5*sign),QPoint(x+3,y+2*sign)])
        p.end()


class FieldNumber(QSpinBox):
    def __init__(self):
        super().__init__()
        self.setButtonSymbols(QSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight)
        self.setKeyboardTracking(False)
        self.setMinimumHeight(32)

    def wheelEvent(self,e):
        if self.hasFocus():super().wheelEvent(e)
        else:e.ignore()


class Toggle(QCheckBox):
    def __init__(self,text):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(26)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text())+47,28)

    def hitButton(self,point):return self.rect().contains(point)

    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        y=self.height()//2
        p.setPen(QPen(QColor('#76aff4'),2) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor('#1476ec' if self.isChecked() else '#bfc2ca'))
        p.drawRoundedRect(2,y-9,32,18,9,9)
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.white)
        p.drawEllipse(18 if self.isChecked() else 4,y-7,14,14)
        p.setPen(QColor('#353943'))
        p.drawText(self.rect().adjusted(42,0,0,0),Qt.AlignVCenter|Qt.AlignLeft,self.text())
        p.end()


class Segments(QWidget):
    def __init__(self,labels,change):
        super().__init__()
        self.setObjectName('segments')
        self.setAttribute(Qt.WA_StyledBackground,True)
        self.group=QButtonGroup(self)
        line=QHBoxLayout(self)
        line.setSpacing(2)
        line.setContentsMargins(3,3,3,3)
        for i,name in enumerate(labels):
            b=QPushButton(name)
            b.setCheckable(True)
            b.setObjectName('segment')
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(29)
            self.group.addButton(b,i)
            line.addWidget(b,1)
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(change)

    def select(self,i):
        self.group.button(i).click()


class ClipDelegate(QStyledItemDelegate):
    def __init__(self,view,detected=False):
        super().__init__(view)
        self.detected=detected
        self.glyph=icon('music','#4871a6')
        self.active=icon('wave','#096ada')

    def sizeHint(self,option,index):
        return QSize(135,53 if self.detected else (82 if index.data().count('\n')>1 else 62))

    def paint(self,p,opt,index):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        selected=bool(opt.state & QStyle.State_Selected)
        hover=bool(opt.state & QStyle.State_MouseOver)
        r=opt.rect.adjusted(0,2,0,-2)
        p.setPen(Qt.NoPen)
        if selected or hover:
            p.setBrush(QColor('#d9e8fe' if selected else '#e7e9ee'))
            p.drawRoundedRect(r,8,8)
        first,_,second=index.data().partition('\n')
        x=r.x()+10
        y=r.center().y()
        if not self.detected:
            number,_,first=first.partition('   ')
            p.setPen(QColor('#096ada' if selected else '#767d8a'))
            p.drawText(QRect(x,y-30,22,21),Qt.AlignVCenter|Qt.AlignLeft,number)
            x+=27
        lines=[first.strip(),*second.strip().splitlines()]
        for i,line in enumerate(lines):
            font=QFont(opt.font)
            font.setPixelSize(12 if i else 14)
            font.setWeight(QFont.Normal if i else QFont.DemiBold)
            p.setFont(font)
            p.setPen(QColor(('#36669c' if i else '#0957b2') if selected else ('#696e79' if i else '#252832')))
            box=QRect(x,y-len(lines)*10+i*21,r.right()-x-7,21)
            p.drawText(box,Qt.AlignVCenter|Qt.AlignLeft,QFontMetrics(font).elidedText(line,Qt.ElideRight,box.width()))
        p.restore()


def clip_list(view,detected=False):
    view.setMouseTracking(True)
    view.setItemDelegate(ClipDelegate(view,detected))
    view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    view.setUniformItemSizes(True)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    view.setObjectName('clips')
