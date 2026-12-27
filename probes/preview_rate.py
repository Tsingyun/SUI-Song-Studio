import sys,time,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from studio.window import Window
from studio import media
import numpy as np
app=QApplication([])
def wait(cond,timeout=20):
    end=time.monotonic()+timeout
    while not cond():
        app.processEvents()
        time.sleep(.002)
        if time.monotonic()>end:raise TimeoutError(str((w.player.position(),w.sink.videoFrame().startTime()/1000,w.raw.startTime()/1000,w.seek_target,len(times),w.status.text())))
with tempfile.TemporaryDirectory() as tmp:
    w=Window(tmp)
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.audio.setMuted(True)
    w.show()
    w.scan=lambda:None
    times=[]
    w.preview.ready.connect(lambda rev,img:times.append((rev,time.monotonic())))
    try:
        w.import_source(sys.argv[1])
        wait(lambda:len(times)>0)
        s=w.song
        s.start=int(sys.argv[2])
        s.end=s.start+30000
        s.anchor=s.start
        s.load('\n'.join(f"[00:{i:02}.000]测试时间轴 · {i}" for i in range(0,30,2)),'test')
        w.save()
        w.seek(s.start)
        wait(lambda:times[-1][0]==w.rev and abs(w.raw.startTime()/1000-s.start)<100)
        w.play()
        wait(lambda:w.player.position()>s.start+1200)
        times.clear()
        start=time.monotonic()
        wait(lambda:time.monotonic()-start>5)
        w.player.pause()
        print('fps',len(times)/5,'gap p95 ms',np.percentile(np.diff([x[1] for x in times]),95)*1000,flush=True)
        wait(lambda:False if not times else time.monotonic()-times[-1][1]>.4)
        seeks=[]
        for ms in [12000,1000,17000,4000,21000,10000,6000,13000,2000,9000]:
            t=s.start+ms
            times.clear()
            begin=time.monotonic()
            print("seek from",w.player.position(),w.raw.startTime()/1000,"to",t,w.raw.pixelFormat(),flush=True)
            w.seek(t)
            wait(lambda:times and abs(w.raw.startTime()/1000-t)<100,2)
            print('seek offset',w.raw.startTime()/1000-t,flush=True)
            seeks.append((time.monotonic()-begin)*1000)
        print('seek p95',np.percentile(seeks,95),flush=True)
    finally:
        w.close()
        wait(lambda:not w.isVisible())

