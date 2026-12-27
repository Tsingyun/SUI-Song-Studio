"""Shared light appearance and original line symbols in 24-point coordinates."""
from PySide6.QtCore import Qt,QSize,QByteArray
from PySide6.QtGui import QIcon,QPixmap
from PySide6.QtWidgets import QPushButton,QMenu

STYLE="""
QWidget {color:#20232a; font:14px "Microsoft YaHei UI";selection-background-color:#2078e1;selection-color:#fff;}
QMainWindow,QDialog,QWidget#paper,QWidget#panel {background:#fff;}
QWidget#bar {background:#fafafc;border-bottom:1px solid #d8dbe0;}
QWidget#sidebar {background:#f2f3f6;}
QWidget#viewer {background:#f8f9fb;}
QWidget#timeline {background:white;border-top:1px solid #d8dbe1;}
QWidget#footer {background:#fafafb;border-top:1px solid #e5e6e9;}
QLabel {background:transparent;}
QLabel#count,QLabel#dim {font-size:12px;color:#696f7b;}
QLabel#head {font-weight:600;font-size:15px;}
QLabel#project {font-size:15px;font-weight:600;}
QLabel#time {font:600 16px "Consolas";color:#252a34;}
QLabel#hero {font:600 29px "Segoe UI";}
QLabel#caption {font-weight:600;font-size:13px;color:#5b606b;}
QPushButton {background:#eff0f3;border:1px solid transparent;border-radius:7px;padding:6px 12px;font-size:13px;}
QPushButton:hover {background:#e4e6eb;}
QPushButton:pressed {background:#d8dbe1;}
QPushButton#quiet,QPushButton#symbol,QPushButton#link {padding:6px;color:#373d48;background:transparent;}
QPushButton#link {color:#0667d0;}
QPushButton#quiet:hover,QPushButton#symbol:hover,QPushButton#link:hover {background:#e8eaee;}
QPushButton#quiet:checked,QPushButton#symbol:checked {color:#006ad6;background:#dcecff;}
QPushButton#main {color:#fff;font-weight:600;background:#1377eb;padding:7px 17px;}
QPushButton#main:hover {background:#076add;}
QPushButton#main:pressed {background:#005cc3;}
QPushButton:focus {border:1px solid #509eff;}
QPushButton:disabled {color:#a2a6ae;}
QPushButton#main:disabled {color:white;background:#9db6d6;}
QPushButton#link:disabled {color:#9299a5;}
QPushButton::menu-indicator {image:none;width:0;}
QWidget#segments {background:#e9ebef;border-radius:9px;}
QPushButton#segment {background:transparent;color:#5f6470;border-radius:6px;padding:3px 10px;}
QPushButton#segment:hover {background:#f3f4f6;}
QPushButton#segment:checked {color:#1d2129;background:#fff;font-weight:600;}
QMenu {background:white;border:1px solid #d2d5db;border-radius:8px;padding:5px;}
QMenu::item {padding:8px 29px 8px 13px;border-radius:5px;}
QMenu::item:selected {background:#1476ec;color:white;}
QLineEdit,QPlainTextEdit,QSpinBox {background:#f4f5f7;padding:6px 9px;border:1px solid #e1e3e9;border-radius:7px;}
QLineEdit:focus,QPlainTextEdit:focus,QSpinBox:focus {border:1px solid #2588f0;background:white;}
QComboBox {padding:4px 20px 4px 8px;border:none;}
QComboBox QAbstractItemView {background:white;border:1px solid #dcdfe5;outline:none;padding:4px;}
QComboBox QAbstractItemView::item {height:32px;padding-left:8px;border-radius:5px;}
QComboBox QAbstractItemView::item:selected {background:#e0eeff;color:#15579d;}
QFrame#rule,QSplitter::handle {background:#dcdfe4;}
QSplitter::handle:hover {background:#79b6ff;}
QListWidget,QTableWidget {border:none;background:transparent;outline:none;}
QListWidget::item {padding:9px 8px;margin:1px;border-radius:6px;}
QListWidget::item:selected {background:#e1eeff;color:#0957b2;}
QTableWidget::item {padding:4px;border-bottom:1px solid #eff0f3;}
QTableWidget::item:selected {background:#e7f1ff;color:#125dad;}
QTableWidget QLineEdit {padding:1px;border-radius:3px;}
QHeaderView::section {background:white;color:#737884;border:none;border-bottom:1px solid #dfe2e7;font-size:12px;padding:6px;}
QScrollBar:vertical {width:8px;background:transparent;}
QScrollBar::handle:vertical {background:#c6cad2;min-height:24px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QProgressBar {border:none;background:#e2e4e8;max-height:4px;border-radius:2px;}
QProgressBar::chunk {background:#1476ec;border-radius:2px;}
QToolTip {background:#fff;border:1px solid #e2e4e8;color:#282b33;padding:6px;}
"""

