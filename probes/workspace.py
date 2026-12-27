"""UI regression with a temporary project. No model, network or published output."""
from pathlib import Path
import sys,tempfile,os,json,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication,QDialog,QLineEdit,QFileDialog
from PySide6.QtTest import QTest
from studio.window import Window,Song,Project
from studio.controls import Choice
from studio.domain import stamp

app=QApplication([])
app.styleHints().setColorScheme(Qt.ColorScheme.Light)
app.setStyle('Fusion')
out=Path(sys.argv[1])
out.mkdir(exist_ok=True,parents=True)

def shot(name,widget):
    app.processEvents()
    im=widget.grab()
    if im.width()>1390:im=im.scaledToWidth(1390,Qt.SmoothTransformation)
    assert im.save(str(out/(name+'.png')))

def capture(name):
    def on_show():
        d=app.activeModalWidget()
        if not isinstance(d,QDialog):raise RuntimeError(name)
        shot(name,d)
        if name=='export':
            c=d.findChildren(Choice)[0]
            c.showPopup()
            app.processEvents()
            shot('choice',c.view().window())
            c.hidePopup()
        d.reject()
    QTimer.singleShot(85,on_show)

with tempfile.TemporaryDirectory() as temp:
    for i in range(3):
        db=Project(Path(temp)/'Projects'/('冬日歌会 '+str(i+1)+'-demo'))
        db.close()
    w=Window(temp)
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.resize(1460,900)
    w.show()
    try:
        shot('start',w)
        w.db=Project(Path(temp)/'demo')
        w.src='demo.mp4'
        w.db.set('sha','test')
        w.meta={'length':3600000,'width':1920,'height':1080,'fps':'60'}
        w.wave.length=w.wave.span=3600000
        w.songs=[Song(150000+i*240000,355000+i*240000,title=x) for i,x in enumerate(
            ['星夜来信','Before the Tide','雨后的车站','きらめく街','风的方向','很长的歌曲名和版本号测试'*5])]
        w.pages.setCurrentIndex(1)
        w.enable(True)
        w.relist(0)
        w.project_name.setText('冬日歌会')
        w.info.setText('1920 × 1080    ·    H.264    ·    60:00')
        w.tracks.blockSignals(True)
        w.tracks.addItems(['音轨 1','音轨 2'])
        w.tracks.blockSignals(False)
        w.cancel_scan()
        w.setFocus()
        w.fields['title'].setText('星夜来信 - SUI')
        w.online.setChecked(False)
        w.commit_fields()
        assert (w.song.title,w.song.artist)==('星夜来信','SUI')
        assert not w.export_button.isEnabled()
        shot('meta',w)
        path=Path(temp)/'test.lrc'
        path.write_text('\n'.join(f'[{stamp(1200+4200*i)}]第 {i+1} 行歌词测试' for i in range(40)),encoding='utf8')
        w.load_file(path)
        assert w.table.isVisible() and len(w.song.rows)==40
        assert w.fields['title'].isVisible() and w.export_button.isEnabled()
        w.full_preview()
        assert w.isFullScreen() and not w.inspector.isVisible()
        w.exit_preview()
        assert w.inspector.isVisible()
        first=w.song
        w.integrate([(1700000,1840000,'新片段')])
        assert w.song is first and len(w.songs)==7
        w.integrate([(1700010,1840220,'重检')],True)
        assert len(w.songs)==7
        w.list.setCurrentRow(6)
        w.bounds(1700234,1840000)
        w.restore_cut.click()
        assert w.song.start==1700000
        w.list.setCurrentRow(0)
        w.wave.data=np.random.default_rng(123).uniform(.01,.9,360000)
        w.wave.fit()
        w.follow(190000)
        w.table.setCurrentCell(3,1)
        w.table.editItem(w.table.item(3,1))
        app.processEvents()
        edit=w.table.findChild(QLineEdit)
        assert edit is not None
        edit.setText('听见海浪')
        QTest.keyClick(edit,Qt.Key_Return)
        app.processEvents()
        assert w.song.rows[3].text=='听见海浪'
        shot('lyrics',w)
        w.db.enqueue(dict(song=w.song.data(),height=1080,fps=30,folder='C:/output'))
        capture('queue')
        w.history()
        capture('paste')
        w.paste()
        capture('export')
        w.export_dialog()
        assert not w.queue
        capture('framing')
        w.framing()
        w.resize(1050,680)
        shot('small',w)
        assert w.table.height()>85 and w.monitor.width()>340
        assert w.fields['title'].isVisible()
        from studio import lyrics
        library=Path(temp)/'assets.sqlite'
        lyrics.search('星夜','','',205,False,library)
        for artist in ['甲歌手','乙歌手']:
            lyrics.remember(library,dict(title='星夜',artist=artist,album='星光',duration=205,
                raw='[00:01]星\n[00:03]光\n[00:06]雨',origin=artist))
        w.list.setCurrentRow(1)
        w.fields['title'].setText('星夜')
        w.commit_fields()
        deadline=time.monotonic()+5
        while w.song.match=='匹配中' and time.monotonic()<deadline:
            app.processEvents()
            time.sleep(.01)
        assert w.versions.isVisible() and w.versions.count()==2 and not w.song.rows
        shot('ambiguity',w)
        w.select_version(1)
        assert len(w.song.rows)==3 and w.song.artist=='乙歌手' and w.song.album=='星光'
        w.undo(-1)
        assert not w.song.rows
        w.undo(1)
        assert w.song.artist=='乙歌手' and w.song.at(0)==1000
        from studio.alignment import review_changes
        from PySide6.QtWidgets import QTableWidget
        def accept_subset():
            dlg=app.activeModalWidget()
            dlg.findChild(QTableWidget).item(1,0).setCheckState(Qt.Unchecked)
            dlg.accept()
        QTimer.singleShot(100,accept_subset)
        assert review_changes(w,w.song,[(0,1010,1),(1,3030,0)])==[(0,1010,1)]
        print('PASS',w.size(),w.wave.size())
    finally:
        w.close()
        limit=time.monotonic()+8
        while w.isVisible() and time.monotonic()<limit:QTest.qWait(20)
