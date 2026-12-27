"""Export preferences and live feedback. The render worker owns completion."""
import json
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QSaveFile,QIODevice,QUrl
from PySide6.QtGui import QColor,QPainter,QPen,QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QWidget,
    QPushButton,QFileDialog,QLineEdit,QListWidget,QProgressBar,QSizePolicy)
from .controls import Choice,Toggle,FieldNumber
from .ui import label,row,button
from .design import icon

HEIGHTS=(1080,1440,2160)
CODECS=('auto','nvenc','cpu')
STANDARD=(18,32,65)
DEFAULT=dict(height=1080,fps=30,encoder='auto',bitrate=18000000)


def preferences(home):
    try:
        data=json.loads((home/'export.json').read_text(encoding='utf8'))
        cfg=data['settings']
        if (cfg['height'] not in HEIGHTS or cfg['fps'] not in (30,60)
                or cfg['encoder'] not in CODECS or not isinstance(cfg['bitrate'],int)
                or not 2000000<=cfg['bitrate']<=200000000 or not Path(data['folder']).is_absolute()):
            return {}
        return dict(settings={k:cfg[k] for k in DEFAULT},folder=data['folder'],skip=data['skip'] is True)
    except (KeyError,ValueError,TypeError,OSError):return {}


def remember(home,settings,folder,skip):
    out=QSaveFile(str(home/'export.json'))
    data=json.dumps(dict(settings=settings,folder=str(folder),skip=skip)).encode()
    if not out.open(QIODevice.WriteOnly) or out.write(data)!=len(data) or not out.commit():
        raise OSError(out.errorString())


def open_folder(w,path):
    try:
        path=Path(path)
        if path.is_dir() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):return
    except OSError:pass
    w.message('无法打开目录，请检查磁盘或更换导出位置')


