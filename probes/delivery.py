"""Exercise project click, export dialog, activity, repeat prevention and preferences."""
import json,sys,tempfile,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from studio.window import Window,Project,Song
from studio.delivery import ExportDialog,QueueDialog,preferences

app=QApplication([])
app.setStyle('Fusion')
out=Path(sys.argv[1])
out.mkdir(exist_ok=True,parents=True)

def wait(fn,timeout=150):
    deadline=time.monotonic()+timeout
    while not fn():
        app.processEvents()
        time.sleep(.01)
        if time.monotonic()>deadline:raise TimeoutError(w.status.text())


def snap(view,name):
    app.processEvents()
    image=view.grab()
    if image.width()>1160:image=image.scaledToWidth(1160,Qt.SmoothTransformation)
    image.save(str(out/(name+'.png')))


def click_project():
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.audio.setMuted(True)
    w.show()
    app.processEvents()
    view=w.recent_list
    QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=view.visualItemRect(view.item(0)).center())
    wait(lambda:w.db and w.features is not None and w.raw.isValid())
    assert '郭采洁' in w.match_label.text()


with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    db=Project(home/'Projects'/'冬日歌会-123456')
    if len(sys.argv)>2:
        data=json.loads(Path(sys.argv[2]).read_text(encoding='utf8'))
        s=Song(**data['song'])
        s.end=min(s.end,s.start+45000)
        src=data['src']
    else:
        s=Song(500,5300,title='爱人呢')
        s.load('[00:00.12]夜晚\n[00:01]灯火\n[00:03]远方','测试')
        src=str(root/'scratch/qc.mp4')
    s.artist=s.automatic_artist='Amber Kuo'
    db.set('source',src)
    db.save([s])
    db.close()
    w=Window(home)
    click_project()
    w.seek(s.start+s.at(0)+1100)
    wait(lambda:w.seek_target is None and w.monitor.image is not None)
    def configure():
        d=app.activeModalWidget()
        assert isinstance(d,ExportDialog) and not d.skip.isChecked()
        d.path.setText(str(home/'已完成的歌切'))
        d.skip.setChecked(True)
        d.quality.setCurrentIndex(1)
        snap(d,'settings')
        QTest.mouseClick(next(b for b in d.findChildren(QPushButton) if b.text()=='开始导出'),Qt.LeftButton)
    QTimer.singleShot(220,configure)
    QTest.mouseClick(w.export_button,Qt.LeftButton)
    assert w.activity.state=='running' and preferences(home)['skip']
    assert len(w.queue)==1
    w.quick_export()
    assert len(w.queue)==1
    wait(lambda:20<=w.activity.percent<100 or not w.current and not w.queue)
    assert w.activity.state=="running"
    snap(w,'busy')
    def check_queue():
        d=app.activeModalWidget()
        assert isinstance(d,QueueDialog)
        snap(d,'queue')
        d.reject()
    QTimer.singleShot(175,check_queue)
    QTest.mouseClick(w.activity,Qt.LeftButton)
    wait(lambda:not w.current and not w.queue)
    _,job,state,path=w.db.history()[0]
    assert state=='completed' and job['bitrate']==25000000 and Path(path).is_file(),(state,path)
    assert w.activity.state=='completed'
    snap(w,'done')
    w.close()
    wait(lambda:not w.isVisible())
    w=Window(home)
    click_project()
    QTest.mouseClick(w.export_button,Qt.LeftButton)
    assert w.queue and w.queue[0][1]['folder']==job['folder']
    w.cancel_job(w.queue[0][0])
    w.ask_again()
    assert not preferences(home)['skip']
    QTimer.singleShot(120,lambda:app.activeModalWidget().reject())
    QTest.mouseClick(w.export_button,Qt.LeftButton)
    assert not w.queue
    w.close()
    wait(lambda:not w.isVisible())
    print('PASS project, dialog, progress, queue, completed, restart, reset')
