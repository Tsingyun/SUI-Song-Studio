"""Run on Windows with QT_SCALE_FACTOR 1 and 2."""
from PySide6.QtWidgets import QApplication
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtCore import QTimer
from PySide6.QtMultimedia import QMediaPlayer
import moderngl

class Surface(QOpenGLWidget):
    def initializeGL(self):
        self.gl=moderngl.create_context(require=330)

    def paintGL(self):
        self.gl.detect_framebuffer(self.defaultFramebufferObject()).clear(.25,.5,.75,1)

app=QApplication([])
player=QMediaPlayer()
s=Surface()
s.resize(360,200)
s.show()
QTimer.singleShot(300, app.quit)
app.exec()
im=s.grabFramebuffer()
print(s.devicePixelRatioF(), im.size(), im.pixelColor(1,1).getRgb(),s.gl.info["GL_RENDERER"])
assert im.width()==round(360*s.devicePixelRatioF()) and 120<im.pixelColor(0,0).green()<135
s.close()

