"""桌面工作台视图，控件事件交给 Window。"""
from PySide6.QtCore import Qt,QRect
from PySide6.QtGui import QFont,QColor,QPainter,QPen,QLinearGradient,QPainterPath
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QFrame,
    QListWidget,QLineEdit,QTableWidget,QHeaderView,QSplitter,QCheckBox,QComboBox,QProgressBar,
    QAbstractItemView,QSpinBox,QDialog,QDialogButtonBox,QFormLayout)
from .wave import Wave
from .domain import stamp
from .controls import Choice,Toggle,Segments,clip_list,FieldNumber


from .design import STYLE,icon,action,menu
from PySide6.QtWidgets import QSizePolicy,QStackedWidget

def button(text,fn,style='',tip=''):
    b=QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda:fn())
    b.setToolTip(tip)
    return b


def label(text,kind=''):
    l=QLabel(text)
    l.setObjectName(kind)
    l.setTextFormat(Qt.PlainText)
    return l


def row(layout,*items):
    line=QHBoxLayout()
    line.setSpacing(6)
    for item in items:
        if item is None: line.addStretch()
        elif isinstance(item,tuple): line.addWidget(*item)
        else: line.addWidget(item)
    layout.addLayout(line)
    return line


def panel(margin=12):
    w=QWidget()
    w.setObjectName('panel')
    box=QVBoxLayout(w)
    box.setContentsMargins(margin,margin,margin,margin)
    box.setSpacing(9)
    return w,box


