"""Build the Windows icon from the workspace waveform mark."""
from PySide6.QtGui import QImage,QPainter,QColor,QPen
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import sys
app=QApplication([])
im=QImage(128,128,QImage.Format_ARGB32)
im.fill(Qt.transparent)
p=QPainter(im)
p.setRenderHint(QPainter.Antialiasing)
p.setBrush(QColor('#007aff'))
p.setPen(Qt.NoPen)
p.drawRoundedRect(2,2,124,124,27,27)
p.setPen(QPen(QColor('#ffffff'),10,Qt.SolidLine,Qt.RoundCap))
for i,h in enumerate((19,45,74,36,61,20)):
    p.drawLine(24+i*16,64-h//2,24+i*16,64+h//2)
p.end()
assert im.save(sys.argv[1])

