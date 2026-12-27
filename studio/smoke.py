"""Explicit end-to-end probe. All projects and outputs are temporary."""
from pathlib import Path
import tempfile,time,traceback
from PySide6.QtCore import Qt
from .window import Window

def run(app,src,report):
    from .tracking import head_box
    import numpy as np
    assert head_box(np.zeros((100,100,3),'u1')) is None
    report=Path(report)
    errors=[]
    def wait(condition,timeout=30):
        deadline=time.monotonic()+timeout
        while not condition():
            app.processEvents()
            time.sleep(.01)
            if errors or time.monotonic()>deadline:
                raise RuntimeError(str(errors)+w.status.text())
    with tempfile.TemporaryDirectory() as home:
        w=Window(home)
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.audio.setMuted(True)
        w.preview.error.connect(errors.append)
        w.show()
        try:
            app.processEvents()
            w.grab().scaledToWidth(850,Qt.SmoothTransformation).save(str(report.with_suffix('.start.png')))
            w.import_source(src)
            wait(lambda:w.db and w.db.get('sha') and w.raw.isValid())
            w.song.title='星夜来信'
            w.song.artist='SUI'
            w.song.end=5400
            w.song.load('[00:00.120]听见海浪\n[00:01.600]沿着星光去远方 | Follow the stars\n[00:04.100]夜空に','测试')
            w.save()
            w.relist(0)
            w.table.item(0,1).setText('修改')
            assert w.song.rows[0].text=='修改'
            w.undo(-1)
            assert w.song.rows[0].text=='听见海浪'
            w.jump_line(1,0)
            w.play()
            wait(lambda:w.player.position()>2200 and w.monitor.image is not None)
            w.player.pause()
            ready=[]
            w.preview.ready.connect(lambda rev,img:ready.append(rev))
            w.refresh_frame()
            wait(lambda:w.rev in ready)
            app.processEvents()
            assert w.mode.isChecked() and w.monitor.image.width()==1920
            w.grab().scaledToWidth(1150,Qt.SmoothTransformation).save(str(report.with_suffix('.png')))
            # Both variants use the same input timing. Exercise bundled shaders.
            before=w.song.lrc()
            w.styles.select(1)
            wait(lambda:w.rev in ready)
            assert w.song.style=='B' and w.song.lrc()==before
            w.styles.select(0)
            wait(lambda:w.rev in ready)
            assert w.song.style=='A' and w.song.lrc()==before
            w.mark_line()
            w.undo(-1)
            w.seek(2200)
            w.split_song()
            assert len(w.songs)==2 and w.songs[0].id!=w.songs[1].id
            w.undo(-1)
            assert len(w.songs)==1
            w.enqueue(dict(src=w.src,track=0,song=w.song.data(),height=1080,fps=30,bitrate=16000000,
                           encoder='cpu',folder=home,hash=w.db.get('sha')))
            wait(lambda:not w.queue and not w.current,180)
            _,_,state,detail=w.db.history()[0]
            if state!='completed':
                raise RuntimeError(str(detail)+str([f.read_text(errors='replace')[-900:] for f in Path(home).rglob('*.log')]))
            report.write_text('PASS '+str(Path(detail).stat().st_size),encoding='utf8')
        except Exception:
            report.write_text(traceback.format_exc(),encoding='utf8')
            raise
        finally:
            errors.clear()
            w.close()
            wait(lambda:not w.isVisible(),15)
            w.player.setSource(type(w.player.source())())
            app.processEvents()