PATHS={
'right':'M5 4H19Q22 4 22 7V17Q22 20 19 20H5Q2 20 2 17V7Q2 4 5 4 M15 4V20',
'fit':'M3 5V19 M21 5V19 M6 12H18 M9 9L6 12L9 15 M15 9L18 12L15 15',
'import':'M12 2V15 M7 10L12 15L17 10 M3 15V21H21V15',
'side':'M5 4H19Q22 4 22 7V17Q22 20 19 20H5Q2 20 2 17V7Q2 4 5 4 M9 4V20 M5 8H6 M5 11H6',
'open':'M2 18V6Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18 M2 10H22',
'plus':'M5 12H19 M12 5V19','minus':'M5 12H19',
'undo':'M8 4L3 9L8 14 M3 9H15C23 9 23 20 15 20H11',
'redo':'M16 4L21 9L16 14 M21 9H9C1 9 1 20 9 20H13',
'more':'M5 12h.1 M12 12h.1 M19 12h.1',
'queue':'M9 6H21 M9 12H21 M9 18H21 M3 6H4 M3 12H4 M3 18H4',
'play':'M6 4Q6 2 8 3L21 11Q22 12 21 13L8 21Q6 22 6 20Z',
'pause':'M6 4H10V20H6Z M14 4H18V20H14Z',
'prev':'M5 4V20 M19 5L8 12L19 19Z',
'next':'M19 4V20 M5 5L16 12L5 19Z',
'loop':'M16 2L20 6L16 10 M20 6H8Q3 6 3 11 M8 22L4 18L8 14 M4 18H16Q21 18 21 13',
'crop':'M3 9V4H9 M15 4H21V9 M21 15V20H15 M9 20H3V15 M8 12A4 4 0 1 0 16 12A4 4 0 1 0 8 12',
'export':'M12 15V2 M7 7L12 2L17 7 M5 10H3V21H21V10H19',
'search':'M3 10A7 7 0 1 0 17 10A7 7 0 1 0 3 10 M15 15L21 21',
'music':'M9 17V6L20 3V15 M9 17A3.5 3 0 1 1 9 16.9 M20 15A3.5 3 0 1 1 20 14.9',
'wave':'M3 10V14 M7 6V18 M12 2V22 M17 7V17 M21 10V14',
'flag':'M5 21V3L19 3L16 8L19 13H5',
'cut':'M3 6A3 3 0 1 0 9 6A3 3 0 1 0 3 6 M3 18A3 3 0 1 0 9 18A3 3 0 1 0 3 18 M8 8L21 20 M8 16L21 4'
}

def icon(name,color='#34363e'):
    width=3.6 if name=='more' else 1.85
    fill=color if name in ('play','pause') else 'none'
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 24 24"><path d="{PATHS[name]}" fill="{fill}" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix=QPixmap()
    if not pix.loadFromData(QByteArray(svg.encode()),'SVG'):raise RuntimeError('缺少 SVG 图标插件')
    return QIcon(pix)


def action(name,title,fn=None,text='',kind='symbol',size=18):
    b=QPushButton(text)
    b.setObjectName(kind)
    b.setAccessibleName(title)
    b.setToolTip(title)
    b.setCursor(Qt.PointingHandCursor)
    if fn:b.clicked.connect(lambda:fn())
    b.setIcon(icon(name,'white' if kind=='main' else '#24252b'))
    b.setIconSize(QSize(size,size))
    if not text:b.setFixedSize(size+14,size+14)
    return b


def menu(title,entries):
    b=action('more',title)
    m=QMenu(b)
    for text,fn in entries:
        m.addAction(text).triggered.connect(lambda _,f=fn:f())
    b.setMenu(m)
    return b
