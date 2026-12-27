"""Check same-title independent export, cancellation and cache after reopen."""
import time,tempfile,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from studio.window import Window
from studio.domain import Song
from studio.media import digest

app=QApplication([])
def wait(cond):
    end=time.monotonic()+180
    while not cond():
        app.processEvents()
        time.sleep(.02)
        if time.monotonic()>end:raise TimeoutError(w.status.text())

with tempfile.TemporaryDirectory() as home:
    w=Window(home)
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.audio.setMuted(True)
    w.show()
    w.import_source(str(root/'scratch/qc.mp4'))
    wait(lambda:w.db and w.db.get('sha'))
    db=w.db.path
    sha=w.db.get('sha')
    songs=[Song(start,start+3000,title='重复',cover=500) for start in (1000,6000)]
    for s in songs:s.load('[00:00.120]星光\n[00:01.000]海浪','test')
    w.songs=songs
    w.db.save(songs)
    w.relist(0)
    def queue(s):
        w.enqueue(dict(src=w.src,track=0,song=s.data(),height=1080,fps=30,bitrate=16000000,
                       encoder='auto',folder=home,hash=sha))
    for s in songs:queue(s)
    wait(lambda:not w.queue and not w.current)
    first=Path(home)/'重复.mp4'
    old=digest(first)
    assert (Path(home)/'重复 (2).mp4').is_file()
    songs[1].shift=10
    w.save()
    queue(songs[1])
    wait(lambda:w.current)
    w.cancel_job(w.current[0])
    wait(lambda:not w.current)
    assert w.db.history()[0][2]=='cancelled',w.db.history()[0]
    queue(songs[1])
    wait(lambda:not w.queue and not w.current)
    assert digest(first)==old and (Path(home)/'重复 (3).mp4').is_file()
    # Kill only the fresh test worker, never an unrelated instance.
    queue(songs[1])
    wait(lambda:w.current)
    child=w.current[2]
    child.kill()
    wait(lambda:not w.current)
    assert w.db.history()[0][2]=='failed'
    assert digest(first)==old
    w.close()
    wait(lambda:not w.isVisible())
    w=Window(home)
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.audio.setMuted(True)
    w.show()
    w.open_project(str(db))
    wait(lambda:w.db and w.features is not None)
    assert w.songs==songs and len(w.db.history())==5
    print([r[2] for r in w.db.history()])
    w.close()
    wait(lambda:not w.isVisible())

