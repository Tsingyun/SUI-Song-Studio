import copy
from fractions import Fraction
from pathlib import Path
import json
import os
import subprocess
import sys
import threading
import time
import traceback
import numpy as np
from PySide6.QtCore import Qt, QTimer, QUrl, QThread, Signal, QStandardPaths
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput,QVideoSink,QVideoFrame
from PySide6.QtWidgets import (QMainWindow,QDialog,QFileDialog,QMessageBox,QInputDialog,
    QComboBox,QSpinBox,QDialogButtonBox,QVBoxLayout,QFormLayout,QListWidget,QTableWidgetItem,
    QAbstractItemView,QLineEdit,QPlainTextEdit,QCheckBox,QApplication)
from . import media,lyrics,ui,detection,delivery
from .domain import uid,Song,Line,stamp,ms_of,frame_ms
from .store import Project
from .preview import Preview
from .resources import commit_mib
from .ui import label,row,button
from .controls import Choice,FieldNumber,Toggle


class Task(QThread):
    result=Signal(object)
    progress=Signal(int,str)
    partial=Signal(object)
    segments=Signal(object)
    failed=Signal(str)
    def __init__(self,fn):
        super().__init__()
        self.fn=fn

    def run(self):
        try:
            self.result.emit(self.fn(self))
        except InterruptedError:
            self.failed.emit('已取消')
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)


def form(parent,title,items):
    d=QDialog(parent)
    d.setWindowTitle(title)
    d.setMinimumWidth(460)
    d.setWindowFlag(Qt.WindowContextHelpButtonHint,False)
    v=QFormLayout(d)
    v.setContentsMargins(24,20,24,22)
    v.setVerticalSpacing(15)
    v.setHorizontalSpacing(23)
    v.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    v.addRow(label(title,'head'))
    for name,widget in items:
        if name:
            caption=label(name,'dim')
            caption.setBuddy(widget)
            v.addRow(caption,widget)
        else:v.addRow(widget)
    buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    buttons.accepted.connect(d.accept)
    buttons.rejected.connect(d.reject)
    buttons.button(QDialogButtonBox.Ok).setText('选择目录…' if '导出设置' in title else '确认')
    buttons.button(QDialogButtonBox.Ok).setObjectName('main')
    buttons.button(QDialogButtonBox.Cancel).setText('取消')
    v.addRow(buttons)
    result=d.exec()
    # Callers read fields after the dialog closes. Transfer ownership back
    # before Qt destroys the layout and its child widgets.
    for _,widget in items:
        widget.setParent(None)
    d.deleteLater()
    return result


def spin(lo,hi,value):
    w=FieldNumber()
    w.setRange(lo,hi)
    w.setValue(value)
    return w


def combo(values):
    w=Choice()
    w.addItems(values)
    return w


from .workflow import Workflow,query_text