class Monitor(QWidget):
    def __init__(self):
        super().__init__()
        self.image=None
        self.setMinimumSize(320,180)

    def show_frame(self,image):
        self.image=image
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        w,h=self.width(),self.height()
        p.setRenderHint(QPainter.Antialiasing)
        path=QPainterPath()
        path.addRoundedRect(0,0,w,h,10,10)
        p.setClipPath(path)
        p.fillRect(self.rect(),QColor('#151518'))
        if self.image and not self.image.isNull():
            size=self.image.size().scaled(self.size(),Qt.KeepAspectRatio)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRect((w-size.width())//2,(h-size.height())//2,size.width(),size.height()),self.image)
        else:
            p.setPen(QColor('#d0d0d5'))
            p.drawText(self.rect(),Qt.AlignCenter,'正在准备预览…')
        p.end()


def build(w):
    from .delivery import Activity
    w.setWindowTitle('SUI Song Studio')
    w.resize(1460,900)
    w.setWindowIcon(icon('wave','#087af1'))
    w.setMinimumSize(1024,650)
    w.setStyleSheet(STYLE)
    w.pages=QStackedWidget()
    w.setCentralWidget(w.pages)
    start=QWidget()
    start.setObjectName('paper')
    w.pages.addWidget(start)
    startbox=QHBoxLayout(start)
    startbox.setSpacing(0)
    startbox.setContentsMargins(0,0,0,0)
    main,launch=panel(36)
    startbox.addWidget(main,5)
    launch.addStretch(5)
    mark=label('')
    mark.setPixmap(icon('wave','white').pixmap(56,56))
    mark.setAlignment(Qt.AlignCenter)
    mark.setFixedSize(88,88)
    mark.setStyleSheet('background:#1276e8;border-radius:20px;')
    launch.addWidget(mark,0,Qt.AlignCenter)
    launch.addSpacing(5)
    launch.addWidget(label('SUI Song Studio','hero'),0,Qt.AlignCenter)
    launch.addWidget(label('拖入录播，自动找出歌曲片段','dim'),0,Qt.AlignCenter)
    launch.addSpacing(23)
    w.recent=button('继续上次工程',w.open_recent,'link')
    for b in (action('import','导入录播',w.import_source,'  导入录播','main'),
              action('open','打开工程',w.open_project,'  打开工程',''),w.recent):
        b.setFixedSize(248,39)
        launch.addWidget(b,0,Qt.AlignCenter)
    launch.addWidget(button('清理缓存…',w.manage_cache,'quiet'),0,Qt.AlignCenter)
    w.welcome_status=label('','dim')
    w.welcome_status.setWordWrap(True)
    w.welcome_status.setMaximumWidth(380)
    launch.addWidget(w.welcome_status,0,Qt.AlignCenter)
    w.opening=QProgressBar()
    w.opening.setRange(0,0)
    w.opening.setTextVisible(False)
    w.opening.setFixedWidth(246)
    w.opening.hide()
    launch.addWidget(w.opening,0,Qt.AlignCenter)
    launch.addStretch(6)
    projects=w.home/'Projects'
    recent=sorted(projects.glob('*/project.sqlite'),key=lambda p:p.stat().st_mtime,reverse=True)[:9]
    if recent:
        history,box=panel(30)
        history.setObjectName('sidebar')
        startbox.addWidget(history,3)
        box.addSpacing(24)
        box.addWidget(label('最近工程','head'))
        box.addSpacing(8)
        recent_list=QListWidget()
        clip_list(recent_list)
        box.addWidget(recent_list)
        from datetime import datetime
        import re
        for project in recent:
            name=project.parent.name.rsplit('-',1)[0]
            stamp_match=re.match(r'^录制-\d+-(\d{4})(\d{2})(\d{2})-(\d\d)(\d\d)\d\d-\d+-(.+)',name)
            if stamp_match:
                y,mo,d,h,minute,name=stamp_match.groups()
                date=f'{y}/{mo}/{d}    {h}:{minute}  开播'
            else:date=datetime.fromtimestamp(project.stat().st_mtime).strftime('%Y/%m/%d    %H:%M  更新')
            recent_list.addItem('   '+name+'\n'+date)
            recent_list.item(recent_list.count()-1).setToolTip(str(project))
        w.recent_list=recent_list
        recent_list.setCursor(Qt.PointingHandCursor)
        recent_list.setAccessibleName('最近工程，单击打开')
        def launch_project(item):
            if not w.loading:w.open_project(recent[recent_list.row(item)])
        recent_list.itemClicked.connect(launch_project)
        recent_list.itemActivated.connect(launch_project)
        recent_list.setCurrentRow(-1)

    root=QWidget()
    root.setObjectName('paper')
    w.pages.addWidget(root)
    v=QVBoxLayout(root)
    v.setContentsMargins(0,0,0,0)
    v.setSpacing(0)
    bar,tools=panel(12)
    bar.setObjectName('bar')
    tools.setContentsMargins(15,9,17,9)
    v.addWidget(bar)
    w.project_name=label('未打开工程','dim')
    w.project_name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    w.mode=button('成片预览',w.refresh_frame,'quiet','关闭后显示原始录播')
    w.mode.setCheckable(True)
    w.mode.setChecked(True)
    w.activity=Activity(w)
    w.export_button=action('export','导出成片   Ctrl+E',w.quick_export,' 导出','main')
    w.export_button.setEnabled(False)
    w.save_label=label('','dim')
    w.project_name.setObjectName('project')
    w.project_name.setAlignment(Qt.AlignCenter)
    row(tools,action('side','显示或隐藏歌曲列表',lambda:w.left.setVisible(not w.left.isVisible())),
        action('open','打开工程   Ctrl+O',w.open_project),action('import','导入录播',w.import_source,' 导入','quiet'),
        label('   '),action('undo','撤销   Ctrl+Z',lambda:w.undo(-1)),action('redo','重做   Ctrl+Y',lambda:w.undo(1)),
        w.activity,(w.project_name,1),action('right','显示或隐藏检查器',lambda:w.inspector.setVisible(not w.inspector.isVisible())),
        label(' '),menu('导出设置',[('导出设置与批量导出…',w.export_dialog),('恢复每次询问',w.ask_again),('打开成片文件夹',w.open_output),('清理缓存…',w.manage_cache)]),
        w.export_button)
    splitter=QSplitter(Qt.Horizontal)
    v.addWidget(splitter,1)
    splitter.setHandleWidth(1)
    w.left,left=panel()
    w.left.setObjectName('sidebar')
    splitter.addWidget(w.left)
    w.left.setMinimumWidth(184)
    w.left.setMaximumWidth(340)
    w.count=label('0','count')
    row(left,label('歌曲任务','head'),w.count,None,action('plus','从播放头新增歌曲',w.add_song),
        menu('片段操作',[('重新检测',w.scan),('查找遗漏片段',w.find_more),('停止检测',w.cancel_scan),('拆分当前片段',w.split_song),('合并下一首',w.merge),('删除当前片段',w.delete_song)]))
    w.list=QListWidget()
    clip_list(w.list)
    w.list.setTextElideMode(Qt.ElideRight)
    w.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    w.list.currentRowChanged.connect(w.choose)
    left.addWidget(w.list,3)
    left.addWidget(button('查找遗漏片段',w.find_more,'link'))
    center,m=panel(16)
    m.setContentsMargins(16,10,16,10)
    center.setObjectName('viewer')
    splitter.addWidget(center)
    w.info=label('等待录播','dim')
    w.tracks=Choice()
    w.tracks.setAccessibleName('预览与导出音轨')
    w.tracks.setFixedWidth(104)
    w.tracks.currentIndexChanged.connect(w.change_track)

    w.clip_title=label('','head')
    w.clip_title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    w.tracks.setParent(center)
    w.tracks.hide()
    def track():
        from PySide6.QtWidgets import QMenu
        choices=QMenu(center)
        for i in range(w.tracks.count()):
            a=choices.addAction(w.tracks.itemText(i))
            a.setCheckable(True)
            a.setChecked(i==w.tracks.currentIndex())
            a.triggered.connect(lambda _,n=i:w.tracks.setCurrentIndex(n))
        choices.exec(settings.mapToGlobal(settings.rect().bottomLeft()))
        choices.deleteLater()
    settings=menu('预览设置',[('C · 模式与强度…',w.editorial_settings),('重新匹配专辑封面',w.retry_cover),('自选专辑封面…',w.choose_art),('移除专辑封面',w.clear_art),('取景、跟踪与片头…',w.framing),('选择音轨…',track)])
    heading,layout=panel(0)
    heading.setObjectName('viewer')
    w.styles=Segments(['A','B','C'],w.switch_style)
    w.styles.setFixedWidth(138)
    for i,tip in enumerate(('A · 沉浸实况','B · 唱片内页，自动匹配专辑封面','C · 实验音乐杂志，再次点击调节模式与强度')):
        w.styles.group.button(i).setToolTip(tip)
        w.styles.group.button(i).setAccessibleName(tip)
    row(layout,(w.clip_title,1),w.styles,w.mode,button('全屏',w.full_preview,'quiet','F11 进入或退出全屏'),settings)
    m.addWidget(heading)
    w.monitor=Monitor()
    m.addWidget(w.monitor,1)
    w.time=label('00:00.000','time')
    w.play_btn=action('play','播放或暂停   空格',w.play,size=24)
    w.loop=action('loop','循环试听')
    w.loop.setCheckable(True)
    w.range_label=label('—','dim')
    row(m,w.time,None,action('prev','上一帧',lambda:w.nudge(-1)),w.play_btn,
        action('next','下一帧',lambda:w.nudge(1)),None,w.loop,button('听开头',lambda:w.audition_edge(False),'quiet'),button('听结尾',lambda:w.audition_edge(True),'quiet'),button('片头',w.show_cover,'quiet'))
    w.inspector,outer=panel(14)
    w.inspector.setMinimumWidth(342)
    splitter.addWidget(w.inspector)
    splitter.setStretchFactor(1,1)
    splitter.setChildrenCollapsible(False)
    splitter.setSizes([245,842,350])
    fields=outer
    fields.setSpacing(6)
    row(fields,label('歌曲名称','head'),None,action('music','浏览本地歌单',w.browse_catalog,' 歌单','quiet'),
        menu('更多资料',[('编辑演唱者、专辑与版本…',w.details),('选择本地歌单…',w.catalog),('导入本地歌词库…',w.import_library)]))
    w.fields={}
    edit=QLineEdit()
    edit.setMinimumHeight(36)
    edit.setAccessibleName('歌曲名称，可在同一栏补充原唱')
    edit.setPlaceholderText('输入歌名，或 歌名 - 原唱')
    edit.setClearButtonEnabled(True)
    fields.addWidget(edit)
    edit.textEdited.connect(w.commit_fields)
    edit.returnPressed.connect(w.commit_fields)
    w.fields['title']=edit
    w.online=Toggle('联网匹配')
    w.online.setChecked(not (w.home/'offline').exists())
    w.online.toggled.connect(w.network_changed)
    w.search_btn=action('search','重新匹配',w.search,' 重试','quiet')
    row(fields,w.online,None,w.search_btn,button('导入歌词',w.load_file,'quiet'),
        menu('歌词操作',[('粘贴歌词…',w.paste),('用同场 SRT 校时…',w.sync_subtitles),('恢复原始 LRC',w.restore),('AI 智能对轴…',w.align)]))
    w.match_label=label('','head')
    w.match_label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    w.alternatives=button('更换版本',w.alternate,'link')
    row(fields,(w.match_label,1),w.alternatives)
    w.summary=label('','dim')
    w.summary.setWordWrap(True)
    w.summary.setMaximumHeight(37)
    fields.addWidget(w.summary)
    w.versions=QListWidget()
    clip_list(w.versions,True)
    w.versions.itemClicked.connect(lambda item:w.select_version(w.versions.row(item)))
    w.versions.itemActivated.connect(lambda item:w.select_version(w.versions.row(item)))
    w.versions.setMinimumHeight(63)
    w.versions.setMaximumHeight(160)
    fields.addWidget(w.versions,1)
    r=outer
    w.lyric_info=label('','dim')
    w.lyric_info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    r.addWidget(w.lyric_info)
    w.table=QTableWidget(0,3)
    w.table.setHorizontalHeaderLabels(['片内时间','歌词','译文'])
    w.table.setColumnWidth(0,96)
    w.table.setColumnWidth(2,78)
    w.table.setWordWrap(False)
    w.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
    w.table.verticalHeader().hide()
    w.table.verticalHeader().setDefaultSectionSize(39)
    w.table.setAlternatingRowColors(False)
    w.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
    w.table.setShowGrid(False)
    w.table.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.table.itemChanged.connect(w.edit_line)
    w.table.cellClicked.connect(w.jump_line)
    w.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    w.table.setAccessibleName('片内时间、歌词与译文')
    w.empty_lyrics=button('粘贴歌词或手动输入…',w.paste,'link')
    r.addWidget(w.empty_lyrics,0,Qt.AlignLeft)
    w.space=QWidget()
    r.addWidget(w.space,1)
    r.addWidget(w.table,1)
    w.lyric_tools,r=panel(0)
    outer.addWidget(w.lyric_tools)
    w.translation=Toggle('译文')
    w.translation.toggled.connect(lambda on:w.table.setColumnHidden(2,not on))
    row(r,w.translation,action('plus','插入新行',lambda:w.insert_line(False)),menu('编辑歌词行',[
        ('复制当前行',lambda:w.insert_line(True)),('删除所选行',w.remove_lines),('选区调整…',w.adjust)]),
        None,button('对齐播放头',w.mark_line,'link'))
    w.offset=FieldNumber()
    w.offset.setRange(-36000000,36000000)
    w.offset.setSuffix(' ms')
    w.offset.setSingleStep(50)
    w.offset.setButtonSymbols(QSpinBox.NoButtons)
    w.offset.setKeyboardTracking(False)
    w.offset.valueChanged.connect(w.offset_changed)
    row(r,label('整体偏移','dim'),(w.offset,1),action('minus','提前 50 毫秒',w.offset.stepDown,size=15),
        action('plus','延后 50 毫秒',w.offset.stepUp,size=15),button('选区调整',w.adjust))
    bottom,b=panel(12)
    bottom.setObjectName('timeline')
    b.setContentsMargins(18,8,18,12)
    v.addWidget(bottom)
    w.wave=Wave()
    w.wave.setToolTip('拖动入点与出点，滚轮缩放，Shift + 滚轮平移')
    w.wave.seek.connect(w.seek)
    w.wave.bounds.connect(w.bounds)
    w.wave.changing.connect(lambda a,b:w.range_summary.setText(f'{stamp(a)}   –   {stamp(b)}'))
    w.range_summary=label('','dim')
    w.anchor_label=label('','dim')
    advanced,ab=panel(0)
    advanced.hide()
    b.addWidget(advanced)
    row(ab,button('入点  I',lambda:w.trim(True),'quiet'),
        button('出点  O',lambda:w.trim(False),'quiet'),action('cut','从播放头拆分',w.split_song),
        w.range_label,None,action('flag','设伴奏零点',w.anchor,' 设零点','quiet'),w.anchor_label,None,
        action('fit','缩放至当前片段',w.wave.fit),action('minus','缩小',lambda:w.wave.zoom(2)),button('全场',lambda:w.wave.zoom(1e8),'quiet'),
        action('plus','放大',lambda:w.wave.zoom(.5)))
    w.wave.setMinimumHeight(84)
    w.wave.setMaximumHeight(92)
    def expand():
        opened=advanced.isHidden()
        advanced.setVisible(opened)
        w.wave.setMaximumHeight(160 if opened else 92)
        w.wave.setMinimumHeight(112 if opened else 84)
        trim.setText('收起工具' if opened else '精调片段')
    trim=button('精调片段',expand,'link')
    w.restore_cut=button('恢复检测范围',w.restore_bounds,'link')
    row(b,label('片段范围','caption'),w.range_summary,None,w.restore_cut,trim)
    b.addWidget(w.wave)
    footer,f=panel(6)
    f.setContentsMargins(18,6,18,6)
    footer.setObjectName('footer')
    v.addWidget(footer)
    w.status=label('','dim')
    w.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    w.progress=QProgressBar()
    w.progress.setFixedWidth(150)
    w.progress.setTextVisible(False)
    w.progress.hide()
    w.stats=label('','dim')
    row(f,w.info,label('    '),w.stats,label('    '),(w.status,1),w.progress,w.save_label)
    w.chrome=[bar,w.left,w.inspector,heading,bottom,footer]
    w.info.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Preferred)
    for view,options in [(w.list,[('新增歌曲',w.add_song),('拆分片段',w.split_song),('合并下一首',w.merge),('删除片段',w.delete_song)]),
                         (w.table,[('对齐播放头',w.mark_line),('插入一行',lambda:w.insert_line(False)),
                         ('复制当前行',lambda:w.insert_line(True)),('删除所选行',w.remove_lines),('调整选区…',w.adjust)])]:
        view.setContextMenuPolicy(Qt.ActionsContextMenu)
        for name,fn in options:
            view.addAction(name).triggered.connect(lambda _,f=fn:f())
