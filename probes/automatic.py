"""Opt-in real media + LRCLIB integration. Saves test exports only under the supplied scratch folder."""
import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio.window import QApplication,Window,Qt
from PySide6.QtTest import QTest
from PySide6.QtCore import QMimeData,QUrl,QPoint
from PySide6.QtGui import QDropEvent,QDragEnterEvent
from PySide6.QtWidgets import QPushButton

def run(src,title,folder):
    app=QApplication([])
    app.setStyle('Fusion')
    w=Window(folder)
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.audio.setMuted(True)
    w.show()
    frames=[]
    errors=[]
    w.preview.ready.connect(lambda rev,img:frames.append(rev))
    w.preview.error.connect(errors.append)
    def wait(fn,timeout=60):
        start=time.monotonic()
        while not fn():
            app.processEvents()
            time.sleep(.01)
            if errors or time.monotonic()-start>timeout:
                raise RuntimeError((errors,w.status.text(),w.match_label.text()))
    def shot(name):
        app.processEvents()
        w.grab().scaledToWidth(1180,Qt.SmoothTransformation).save(str(folder/(name+'.png')))
    try:
        app.processEvents()
        mime=QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(Path(src).resolve()))])
        for event in (QDragEnterEvent,QDropEvent):
            app.sendEvent(w,event(QPoint(160,160),Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier))
        wait(lambda:w.song and not w.song.provisional and w.raw.isValid(),360)
        assert w.wave.suggestions and w.fields['title'].isVisible()
        s=w.song
        print('detected',len(w.songs),s.start,s.end,flush=True)
        w.fields['title'].setFocus()
        w.fields['title'].setText(title)
        w.fields['title'].textEdited.emit(title)
        wait(lambda:s.match!='匹配中')
        print(s.match,s.artist,s.vocal,s.album,s.origin,len(s.rows),flush=True)
        assert s.rows and s.album and s.artist and s.vocal=='岁己 SUI' and not w.versions.isVisible()
        wait(lambda:w.rev in frames and w.seek_target is None)
        w.play()
        wait(lambda:w.player.position()>s.start+s.visible()[0][0]+1200)
        w.player.pause()
        shot('matched')
        first=s.at(0)
        w.offset.stepUp()
        wait(lambda:w.rev in frames)
        assert s.at(0)==first+50 and w.db.songs()[0].shift==50
        shot('adjusted')
        assert 'funasr' not in sys.modules
        w.bounds(s.start,min(s.start+max(30000,s.visible()[0][0]+5000),s.end))
        from PySide6.QtCore import QTimer
        QTimer.singleShot(100,lambda:app.activeModalWidget().accept())
        export=w.export_button
        QTest.mouseClick(export,Qt.LeftButton)
        assert w.queue
        wait(lambda:not w.queue and not w.current,300)
        _,_,state,path=w.db.history()[0]
        print(state,path,flush=True)
        assert state=='completed' and Path(path).is_file()
    finally:
        errors.clear()
        w.close()
        wait(lambda:not w.isVisible(),20)

if __name__=='__main__':
    run(sys.argv[1],sys.argv[2],Path(sys.argv[3]).resolve())