class FolderField(QLineEdit):
    def paintEvent(self,event):
        if self.hasFocus() or not self.text():
            return super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor('#f4f5f7'))
        p.setPen(QColor('#e1e4e8'))
        p.drawRoundedRect(self.rect().adjusted(0,0,-1,-1),7,7)
        icon('open','#527499').paint(p,9,(self.height()-18)//2,18,18)
        p.setPen(QColor('#303641'))
        rect=self.rect().adjusted(34,0,-8,0)
        p.drawText(rect,Qt.AlignLeft|Qt.AlignVCenter,self.fontMetrics().elidedText(self.text(),Qt.ElideMiddle,rect.width()))
        p.end()


class ExportDialog(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.setWindowTitle('导出成片')
        self.setWindowFlag(Qt.WindowContextHelpButtonHint,False)
        self.setMinimumWidth(494)
        prefs=preferences(w.home)
        cfg=prefs.get('settings') or w.db.get('settings') or DEFAULT
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(13)
        title=label(w.song.title+'   ·   风格 '+w.song.style,'head')
        title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        title.setToolTip(w.song.title)
        row(layout,(title,1),label(f"原片 {w.meta['width']} × {w.meta['height']}",'dim'))
        layout.addWidget(label('保存到','caption'))
        self.path=FolderField(str(w.output()))
        self.path.setAccessibleName('成片保存文件夹')
        self.path.setMinimumHeight(34)
        self.path.setCursorPosition(len(self.path.text()))
        self.path.textChanged.connect(self.path.setToolTip)
        self.path.setToolTip(self.path.text())
        row(layout,(self.path,1),button('选择文件夹…',self.browse))
        grid=QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        layout.addLayout(grid)
        def field(col,text,options):
            box=Choice()
            box.addItems(options)
            box.setAccessibleName(text)
            grid.addWidget(label(text,'caption'),0,col)
            grid.addWidget(box,1,col)
            grid.setColumnStretch(col,1)
            return box
        self.height=field(0,'分辨率',['1080p · 全高清','1440p · 2K','2160p · 4K'])
        self.fps=field(1,'帧率',['30 fps','60 fps'])
        self.quality=field(2,'画质',['标准','高画质','自定义'])
        self.height.setCurrentIndex(HEIGHTS.index(cfg['height']))
        self.fps.setCurrentIndex(int(cfg['fps']==60))
        self.codec=Choice()
        self.codec.addItems(['自动 · 优先 NVIDIA','NVIDIA NVENC','软件 x264'])
        self.codec.setCurrentIndex(CODECS.index(cfg['encoder']))
        self.rate=FieldNumber()
        self.rate.setRange(2,200)
        self.rate.setSuffix(' Mbps')
        self.rate.setValue(cfg['bitrate']//1000000)
        self.quality.setCurrentIndex(next((i for i in range(2) if self.preset(i)==self.rate.value()),2))
        self.summary=label('','dim')
        self.more=button('高级设置',self.expand,'link')
        row(layout,(self.summary,1),self.more)
        self.advanced=QWidget()
        adv=QHBoxLayout(self.advanced)
        adv.setContentsMargins(0,0,0,0)
        for item in (label('编码器','caption'),self.codec,label('码率','caption'),self.rate):adv.addWidget(item)
        layout.addWidget(self.advanced)
        self.advanced.hide()
        self.eligible=[s for s in w.songs if s.ready(w.meta['length']) and not w.waiting_cover(s)]
        self.batch=Toggle(f'批量导出可用歌曲（{len(self.eligible)} / {len(w.songs)} 首）')
        self.batch.setEnabled(bool(self.eligible))
        self.batch.setVisible(len(w.songs)>1)
        layout.addWidget(self.batch)
        self.skip=Toggle('以后直接导出，不再询问')
        self.skip.setChecked(bool(prefs.get('skip')))
        layout.addWidget(self.skip)
        layout.addWidget(label('所有工程共用此设置。直接导出仅限当前歌曲，可在“…”中更改。','dim'))
        self.error=label('')
        self.error.setStyleSheet('color:#b3322a;font-size:13px')
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        submit=button('开始导出',self.accept,'main')
        row(layout,None,button('取消',self.reject),submit)
        for btn in self.findChildren(QPushButton):btn.setAutoDefault(False)
        submit.setDefault(True)
        submit.setFocus()
        self.durations=[(s.end-s.start+s.cover+s.tail)/1000 for s in self.eligible]
        s=w.song
        self.single=(s.end-s.start+s.cover+s.tail)/1000
        self.source=w.meta['height']
        for c in [self.height,self.fps,self.quality]:c.currentIndexChanged.connect(self.update_preset)
        self.rate.valueChanged.connect(self.estimate)
        self.batch.toggled.connect(self.estimate)
        self.update_preset()

    def preset(self,index):
        return round(STANDARD[self.height.currentIndex()]*(1.5 if self.fps.currentIndex() else 1)*(1.4 if index else 1))

    def update_preset(self):
        i=self.quality.currentIndex()
        self.rate.setEnabled(i==2)
        if i==2:self.expand(True)
        else:self.rate.setValue(self.preset(i))
        self.estimate()

    def expand(self,show=None):
        if show is None:show=self.advanced.isHidden()
        self.advanced.setVisible(show)
        self.more.setText('收起设置' if show else '高级设置')
        self.adjustSize()

    def estimate(self):
        seconds=sum(self.durations) if self.batch.isChecked() else self.single
        size=(self.rate.value()+.256)*seconds/8
        warn='  ·  将放大原片' if HEIGHTS[self.height.currentIndex()]>self.source else ''
        self.summary.setText(f'MP4  ·  约 {size:.0f} MB  ·  同名保留{warn}')

    def browse(self):
        folder=QFileDialog.getExistingDirectory(self,'选择成片文件夹',self.path.text())
        if folder:self.path.setText(folder)

    def settings(self):
        return dict(height=HEIGHTS[self.height.currentIndex()],fps=(30,60)[self.fps.currentIndex()],
                    bitrate=self.rate.value()*1000000,encoder=CODECS[self.codec.currentIndex()])

    def accept(self):
        folder=Path(self.path.text().strip())
        try:
            if not folder.is_absolute():raise ValueError('请选择完整的保存路径')
            w=self.parent()
            for s in (self.eligible if self.batch.isChecked() else [w.song]):
                if s.title=='未命名':raise ValueError('请填写歌名')
                try:s.validate(w.meta['length'])
                except ValueError as exc:raise ValueError(f'{s.title or "未命名片段"} · {exc}') from exc
            folder.mkdir(parents=True,exist_ok=True)
            remember(w.home,self.settings(),folder,self.skip.isChecked())
        except (ValueError,OSError) as exc:
            self.error.setText(str(exc))
            self.error.show()
            return
        self.folder=folder
        super().accept()


class Activity(QPushButton):
    """Toolbar activity ring. A moving arc denotes work without a measurable fraction."""
    def __init__(self,w):
        super().__init__()
        self.setObjectName('quiet')
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(118,32)
        self.clicked.connect(w.history)
        self.timer=QTimer(self)
        self.timer.setInterval(70)
        self.timer.timeout.connect(self.advance)
        self.phase=0
        self.reset()

    def reset(self):
        self.show_status('idle',0,'导出队列','查看导出记录')

    def show_status(self,state,percent,title,tip):
        self.state,self.percent,self.caption=state,percent,title
        self.setToolTip(tip)
        self.setAccessibleName(title)
        busy=state=='running' and percent<=0
        if busy and not self.timer.isActive():self.timer.start()
        elif not busy:self.timer.stop()
        self.update()

    def advance(self):
        self.phase=(self.phase+25)%360
        self.update()

    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color=QColor(dict(completed='#16814b',failed='#be3029',idle='#565d69',cancelled='#72767c').get(self.state,'#096bd6'))
        if self.state=='running':
            p.setPen(QPen(QColor('#dce2ea'),3))
            p.drawEllipse(9,7,18,18)
            p.setPen(QPen(color,3,Qt.SolidLine,Qt.RoundCap))
            p.drawArc(9,7,18,18,(90-self.phase if self.percent<=0 else 90)*16,
                      -round((self.percent*3.6 if self.percent else 98)*16))
        else:
            icon('queue',color.name()).paint(p,8,6,20,20)
        p.setPen(color)
        p.drawText(34,0,84,32,Qt.AlignVCenter|Qt.AlignLeft,self.caption)
        p.end()



class QueueDialog(QDialog):
    labels=dict(queued='排队中',running='导出中',validating='验收中',cancelled='已取消',
                interrupted='已中断',completed='已导出',failed='导出失败')

    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.setWindowTitle('导出队列')
        self.setWindowFlag(Qt.WindowContextHelpButtonHint,False)
        self.resize(550,396)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(22,18,22,18)
        layout.setSpacing(12)
        self.header=label('','head')
        self.header.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        layout.addWidget(self.header)
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        self.list=QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideMiddle)
        layout.addWidget(self.list)
        self.detail=label('','dim')
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(40)
        self.detail.setMaximumHeight(70)
        layout.addWidget(self.detail)
        self.open=button('打开文件夹',self.browse)
        self.change=button('取消任务',self.act)
        row(layout,self.open,None,self.change,button('关闭',self.accept,'main'))
        self.list.currentRowChanged.connect(self.selected)
        self.list.itemDoubleClicked.connect(lambda _:self.browse())
        self.version=-1
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(300)
        self.refresh()

    def refresh(self):
        w=self.w
        if self.version!=w.jobs_version:
            self.version=w.jobs_version
            previous=self.list.currentRow()
            self.rows=w.db.history()
            self.list.blockSignals(True)
            self.list.clear()
            for key,data,state,detail in self.rows:
                self.list.addItem(f"{self.labels.get(state,state)}     {data['song']['title']}    ·    {data['song'].get('style','A')}   {data['height']}p  {data['fps']} fps")
            self.list.blockSignals(False)
            focus=next((i for i,r in enumerate(self.rows) if r[2]=='running'),0)
            self.list.setCurrentRow(previous if previous>=0 else focus)
            self.selected()
        self.progress.setVisible(bool(w.current or w.queue))
        self.progress.setRange(0,100 if w.activity.percent else 0)
        self.progress.setValue(w.activity.percent)
        text=w.activity.toolTip() if w.current or w.queue else f'导出记录  ·  {len(self.rows)}'
        if w.current and w.activity.percent:text=f'{w.activity.percent}%  ·  '+text
        self.header.setToolTip(text)
        self.header.setText(self.header.fontMetrics().elidedText(text,Qt.ElideMiddle,max(320,self.width()-52)))
        if not self.rows:self.detail.setText('还没有导出任务。选择歌曲后，点右上角的“导出”。')

    def selected(self):
        i=self.list.currentRow()
        self.open.setEnabled(i>=0)
        self.change.setVisible(i>=0)
        if i<0:return
        key,data,state,detail=self.rows[i]
        self.change.setText('取消任务' if state in ('running','queued') else '重新导出' if state=='completed' else '重试')
        msg=detail or data['folder']
        self.detail.setText(msg)
        self.detail.setToolTip(msg)

    def browse(self):
        i=self.list.currentRow()
        if i<0:return
        _,data,state,detail=self.rows[i]
        path=Path(detail).parent if state=='completed' else Path(data['folder'])
        if path.is_dir():open_folder(self.w,path)
        else:self.detail.setText('目录不存在，请检查保存位置')

    def act(self):
        if self.list.currentRow()<0:return
        if self.version!=self.w.jobs_version:
            self.refresh()
            return
        key,data,state,_=self.rows[self.list.currentRow()]
        if state in ('queued','running'):
            self.w.cancel_job(key)
            self.detail.setText('已请求取消')
        elif data['src']!=self.w.src or not data.get('hash') or data['hash']!=self.w.db.get('sha'):
            self.detail.setText('素材不一致，请回到工作台重新导出')
        else:
            if data['song'].get('artwork'):
                from .domain import Song
                data=dict(data,art_path=self.w.art_path(Song(**data['song'])))
            self.w.enqueue(data)
            self.list.setCurrentRow(-1)
        self.refresh()
