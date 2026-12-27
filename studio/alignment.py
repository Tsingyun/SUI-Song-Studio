"""Only called from the explicit alignment button. Never import a model here."""
import json
from pathlib import Path
import shutil, subprocess,sys,tempfile,time
from difflib import SequenceMatcher
from .media import binary, FLAGS
from .domain import stamp,Song

MODEL='speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch'

def suggest(lines,tokens):
    clean=lambda text:''.join(x for x in text.lower() if x.isalnum())
    parts=[clean(x) for x in lines]
    ref=''.join(parts)
    observed=[(c,t) for text,t in tokens for c in clean(text)]
    match=SequenceMatcher(None,ref,''.join(c for c,_ in observed),autojunk=False)
    mapping={a+i:observed[b+i][1] for a,b,n in match.get_matching_blocks() for i in range(n)}
    out=[]
    start=0
    for i,part in enumerate(parts):
        ratio=sum(j in mapping for j in range(start,start+len(part)))/max(1,len(part))
        if len(part)>=2 and start in mapping and ratio>=.65:
            out.append((i,mapping[start],ratio))
        start+=len(part)
    return out

def align_timed(lines,tokens,expected):
    """Estimate a consensus lag, then search locally to disambiguate refrains."""
    from statistics import median
    anchors=suggest(lines,tokens)
    if any(t is None for t in expected):return anchors
    offsets=[t-expected[i] for i,t,_ in anchors]
    if not offsets:return []
    votes=max(([x for x in offsets if abs(x-d)<=1400] for d in offsets),key=len)
    if len(votes)<3 or len(votes)<=len(offsets)/2:
        return [(i,t,c) for i,t,c in anchors if abs(t-expected[i])<=2000]
    drift=round(median(votes))
    out=[]
    for i,(line,base) in enumerate(zip(lines,expected)):
        predicted=base+drift
        nearby=[(c,t) for c,t in tokens if predicted-1400<=t<=predicted+12000]
        matches=suggest([line],nearby)
        if matches and abs(matches[0][1]-predicted)<=1400:
            _,t,c=matches[0]
        else:
            # Flag projection separately from direct observations in the diff.
            t,c=predicted,0
        out.append((i,t,c))
    # Robust local lag: ignore isolated jumps and interpolate slowly changing tempo.
    direct=[(i,t-expected[i]) for i,t,c in out if c>0]
    if len(direct)<4:return out
    clean=[]
    for k,(i,delta) in enumerate(direct):
        around=[v for j,v in direct[max(0,k-2):k+3] if j!=i and abs(expected[j]-expected[i])<=40000]
        if len(around)<2 or abs(delta-median(around))<=650:
            clean.append((i,delta))
    if len(clean)<3:return out
    import numpy as np
    positions=[expected[i] for i,_ in clean]
    if any(x>=y for x,y in zip(expected,expected[1:])):return []
    smooth=[median([v for _,v in clean[max(0,k-1):k+2]]) for k in range(len(clean))]
    trend=np.interp(expected,positions,smooth)
    keep=dict(clean)
    return [(i,t,c) if i in keep else (i,expected[i]+round(trend[i]),0) for i,t,c in out]


def review_changes(w,s,changes):
    from PySide6.QtWidgets import QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView
    from PySide6.QtCore import Qt
    from .window import form,label
    table=QTableWidget(len(changes),4)
    table.setMinimumSize(590,305)
    table.setHorizontalHeaderLabels(['原时间','建议时间','依据','歌词'])
    table.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setShowGrid(False)
    for row,(i,target,score) in enumerate(changes):
        values=[stamp(s.at(i)) if s.at(i)!=None else '未定时',stamp(target),
                f'文字 {score:.0%}' if score else '偏移推算',s.rows[i].text]
        for col,text in enumerate(values):
            item=QTableWidgetItem(text)
            item.setToolTip(text)
            if col==0:
                item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked)
            table.setItem(row,col,item)
    count=sum(c>0 for _,_,c in changes)
    if not form(w,'核对对轴建议',[('',label(f'文字匹配 {count} 行，推算 {len(changes)-count} 行。仅应用勾选行，可撤销。','dim')),('',table)]):
        return []
    return [x for row,x in enumerate(changes) if table.item(row,0).checkState()==Qt.Checked]