class Window(Workflow,QMainWindow):
    def __init__(self,home=None):
        super().__init__()
        self.home=Path(home or QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
        self.home.mkdir(parents=True,exist_ok=True)
        self.db=None
        self.songs=[]
        self.meta={}
        self.threads=[]
        self.requests={}
        self.options={}
        self.cover_requests={}
        self.cover_seen={}
        self.generation=0
        self.rev=0
        self.queue=[]
        self.jobs_version=0
        self.active_title=""
        self.last_export=None
        self.cancelling=False
        self.current=None
        self.preview_suspended=False
        self.scanner=None
        self.raw=QVideoFrame()
        self.seek_serial=0
        self.seek_target=None
        self.highlight=-1
        self.line_times=[]
        self.audition=None
        self.cover_start=None
        self.session=0
        self.updating=False
        self.loading=False
        self.last_submit=0
        self.completed={}
        self.dismissed=[]
        self.features=None
        self.preview_song=None
        self.player=QMediaPlayer(self)
        self.audio=QAudioOutput(self)
        self.sink=QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.player.setAudioOutput(self.audio)
        self.player.errorOccurred.connect(lambda err,msg:self.message('播放失败 · '+msg))
        self.sink.videoFrameChanged.connect(self.got_frame)
        ui.build(self)
        self.player.mediaStatusChanged.connect(self.media_ready)
        self.recent.setVisible((self.home/'recent').is_file())
        self.online.setToolTip('匹配歌词和封面时仅查询歌名、原唱与版本。关闭后仅用本地数据')
        self.setAcceptDrops(True)
        self.player.positionChanged.connect(self.follow)
        self.player.playbackStateChanged.connect(
            lambda state:self.play_btn.setIcon(ui.icon('pause' if state==QMediaPlayer.PlayingState else 'play')))
        self.preview=Preview()
        self.preview.cache_home=self.home
        self.preview.ready.connect(self.preview_ready)
        self.preview.error.connect(self.preview_error)
        self.preview.start()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(32)
        for shortcut,action in [('F11',self.full_preview),('Escape',self.exit_preview),('Space',self.play),('I',lambda:self.trim(True)),('O',lambda:self.trim(False)),
                                ('Ctrl+Z',lambda:self.undo(-1)),('Ctrl+Y',lambda:self.undo(1)),
                                ('Ctrl+O',self.open_project),('Ctrl+E',self.quick_export),
                                ('Alt+Left',lambda:self.bounds(self.song.start-50,self.song.end) if self.song else None),
                                ('Alt+Right',lambda:self.bounds(self.song.start+50,self.song.end) if self.song else None),
                                ('Shift+Left',lambda:self.bounds(self.song.start,self.song.end-50) if self.song else None),
                                ('Shift+Right',lambda:self.bounds(self.song.start,self.song.end+50) if self.song else None)]:
            def trigger(f=action,key=shortcut):
                editing=isinstance(QApplication.focusWidget(),(QLineEdit,QPlainTextEdit,QSpinBox))
                if key in ('Escape','F11') or not editing:f()
            QShortcut(QKeySequence(shortcut),self,activated=trigger)
        self.enable(False)
        if home is None:
            from .cache import migrate
            self.background(lambda _:migrate(self.home),lambda _:None)
        area=self.screen().availableGeometry()
        self.resize(min(1460,area.width()-12),min(900,area.height()-46))
        if area.width()<1150:
            self.auto_collapsed=True
            self.left.hide()

    def full_preview(self):
        if not self.song or self.loading:return
        if hasattr(self,'preview_layout'):return self.exit_preview()
        self.preview_layout=(self.saveGeometry(),self.windowState(),[])
        for widget in self.chrome:
            if not widget.isHidden():
                self.preview_layout[2].append(widget)
                widget.hide()
        self.showFullScreen()

    def exit_preview(self):
        if not hasattr(self,'preview_layout'):return
        geo,state,visible=self.preview_layout
        del self.preview_layout
        self.setWindowState(state)
        self.restoreGeometry(geo)
        for widget in visible:widget.show()

    def enable(self,ready):
        for widget in [self.left,self.inspector,self.monitor.parentWidget(),self.wave]:
            widget.setEnabled(ready)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not hasattr(self,'left') or hasattr(self,'preview_layout'):return
        if event.size().width()<1150 and not self.left.isHidden():
            self.auto_collapsed=True
            self.left.hide()
        elif event.size().width()>=1150 and getattr(self,'auto_collapsed',False):
            self.auto_collapsed=False
            self.left.show()

    def message(self,text):
        if self.pages.currentIndex()==0:self.welcome_status.setText(text[:75])
        self.status.setToolTip(text)
        self.status.setText(self.status.fontMetrics().elidedText(text.replace('\n',' '),Qt.ElideMiddle,max(220,self.status.width()-8)))

    def warn(self,text):
        QMessageBox.warning(self,'SUI Song Studio',str(text)[:800])

    def background(self,fn,done,err=None,partial=None,segments=None):
        task=Task(fn)
        self.threads.append(task)
        token=self.session
        task.result.connect(lambda x:done(x) if token==self.session else None)
        task.failed.connect(lambda x:(err or self.message)(x) if token==self.session else None)
        generation=self.generation
        task.progress.connect(lambda n,s:self.update_progress(n,s) if token==self.session and not self.current
                              and (not segments or generation==self.generation) else None)
        task.finished.connect(lambda:self.threads.remove(task))
        if partial:task.partial.connect(partial)
        if segments:task.segments.connect(segments)
        task.start()
        return task

    def update_progress(self,n,text):
        self.progress.setVisible(0<n<100)
        self.progress.setValue(n)
        self.message(text)

    @property
    def song(self):
        i=self.list.currentRow()
        return self.songs[i] if 0<=i<len(self.songs) else None

    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self,e):
        path=e.mimeData().urls()[0].toLocalFile()
        if path.lower().endswith('.srt'):
            self.sync_subtitles(path)
        elif path.lower().endswith(('.lrc','.txt')):
            if self.song:
                self.load_file(path)
        elif path.lower().endswith('.sqlite'):
            self.open_project(path)
        elif path:
            self.import_source(path)

    def open_recent(self):
        try:
            path=Path((self.home/'recent').read_text(encoding='utf8'))
            if path.is_file():return self.open_project(path)
        except OSError:pass
        self.open_project()

    def available(self):
        if self.loading:return False
        if self.current or self.queue:
            self.message("请等待导出队列结束，或先取消任务")
            return False
        return True

    def import_source(self,src=None):
        if not self.available(): return
        src=src or QFileDialog.getOpenFileName(self,'选择录播','','录播 (*.flv *.mkv *.mp4 *.mov *.webm *.ts)')[0]
        if not src:return
        src=str(Path(src).resolve())
        name=Path(src).stem[:48]+'-'+uid()[:6]
        folder=self.home/'Projects'/name
        self.load(folder,src)

    def open_project(self,path=None):
        if not self.available():return
        path=path or QFileDialog.getOpenFileName(self,'打开工程',str(self.home/'Projects'),'SUI 工程 (project.sqlite)')[0]
        if not path:return
        if Path(path).name.lower()!='project.sqlite' or not Path(path).is_file():
            return self.warn('找不到工程，请选择工程目录中的 project.sqlite')
        folder=Path(path).parent
        if self.db and folder.resolve()==self.db.root:return
        try:
            db=Project(folder)
            src=db.get('source')
            db.close()
            if not src:raise ValueError('不是有效的 SUI 工程')
            if not Path(src).exists():
                src=QFileDialog.getOpenFileName(self,'重新定位原录播')[0]
                if not src:return
            self.load(folder,src)
        except Exception as e:
            self.warn(e)

    def load(self,folder,src):
        self.exit_preview()
        self.loading=True
        self.export_button.setEnabled(False)
        self.opening.show()
        if hasattr(self,'recent_list'):self.recent_list.setEnabled(False)
        self.requests={}
        self.options={}
        self.cover_requests.clear()
        self.cover_seen.clear()
        self.cancel_scan()
        self.session+=1
        self.seek_serial+=1
        self.seek_target=None
        self.player.stop()
        self.raw=QVideoFrame()
        self.monitor.show_frame(None)
        self.enable(False)
        self.message('正在打开工程并核对录播…' if (folder/'project.sqlite').exists() else '正在读取录播…')
        def load_meta(t):
            meta=media.inspect(src)
            if (folder/'project.sqlite').exists():
                db=Project(folder)
                try:
                    known=db.get('sha')
                    if known and media.digest(src,t.isInterruptionRequested)!=known:
                        raise ValueError('源文件内容已变化。请作为新录播导入，原工程已保留。')
                finally:
                    db.close()
            return meta
        def failed(s):
            self.loading=False
            self.opening.hide()
            if hasattr(self,'recent_list'):self.recent_list.setEnabled(True)
            self.enable(bool(self.db))
            if self.db and self.song:self.overview()
            self.message(s)
        def loaded(meta):
            self.loading=False
            self.opening.hide()
            if hasattr(self,'recent_list'):self.recent_list.setEnabled(True)
            self.recent.hide()
            try:
                db=Project(folder)
                songs=db.songs()
                if not songs:
                    songs=[Song(0,meta['length'],title='',provisional=True)]
                db.set('source',src)
                db.set('info',meta)
                if self.db:self.db.close()
                self.db=db
                self.activity.reset()
                self.last_export=None
                self.meta,self.src,self.songs=meta,src,songs
                self.features=None
                self.audition=self.cover_start=None
                self.wave.data=np.array([])
                self.wave.suggestions=[]
                self.completed={}
                for _,snap,state,detail in db.history():
                    if state=='completed' and Path(detail).is_file():
                        self.completed.setdefault((snap['song']['id'],snap['track']),[]).append(Song(**snap['song']).data())
                self.dismissed=db.get('dismissed',[])
                self.wave.length=self.wave.span=meta['length']
                self.wave.left=0
                import re
                self.project_name.setText(re.sub(r'^录制-\d+-\d+-\d+-\d+-','',Path(src).stem)[:32])
                self.project_name.setToolTip(Path(src).stem+chr(10)+str(folder))
                self.info.setText(f"{meta['width']} × {meta['height']}   ·   {meta['codec'].upper()}   ·   {stamp(meta['length'])[:-4]}")
                import shutil
                free=shutil.disk_usage(folder).free/2**30
                self.info.setToolTip(f'工程盘可用 {free:.1f} GB\n'+str(src)+'\n'+meta['fps']+' fps')
                self.tracks.blockSignals(True)
                self.tracks.clear()
                self.tracks.addItems([f"音轨 {i+1}" if x['name']=='und' else f"{i+1} · {x['name']}" for i,x in enumerate(meta['audio'])])
                self.tracks.setCurrentIndex(db.get('track',0))
                self.tracks.blockSignals(False)
                self.pages.setCurrentIndex(1)
                self.enable(True)
                self.save_label.setText('本地自动保存')
                self.initial_media=True
                self.player.setSource(QUrl.fromLocalFile(src))
                self.relist(0)
                self.player.play()
                self.player.pause()
                self.scan(not db.get("scan_complete",bool(db.get("sha"))))
                (self.home/'recent').write_text(str(db.path),encoding='utf8')
            except Exception as e:
                failed(str(e))
        self.background(load_meta,loaded,failed)

    def media_ready(self,status):
        if status==QMediaPlayer.LoadedMedia and self.db and getattr(self,'initial_media',False):
            self.initial_media=False
            self.player.setActiveAudioTrack(self.tracks.currentIndex())
            if self.song:self.seek(self.song.start)

    def change_track(self,i):
        if self.db and i>=0:
            self.features=None
            self.wave.data=np.array([])
            self.wave.suggestions=[]
            self.describe()
            self.wave.update()
            self.player.setActiveAudioTrack(i)
            self.db.set('track',i)
            self.refresh_frame()
            for n,s in enumerate(self.songs):self.list.item(n).setText(self.card(s,n+1))
            self.scan(False)

    def cancel_scan(self):
        self.generation+=1
        if self.scanner and self.scanner.isRunning():
            self.scanner.requestInterruption()
            if not self.current:self.update_progress(0,"已停止检测，可重新检测")

    def scan(self,append=True):
        if not self.db:return
        self.cancel_scan()
        token=self.generation
        src,folder,length,track=self.src,self.db.root,self.meta['length'],self.tracks.currentIndex()
        self.suggestions=([],[])
        self.wave.suggestions=[]
        self.features=None
        if append:self.db.set('scan_complete',False)
        def publish(data):
            if token!=self.generation:return
            key,spans=data
            if self.db.get('sha') not in (None,key):return
            if not self.db.get('sha'):self.db.set('sha',key)
            self.integrate(spans)
        def analyse(task):
            result=media.analyse(src,track,length,folder/'cache',task.isInterruptionRequested,
                                 task.progress.emit,task.partial.emit,task.segments.emit if append else None,cache_home=self.home)
            review=[]
            primary=detection.ranked(result[1],review=review,peaks=result[0])
            return result,(primary,sorted(review+media.candidates(result[1])))
        def finished(result):
            if token!=self.generation:return
            (peaks,self.features,key),suggestions=result
            if self.db.get('sha') not in (None,key):
                return self.warn('录播内容已改变。请重新导入，已有工程不会复用新素材。')
            self.db.set('sha',key)
            self.wave.data=peaks
            self.suggestions=suggestions
            if append or self.song.provisional:
                self.integrate(suggestions[0],True)
                self.db.set('scan_complete',True)
            else:
                self.wave.suggestions=suggestions[0]
                self.wave.update()
            if not self.current:self.update_progress(100,'检测完成 · 输入歌名自动匹配' if suggestions[0] else '未检测到明确演唱，请核对范围或查找遗漏')
            self.overview()
        def failed(reason):
            if token!=self.generation:return
            self.update_progress(0,reason+' · 可从片段菜单重新检测')
        self.scanner=self.background(analyse,finished,failed,
            lambda arr:self.partial(arr) if self.generation==token else None,publish)

    def find_more(self):
        if self.features is None:return self.message('请等待录播检测完成')
        before=len(self.songs)
        if (len(self.songs)==1 and not self.song.title and not self.song.rows and
            not self.song.detected and (self.song.start,self.song.end)==(0,self.wave.length)
            and self.suggestions[1]):
            self.wave.suggestions=self.suggestions[1]
            self.populate(replace_empty=True)
            return
        self.dismissed=[]
        self.db.set('dismissed',[])
        self.integrate(sorted(self.suggestions[0]+self.suggestions[1]),True)
        self.message(f'已补充 {len(self.songs)-before} 个片段 · 请试听确认')

    def partial(self,arr):
        self.wave.data=arr
        self.wave.update()

    def relist(self,i):
        self.list.blockSignals(True)
        self.list.clear()
        for n,s in enumerate(self.songs,1):
            self.list.addItem(self.card(s,n))
            self.list.item(n-1).setToolTip(s.title+' '+s.detection_note)
        self.count.setText(str(len(self.songs)))
        i=min(max(0,i),len(self.songs)-1)
        self.list.setCurrentRow(i)
        self.list.blockSignals(False)
        self.choose(i)

    def choose(self,i):
        if not 0<=i<len(self.songs):return
        self.player.pause()
        self.cover_start=None
        self.audition=None
        self.table.clearSelection()
        self.table.setCurrentCell(-1,-1)
        s=self.songs[i]
        self.styles.group.button({'B':1,'C':2}.get(s.style,0)).setChecked(True)
        self.translation.setChecked(any(r.trans for r in s.rows))
        self.fields['title'].setText(query_text(s))
        self.fields['title'].setEnabled(not s.provisional)
        self.draw_rows()
        self.seek(s.start)
        self.wave.region(s.start,s.end,s.anchor)
        self.wave.fit()
        self.inspector.setEnabled(not s.provisional)
        self.describe()
        self.auto_cover(s)
        if s.match in ('请选择版本','待换版') and not self.options.get(s.id):
            self.schedule(s,show=True)
        for task in self.songs:
            if task.match=='匹配中' and task.id not in self.requests:
                token=self.requests[task.id]=uid()
                self.lookup(task,token,False,False)
        self.refresh_frame()

    def save(self,redraw=True):
        if self.updating or not self.song:return
        try:
            self.db.save(self.songs)
            self.save_label.setText('已保存')
        except Exception as e:
            self.save_label.setText('未保存')
            self.warn(e)
            return
        s=self.song
        n=self.list.currentRow()+1
        self.list.currentItem().setToolTip(s.title+' '+s.detection_note)
        self.list.currentItem().setText(self.card(s,n))
        self.wave.region(s.start,s.end,s.anchor)
        if redraw:self.draw_rows()
        self.describe()
        self.refresh_frame()

    def details(self):
        s=self.song
        if not s:return
        vocal,album,version=QLineEdit(s.vocal),QLineEdit(s.album),QLineEdit(s.version)
        fields=[('演唱者',vocal),('专辑',album),('匹配版本',version)]
        fields.extend((k,label(v)) for k,v in s.credits.items())
        if form(self,'更多资料',fields):
            s.vocal=vocal.text().strip() or '岁己 SUI'
            s.album=album.text().strip()
            if s.version!=version.text().strip():
                s.version=version.text().strip()
                self.schedule(s)
            else:self.save(False)

    def confirm_replace(self):
        return QMessageBox.question(self,'替换歌词','替换当前歌词和时间修订？可撤销。')==QMessageBox.Yes

    def undo(self,direction):
        if self.db and self.song and not self.song.provisional:
            i=self.list.currentRow()
            self.requests.clear()
            self.options.clear()
            self.cover_requests.clear()
            self.songs=self.db.step(direction)
            # Other songs may still be matching. choose() resumes them with
            # fresh tokens; never relabel a stale title and lyric pair as ready.
            if i<len(self.songs) and self.songs[i].match=='匹配中':
                self.songs[i].match='待换版' if self.songs[i].rows else ''
            self.relist(i)

    def add_song(self,a=None,b=None):
        if not self.db:return
        if a is None:a=min(self.player.position(),max(0,self.meta['length']-1000))
        if self.song and self.song.provisional:return self.message('正在分析录播')
        self.songs.append(Song(a,b or min(a+240000,self.meta['length']),title=''))
        self.db.save(self.songs)
        self.relist(len(self.songs)-1)

    def delete_song(self):
        if not self.song:return
        if len(self.songs)==1:
            self.message('请至少保留一个可编辑片段')
            return
        i=self.list.currentRow()
        if self.song.detected:
            self.dismissed.append(self.song.detected)
            self.db.set('dismissed',self.dismissed)
        self.requests.pop(self.song.id,None)
        self.cover_requests.pop(self.song.id,None)
        self.songs.pop(i)
        self.db.save(self.songs)
        self.relist(i)

    def split_song(self):
        if not self.song or self.song.provisional:return
        t=self.player.position()
        s=self.song
        if not s.start+500<=t<=s.end-500:
            self.message('请将播放头移到片段内部')
            return
        right=copy.deepcopy(s)
        right.id=uid()
        right.detected=[]
        s.detected=[]
        right.start=t
        s.end=t
        i=self.list.currentRow()
        self.songs.insert(i+1,right)
        self.db.save(self.songs)
        self.relist(i+1)

    def merge(self):
        i=self.list.currentRow()
        if not self.song or i+1>=len(self.songs):return
        if QMessageBox.question(self,'合并','合并范围并保留当前歌词轴？可撤销。')!=QMessageBox.Yes:return
        s=self.song
        other=self.songs.pop(i+1)
        s.start=min(s.start,other.start)
        s.end=max(s.end,other.end)
        s.detected=[]
        self.db.save(self.songs)
        self.relist(i)

    def bounds(self,a,b):
        if self.song and self.song.provisional:
            self.wave.region(self.song.start,self.song.end,self.song.anchor)
            return self.message("请等待录播分析完成")
        if self.song and 0<=a<b<=self.meta['length'] and b-a>=500:
            s=self.song
            if s.anchor==s.start and not s.rows:s.anchor=a
            s.start,s.end=a,b
            if s.match=='匹配中':self.schedule(s)
            else:self.save()
        else:self.message('切点范围无效')

    def trim(self,start):
        if not self.song:return
        pos=self.player.position()
        self.bounds(pos if start else self.song.start,self.song.end if start else pos)

    def anchor(self):
        if self.song and not self.song.provisional:
            self.song.anchor=self.player.position()
            self.save()

    def seek(self,t):
        self.audition=self.cover_start=None
        self.seek_serial+=1
        serial=self.seek_serial
        t=max(0,min(t,self.wave.length))
        self.seek_target=t
        self.player.setPosition(t)
        def recover():
            if serial==self.seek_serial and self.seek_target is not None and not self.player.isPlaying():
                self.player.setPosition(max(0,t-2))
                self.player.setPosition(t)
        def release():
            if serial==self.seek_serial and self.seek_target is not None:
                self.seek_target=None
                self.message('定位较慢，请播放确认当前帧')
        QTimer.singleShot(190,self,recover)
        QTimer.singleShot(1200,self,release)
        self.follow(t)

    def nudge(self,direction):
        if not self.song:return
        self.player.pause()
        fps=self.meta['fps']
        if fps=='0/0':fps='30'
        self.seek(self.player.position()+direction*frame_ms(1,fps))

    def follow(self,t):
        self.wave.follow(t)
        self.time.setText(stamp(t))
        if self.song:
            local=t-self.song.start
            active=next((i for ms,i in reversed(self.line_times) if ms<=local),-1)
            if active!=self.highlight:
                from PySide6.QtGui import QColor,QBrush
                self.table.blockSignals(True)
                for i in (self.highlight,active):
                    if 0<=i<self.table.rowCount():
                        item=self.table.item(i,0)
                        item.setForeground(QBrush(QColor('#007aff')) if i==active else QBrush())
                        font=item.font()
                        font.setBold(i==active)
                        item.setFont(font)
                self.table.blockSignals(False)
                self.highlight=active
            self.range_label.setText(stamp(local)+' / '+stamp(self.song.end-self.song.start))
            if self.player.isPlaying() and t>=(self.audition[1] if self.audition else self.song.end):
                if self.loop.isChecked():
                    self.player.setPosition(self.audition[0] if self.audition else self.song.start)
                else:
                    self.player.pause()
                    self.audition=None

    def play(self):
        if not self.song:return
        self.cover_start=None
        if self.player.isPlaying():self.player.pause()
        else:
            if not self.song.start<=self.player.position()<self.song.end-50:
                self.seek(self.song.start)
            self.player.play()

    def show_cover(self):
        if self.preview_suspended:return self.message('内存紧张，导出完成后恢复成片预览')
        if self.song and self.song.cover:
            self.player.pause()
            self.mode.setChecked(True)
            self.seek(self.song.start)
            self.cover_start=time.monotonic()
            self.refresh_frame()

    def got_frame(self,frame):
        if frame.isValid():
            if self.seek_target is not None:
                if not self.player.isPlaying() and frame.startTime()>=0 and abs(frame.startTime()/1000-self.seek_target)>100:
                    return
                self.seek_target=None
            self.raw=QVideoFrame(frame)
            if self.cover_start is None:
                self.send_frame()

    def switch_style(self,index):
        s=self.song
        if not s or s.provisional:
            self.styles.group.button(0).setChecked(True)
            return self.message('检测到片段后即可选择风格')
        style=('A','B','C')[index]
        if s.style==style=='C':return self.editorial_settings()
        self.mode.setChecked(True)
        if s.style!=style:
            s.style=style
            self.save(False)
        else:self.refresh_frame()
        self.message(('A · 沉浸实况','B · 唱片内页   使用已匹配的专辑封面或曲名图形',
                      'C · 实验音乐杂志   再次点击 C 调节模式与强度')[index])

    def editorial_settings(self):
        s=self.song
        if not s or s.provisional:return self.message('请先选择歌曲片段')
        dialog=QDialog(self)
        dialog.setWindowTitle('C · 实验音乐杂志')
        form=QFormLayout(dialog)
        modes=QComboBox()
        for key,name in [('auto','自动编排'),('type','C1   字体爆炸'),('edit','C2   实验杂志'),
                         ('color','C3   色彩实验'),('poem','C4   诗意动态')]:
            modes.addItem(name,key)
        modes.setCurrentIndex(max(0,modes.findData(s.editorial_mode)))
        power=QSpinBox()
        power.setRange(20,150)
        power.setSingleStep(10)
        power.setSuffix(' %')
        power.setValue(s.editorial_strength)
        form.addRow('艺术模式',modes)
        form.addRow('动效强度',power)
        actions=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        actions.button(QDialogButtonBox.Ok).setText('应用 C 风格')
        actions.button(QDialogButtonBox.Cancel).setText('取消')
        actions.accepted.connect(dialog.accept)
        actions.rejected.connect(dialog.reject)
        form.addRow(actions)
        if dialog.exec() and self.song is s:
            s.style='C'
            s.editorial_mode=modes.currentData()
            s.editorial_strength=power.value()
            self.styles.group.button(2).setChecked(True)
            self.mode.setChecked(True)
            self.save(False)
            self.message(f'C · {modes.currentText()}   {power.value()}%')
        dialog.deleteLater()

    def manage_cache(self):
        from . import cache
        if self.current or self.queue or self.threads:
            return self.message('等待检测、匹配和导出结束后再清理缓存')
        def show(files):
            if files is None:return self.warn('F 盘不可用，未写入持久缓存')
            parts=[]
            for key,title in [('wave','波形与检测'),('lyrics','歌词查询'),('art','专辑封面')]:
                size=sum(n for group,_,n in files if group==key)
                parts.append(f'{title}    {size/1048576:.2f} MB')
            info='\n'.join(parts)+'\n\n'+str(cache.ROOT)+'\n不会删除工程、已载入的封面、已确认歌词或成片。'
            if not files:return self.message('当前没有可清理的缓存')
            if QMessageBox.question(self,'清理缓存',info+'\n\n清理这些缓存？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
            def done(result):
                size,skipped=result
                self.message(f'已清理 {size/1048576:.2f} MB · 跳过 {skipped} 项')
            self.background(lambda _:cache.clean(self.home,{p for _,p,_ in files}),done)
        self.background(lambda _:list(cache.entries(self.home)) if cache.folder(self.home,'art') else None,show)

    def confirm_art_change(self):
        return QMessageBox.question(self,'重新匹配封面','找到匹配图片后替换当前封面？可撤销。')==QMessageBox.Yes

    def choose_art(self,path=None):
        s=self.song
        if not s or s.provisional:return
        path=path or QFileDialog.getOpenFileName(self,'选择专辑封面','','图片 (*.jpg *.jpeg *.png *.webp)')[0]
        if not path:return
        from .store import save_art
        self.cover_requests.pop(s.id,None)
        self.overview()
        token=self.art_request=uid()
        folder=self.db.root
        identity=(s.title,s.artist,s.album)
        def loaded(key):
            if token!=self.art_request or self.song is not s or identity!=(s.title,s.artist,s.album):return
            s.artwork=key
            s.artwork_disabled=False
            self.save(False)
            self.message('已保存专辑封面' if s.style in ('B','C') else '已保存专辑封面，切换到 B 或 C 即可查看')
        self.message('正在读取专辑封面…')
        self.background(lambda _:save_art(folder,Path(path)),loaded)

    def clear_art(self):
        self.art_request=uid()
        if self.song and (self.song.artwork or self.song.id in self.cover_requests):
            self.cover_requests.pop(self.song.id,None)
            self.song.artwork_disabled=True
            self.song.artwork=''
            self.save(False)
            self.message('已恢复曲名封面，可撤销')

    def refresh_frame(self):
        self.preview_song=copy.deepcopy(self.song)
        if self.preview_song and self.song.artwork:
            self.preview_song.artwork=self.art_path(self.song)
        self.rev+=1
        self.last_submit=0
        self.send_frame()

    def send_frame(self):
        if not self.song or not self.preview_song or not self.raw.isValid():return
        if self.preview_suspended or not self.mode.isChecked():
            self.monitor.show_frame(self.raw.toImage())
            return
        now=time.monotonic()
        t=self.raw.startTime()/1000 if self.raw.startTime()>=0 else self.player.position()
        t=max(0,t-self.song.start)
        index=round(t*30/1000)
        if self.player.isPlaying() and self.last_submit==(self.rev,index):return
        self.last_submit=(self.rev,index)
        if self.cover_start is not None:t=(now-self.cover_start)*1000-self.song.cover
        self.preview.submit(self.rev,self.preview_song,self.raw,t,self.src,self.tracks.currentIndex())

    def preview_ready(self,rev,image):
        if not self.preview_suspended and self.mode.isChecked() and rev==self.rev and self.seek_target is None:
            self.monitor.show_frame(image)

    def preview_error(self,msg):
        self.mode.setChecked(False)
        self.message('预览异常，切换为原片 · '+msg)
        self.send_frame()

    def tick(self):
        if self.cover_start is not None and self.song:
            if (time.monotonic()-self.cover_start)*1000>=self.song.cover:
                self.cover_start=None
                self.play()
            else:self.send_frame()
        self.poll_export()


    def draw_rows(self):
        s=self.song
        if not s:return
        t=self.table
        self.highlight=-1
        self.line_times=[(ms,i) for i in range(len(s.rows)) if (ms:=s.at(i)) is not None and ms>=0]
        i=t.currentRow()
        t.blockSignals(True)
        t.setRowCount(len(s.rows))
        for n,r in enumerate(s.rows):
            for c,v in enumerate([stamp(s.at(n)) if r.ms is not None else '',r.text,r.trans]):
                item=QTableWidgetItem(v)
                item.setToolTip(v)
                t.setItem(n,c,item)
        if s.rows:t.setCurrentCell(min(max(0,i),len(s.rows)-1),0)
        t.blockSignals(False)
        self.offset.blockSignals(True)
        self.offset.setValue(s.shift)
        self.offset.blockSignals(False)
        self.empty_lyrics.setVisible(not s.rows)
        self.clip_title.setText(s.title[:32])
        self.clip_title.setToolTip(s.title)
        timing='有效时间轴' if s.rows and all(r.ms is not None for r in s.rows) and all(a.ms<b.ms for a,b in zip(s.rows,s.rows[1:])) else '待校时'
        self.lyric_info.setText(f"已载入 {len(s.rows)} 行 · {timing} · {s.origin or '手动编辑'}")
        self.lyric_info.setToolTip(f"{s.origin} · {len(s.visible())} 行在片内")
        self.table.setColumnHidden(2,not self.translation.isChecked())
        self.anchor_label.setText('伴奏零点  '+stamp(s.anchor))

    def edit_line(self,item):
        s=self.song
        i=item.row()
        if not s or i>=len(s.rows):return
        r=s.rows[i]
        text=item.text().strip()
        column=item.column()
        if column==0:
            try:
                if text:s.move(i,ms_of(text))
                else:r.ms=None
            except ValueError as e:
                self.message(str(e))
            self.draw_rows()
        elif item.column()==1:
            if r.text!=text:r.text,r.words=text,[]
        else:r.trans=text
        self.save(False)
        if column!=0 and s.raw and s.title:
            snapshot=s.data()
            library=self.home/'assets.sqlite'
            self.background(lambda _:lyrics.save_text(library,snapshot),lambda _:None)

    def jump_line(self,i,c):
        if self.song and self.song.at(i) is not None:
            self.seek(self.song.start+self.song.at(i))

    def mark_line(self):
        i=self.table.currentRow()
        if i<0:return
        self.song.move(i,self.player.position()-self.song.start)
        self.save()
        self.table.setCurrentCell(min(i+1,len(self.song.rows)-1),0)

    def insert_line(self,duplicate):
        s=self.song
        if not s:return
        i=self.table.currentRow()
        r=copy.deepcopy(s.rows[i]) if duplicate and i>=0 else Line(None,'')
        r.id=uid()
        r.ms=None
        s.rows.insert(i+1,r)
        self.save()
        self.table.setCurrentCell(i+1,1)
        if not duplicate:self.table.editItem(self.table.currentItem())

    def selected(self):
        return sorted(x.row() for x in self.table.selectionModel().selectedRows())

    def remove_lines(self):
        if not self.song:return
        for i in reversed(self.selected()):del self.song.rows[i]
        self.save()

    def offset_changed(self,n):
        if self.song:
            self.song.shift=n
            self.save()

    def adjust(self):
        s=self.song
        if not s:return
        delta=spin(-36000000,36000000,0)
        rate=spin(100,5000,1000)
        scope=combo(['选中行','全部'])
        if not form(self,'以首个定时行为支点',[('范围',scope),('偏移 ms',delta),('时间倍率 ‰',rate)]):return
        indices=range(len(s.rows)) if scope.currentIndex() else self.selected()
        timed=[(i,s.at(i)) for i in indices if s.rows[i].ms is not None]
        if not timed:return self.message('请先为选中行打点')
        pivot=timed[0][1]
        for i,t in timed:
            s.move(i,pivot+round((t-pivot)*rate.value()/1000)+delta.value())
            s.rows[i].words=[[round(dt*rate.value()/1000),w] for dt,w in s.rows[i].words]
        self.save()

    def apply_lyrics(self,raw,origin,restore=False):
        s=self.song
        if not s or s.provisional:return False
        if s.rows and not self.confirm_replace():return False
        match,artist=s.match,s.automatic_artist
        try:s.load(raw,origin)
        except ValueError as e:
            self.warn(e)
            return False
        self.requests.pop(s.id,None)
        self.options.pop(s.id,None)
        if not restore:
            s.matched_key=[]
            s.matched_rows=''
        s.automatic_artist=''
        if restore:s.match,s.automatic_artist=match,artist
        self.translation.setChecked(any(r.trans for r in s.rows))
        self.save()
        return True

    def restore(self):
        if self.song and self.song.raw:self.apply_lyrics(self.song.raw,self.song.origin,True)

    def load_file(self,path=None):
        path=path or QFileDialog.getOpenFileName(self,'导入歌词','','歌词 (*.lrc *.txt)')[0]
        if path:
            try:
                file=Path(path)
                if self.apply_lyrics(lyrics.read_file(file),file.name) and not self.song.title:
                    self.song.title=file.stem
                    self.fields['title'].setText(file.stem)
                    self.save(False)
            except (OSError,ValueError) as e:self.warn(e)

    def paste(self):
        editor=QPlainTextEdit()
        editor.setPlaceholderText('[00:01.200]歌词 | 译文\n或每行一句，稍后打点')
        if form(self,'粘贴歌词',[('',editor)]):self.apply_lyrics(editor.toPlainText(),'粘贴')

    def export_dialog(self):
        if not self.export_ready():return
        dialog=delivery.ExportDialog(self)
        try:
            if not dialog.exec():return
            cfg=dialog.settings()
            folder=str(dialog.folder)
            self.db.set('settings',cfg)
            self.db.set('output',folder)
            self.stats.setToolTip('导出目录  '+folder)
            for s in dialog.eligible if dialog.batch.isChecked() else [self.song]:
                self.submit_song(s,folder,cfg)
        finally:dialog.deleteLater()

    def enqueue(self,data):
        if any(row==data for _,row in self.queue) or (self.current and self.active_data==data):
            self.message('这项导出已在队列中')
            return
        self.queue.append((self.db.enqueue(data),data))
        self.jobs_version+=1
        if not self.current:
            self.activity.show_status('running',0,'已排队','已加入队列 · '+data['song']['title'])
        self.message('已加入导出队列 · '+data['song']['title'])

    def export_feedback(self,n,msg):
        if self.cancelling:n,msg=0,'正在取消'
        n=max(0,min(99,n))
        caption=f'导出 {n}%' if n else ('取消中' if self.cancelling else '等待中' if '等待' in msg else '准备中')
        if any(encoder in msg for encoder in ('NVENC','x264')):
            msg='正在生成视频 · '+msg
        detail=self.active_title+' · '+msg
        if self.queue:detail+=f' · 另有 {len(self.queue)} 项排队'
        if (n,detail)==self.last_export:return
        self.last_export=(n,detail)
        self.activity.show_status('running',n,caption,detail)
        self.update_progress(n,detail)

    def finish_export(self,key,state,msg):
        self.db.mark(key,state,msg)
        if state=='completed':
            data=self.active_data
            self.completed.setdefault((data['song']['id'],data['track']),[]).append(data['song'])
            for i,s in enumerate(self.songs):self.list.item(i).setText(self.card(s,i+1))
            self.overview()
        self.jobs_version+=1
        self.current=None
        self.cancelling=False
        caption={'completed':'已导出','cancelled':'已取消','failed':'导出失败'}[state]
        detail=caption+' · '+msg
        self.activity.show_status(state,100 if state=='completed' else 0,caption,detail)
        self.update_progress(100 if state=='completed' else 0,detail)

    def poll_export(self):
        if not self.current:
            if not self.queue:
                if self.preview_suspended and not getattr(self,'closing',False):
                    self.preview_suspended=False
                    self.mode.setEnabled(True)
                    self.mode.setText('成片预览')
                    self.refresh_frame()
                return
            key,data=self.queue.pop(0)
            self.active_data=data
            self.render_clock=None
            self.active_title=data['song']['title']
            self.last_export=None
            self.jobs_version+=1
            if commit_mib()<5400 and not self.preview_suspended:
                self.preview_suspended=True
                self.mode.setEnabled(False)
                self.mode.setText('导出中 · 原片')
                self.preview.release_scene()
                self.send_frame()
            job=self.db.root/'jobs'/key
            try:
                job.mkdir(parents=True)
                (job/'job').write_text(json.dumps(dict(data,parent=os.getpid())),encoding='utf8')
                self.db.mark(key,'running')
                args=[sys.executable]
                if not getattr(sys,'frozen',False):args.append(str(Path(__file__).resolve().parents[1]/'main.py'))
                with open(job/'worker.log','wb') as log:
                    proc=subprocess.Popen(args+['--worker',str(job)],creationflags=media.FLAGS,
                                          stdout=log,stderr=log,stdin=subprocess.DEVNULL)
                self.current=(key,job,proc,time.monotonic())
                self.export_feedback(0,'准备导出')
            except Exception as e:
                self.finish_export(key,'failed',str(e))
            return
        key,job,proc,start=self.current
        code=proc.poll()
        try:n,msg=json.loads((job/'status').read_text(encoding='utf8'))
        except (OSError,ValueError):
            if code is None:return
            n,msg=-1,'工作进程异常退出，见 '+str(job)
        if code is None:
            if n<=1:self.render_clock=None
            if self.render_clock is None and 2<=n<94:self.render_clock=time.monotonic()
            eta=round((time.monotonic()-self.render_clock)*(94-n)/(n-2)) if 6<=n<94 and self.render_clock else 0
            if n==100:return self.export_feedback(99,'正在确认成片')
            if n>=0:self.export_feedback(n,msg+(f'   ·   预计剩余 {eta} 秒' if eta else ''))
            return
        state='completed' if code==0 and n==100 and Path(msg).is_file() else ('cancelled' if n==-2 else 'failed')
        self.finish_export(key,state,msg)

    def cancel_job(self,key):
        if self.current and self.current[0]==key:
            (self.current[1]/'stop').touch()
            self.cancelling=True
            self.export_feedback(0,'正在取消')
        elif any(k==key for k,_ in self.queue):
            self.queue=[x for x in self.queue if x[0]!=key]
            self.db.mark(key,'cancelled')
            self.jobs_version+=1
            if not self.current and not self.queue:
                self.activity.show_status('cancelled',0,'已取消','任务已取消')
                self.message('已取消导出')

    def history(self):
        if self.loading or not self.db:return
        dialog=delivery.QueueDialog(self)
        try:dialog.exec()
        finally:
            dialog.timer.stop()
            dialog.deleteLater()

    def closeEvent(self,event):
        if not getattr(self,'closing',False):
            if self.current or self.queue:
                if QMessageBox.question(self,'退出','取消所有导出并退出？')!=QMessageBox.Yes:
                    event.ignore()
                    return
                for k,_ in self.queue[:]:self.cancel_job(k)
                if self.current:self.cancel_job(self.current[0])
            self.closing=True
            self.session+=1
            self.setEnabled(False)
            self.cover_start=None
            self.player.stop()
            self.preview.stop()
            for task in self.threads:task.requestInterruption()
        if self.threads or self.preview.isRunning() or self.current:
            event.ignore()
            QTimer.singleShot(100,self.close)
            return
        self.timer.stop()
        if self.db:self.db.close()
        event.accept()


    def framing(self):
        if not self.song:return
        s=self.song
        crop=spin(0,100,s.crop)
        cover=spin(0,10000,s.cover)
        cover.setSingleStep(100)
        auto=Toggle('自动跟踪岁己 · 白发红瞳')
        auto.setChecked(bool(s.tracking and s.tracking['start']<=s.start and s.end<=s.tracking['end']))
        if form(self,'画面设置',[('水平取景中心 %',crop),('封面时长 ms',cover),('',auto)]):
            s.crop=crop.value()
            s.cover=round(cover.value()/100)*100
            if not auto.isChecked():s.tracking={}
            self.save()
            if auto.isChecked() and not (s.tracking and s.tracking['start']<=s.start and s.end<=s.tracking['end']):
                self.track_face(s)

    def track_face(self,s):
        from PySide6.QtWidgets import QProgressDialog
        if not self.db.get('sha'):return self.warn('请等待素材分析完成')
        src,a,b,video=self.src,s.start,s.end,self.meta['video']
        if b-a>900000:return self.warn('请先划定 15 分钟内的歌曲区域')
        dialog=QProgressDialog('跟踪当前片段…','取消',0,100,self)
        dialog.setWindowModality(Qt.WindowModal)
        dialog.setAutoClose(False)
        dialog.show()
        def compute(task):
            from .tracking import track
            return track(src,a,b,video,task.isInterruptionRequested,task.progress.emit)
        def apply(result):
            cancelled=dialog.wasCanceled()
            dialog.close()
            if cancelled or self.song is not s or (s.start,s.end)!=(a,b):return
            s.tracking=result
            self.save()
            self.update_progress(100,f"跟踪完成 · 直接双眼定位 {result['eyes']}/{len(result['points'])} 帧，请预览复核")
        task=self.background(compute,apply,lambda e:(dialog.close(),self.message(e)))
        task.progress.connect(lambda n,_:dialog.setValue(n))
        dialog.canceled.connect(task.requestInterruption)

    def sync_subtitles(self,path=None):
        from .subtitles import review
        path=path or QFileDialog.getOpenFileName(self,'选择同场录播的全场字幕','','字幕 (*.srt)')[0]
        if path:review(self,Path(path))

    def import_library(self):
        path=QFileDialog.getExistingDirectory(self,'选择通用歌词缓存目录（_lrc_*.json）')
        if not path:return
        lib=self.home/'assets.sqlite'
        self.background(lambda task:lyrics.import_library(Path(path),lib),
                        lambda count:self.message(f'已读取 {count} 首本地歌词，重试即可使用'))

    def align(self):
        from .alignment import request
        request(self)


    def catalog(self,path=None):
        if not path:
            path=QFileDialog.getOpenFileName(self,'选择岁己歌单 · 只读','','歌单 JSON (*.json)')[0]
        if not path:return
        def loaded(records):
            from PySide6.QtWidgets import QCompleter
            self.catalog_rows=records
            complete=QCompleter(sorted(set(r[0] for r in records)),self.fields['title'])
            complete.setCaseSensitivity(Qt.CaseInsensitive)
            complete.setFilterMode(Qt.MatchContains)
            self.fields['title'].setCompleter(complete)
            def fill(title):
                matches=[r for r in records if r[0]==title]
                if len(matches)==1:
                    self.fields['title'].setText(title+(' - '+matches[0][1] if matches[0][1] else ''))
                    self.commit_fields()
                elif len(matches)>1:self.browse_catalog(title)
            complete.activated.connect(fill)
            self.message(f'已只读加载 {len(records)} 首歌曲 · 输入歌名可补全')
            self.browse_catalog('')
        self.background(lambda t:lyrics.read_catalog(Path(path)),loaded)

    def browse_catalog(self,query=''):
        if not hasattr(self,'catalog_rows'):return self.catalog()
        view=QListWidget()
        view.setMinimumWidth(490)
        search=QLineEdit()
        search.setPlaceholderText('歌名、译名、原唱或演唱日期')
        dates=QPlainTextEdit()
        dates.setReadOnly(True)
        dates.setMaximumHeight(95)
        selected=[]
        def update(q):
            view.clear()
            selected[:]=[x for x in self.catalog_rows if q.casefold() in ' '.join(x).casefold()]
            view.addItems([f'{t}   /   {a}   {v}   {translation}' for t,a,_,translation,v in selected])
            dates.clear()
            if selected:view.setCurrentRow(0)
        view.currentRowChanged.connect(lambda i:dates.setPlainText(selected[i][2]) if i>=0 else None)
        search.textChanged.connect(update)
        search.setText(query)
        if not query:update('')
        if form(self,'只读歌单 · 确认后填入当前歌曲',[('检索',search),('',view),('演唱记录',dates)]) and view.currentRow()>=0:
            title,artist,_,_,version=selected[view.currentRow()]
            self.fields['title'].setText(title+(' - '+artist if artist else ''))
            changed=self.song.version!=version
            self.song.version=version
            if changed and query_text(self.song)==self.fields['title'].text():self.schedule(self.song)
            else:self.commit_fields()