def run_task(task,python,model,src,track,a,b,lines,expected,sha):
    from .media import digest
    if digest(src,task.isInterruptionRequested)!=sha:
        raise ValueError('录播已变化，已中止对轴')
    stat=Path(src).stat()
    with tempfile.TemporaryDirectory() as folder:
        audio=Path(folder)/'part.wav'
        result=Path(folder)/'tokens.json'
        script=Path(__file__).with_name('offline_asr.py')
        for cmd in ([binary('ffmpeg'),'-nostdin','-v','error','-ss',str(a/1000),'-i',src,
                     '-t',str((b-a)/1000),'-map',f'0:a:{track}','-ac','1','-ar','16000',str(audio)],
                    [str(python),'-I',str(script),str(model),str(audio),str(result)]):
            if task.isInterruptionRequested():raise InterruptedError
            if Path(src).stat().st_mtime_ns!=stat.st_mtime_ns:raise ValueError('素材已变化')
            start=time.monotonic()
            with subprocess.Popen(cmd,creationflags=FLAGS,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as p:
                while p.poll() is None:
                    if task.isInterruptionRequested() or time.monotonic()-start>600:
                        p.kill()
                        if task.isInterruptionRequested():raise InterruptedError
                        raise TimeoutError('本地识别超时')
                    time.sleep(.15)
                if p.returncode:raise ValueError('本地识别失败，请检查 FunASR 环境与模型。原轴未变化。')
        if Path(src).stat().st_mtime_ns!=stat.st_mtime_ns:raise ValueError('素材已变化')
        return align_timed(lines,json.loads(result.read_text(encoding='utf8')),expected)

def request(w):
    from PySide6.QtWidgets import QMessageBox,QProgressDialog
    from PySide6.QtCore import Qt
    from .window import form,combo,label
    s=w.song
    if not s or not s.rows:return w.message('先载入歌词')
    sha=w.db.get('sha')
    if not sha:return w.warn('请等待素材分析完成')
    model=Path.home()/'.cache/modelscope/hub/models/iic'/MODEL
    python=sys.executable
    if getattr(sys,'frozen',False):
        base=Path.home()/'AppData/Local/Programs/Python'
        python=next((str(p) for p in sorted(base.glob('Python3*/python.exe')) if p.is_file()),None)
    if not python or 'WindowsApps' in python or not (model/'model.pt').exists():
        return w.warn('可选组件不可用。需要用户目录 Python、FunASR 与 ModelScope 中文 Paraformer 缓存（模型约 1 GB，另需推理运行库和数 GB 内存）。不会自动下载安装。')
    scope=combo(['整首','所选行（须已定时）'])
    if not form(w,'授权一次本地 AI 对轴',[('范围',scope),('',label('本次将用 CPU 运行已有中文模型。只生成建议，不上传。'))]):return
    ids=list(range(len(s.rows)))
    a,b=s.start,s.end
    if scope.currentIndex():
        ids=w.selected()
        if not ids or any(s.at(i) is None for i in ids) or ids!=list(range(ids[0],ids[-1]+1)):
            return w.warn('请选连续的已定时行')
        a=max(a,s.start+s.at(ids[0])-2000)
        b=min(b,s.start+s.at(ids[-1])+8000)
    if not 0<b-a<=900000:return w.warn('请使用 15 分钟以内的有效片段')
    src,track,lines=w.src,w.tracks.currentIndex(),[s.rows[i].text for i in ids]
    expected=[s.at(i)+s.start-a if s.at(i) is not None else None for i in ids]
    snapshot=s.data()
    progress=QProgressDialog('本地模型识别中…','取消',0,0,w)
    progress.setWindowModality(Qt.WindowModal)
    progress.show()
    def done(results):
        cancelled=progress.wasCanceled()
        progress.close()
        if cancelled or s is not w.song or snapshot!=s.data() or track!=w.tracks.currentIndex() or sha!=w.db.get('sha'):return
        changes=[]
        for n,t,confidence in results:
            i=ids[n]
            target=t+a-s.start
            if 0<=target<s.end-s.start:
                changes.append((i,target,confidence))
        if not changes or not any(c for _,_,c in changes):return w.message('无可靠起点，保留原轴')
        changes=review_changes(w,s,changes)
        if not changes or s is not w.song or snapshot!=s.data() or track!=w.tracks.currentIndex():return
        trial=Song(**snapshot)
        for i,t,_ in changes:trial.move(i,t)
        timed=[trial.at(i) for i,r in enumerate(trial.rows) if r.ms is not None]
        if any(x>=y for x,y in zip(timed,timed[1:])):
            return w.warn('候选会造成时间逆序或越过选区，请缩小选区重试。原稿未修改。')
        for i,t,_ in changes:s.move(i,t)
        w.save()
    task=w.background(lambda t:run_task(t,python,model,src,track,a,b,lines,expected,sha),done,
                      lambda e:(progress.close(),w.message(e)))
    progress.canceled.connect(task.requestInterruption)

