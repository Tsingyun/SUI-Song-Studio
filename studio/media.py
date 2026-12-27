"""流式媒体分析。与模型、GUI 及工程写入解耦。"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import numpy as np

FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def binary(name):
    base=Path(sys.executable).parent/'bin'/(name+'.exe')
    return str(base) if base.exists() else shutil.which(name) or name


def inspect(path):
    args=[binary("ffprobe"),"-v","error","-show_streams","-show_format","-of","json",str(path)]
    r=subprocess.run(args, capture_output=True, timeout=45, creationflags=FLAGS)
    if r.returncode:
        raise ValueError("无法读取素材，请确认文件完整且可解码")
    meta=json.loads(r.stdout)
    streams=meta["streams"]
    v=next((s for s in streams if s["codec_type"]=="video" and not s["disposition"].get("attached_pic")),None)
    a=[s for s in streams if s["codec_type"]=="audio"]
    if not v or not a:
        raise ValueError("需要同时含视频和音频的录播")
    duration=round(float(meta["format"].get("duration") or 0)*1000)
    if not duration:
        raise ValueError("时长未知，请先修复录播封装")
    return dict(length=duration,width=v["width"],height=v["height"],fps=v.get("avg_frame_rate","0/0"),
                start=meta["format"].get("start_time","0"),time_base=v["time_base"],video=v["index"],
                codec=v["codec_name"],audio=[dict(index=x["index"],name=x.get("tags",{}).get("title",
                x.get("tags",{}).get("language",x["codec_name"])),start=x.get("start_time","0")) for x in a])


def digest(path, cancel=lambda:False):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        while data:=f.read(2**20):
            if cancel():
                raise InterruptedError
            h.update(data)
    return h.hexdigest()


def candidates(features,minimum=35,gap=6):
    """每 250ms 一个响度、过零率和持续度样本。迟滞、连通域和边缘留白。"""
    if len(features)<4:
        return []
    level,zcr,duty=features.T
    noise=np.percentile(level,12)
    loud=np.percentile(level,92)
    if loud < -55:
        return []
    floor=max(-54,min(noise+7,loud-11))
    active=(level>=floor) & (duty>.60) & (zcr<.54)
    votes=np.convolve(active.astype(float),np.ones(min(12,len(level))),'same')
    mask=active & (votes>=min(8,len(level)))
    spans=[]
    for i in np.flatnonzero(mask).tolist():
        if not spans or (i-spans[-1][1])>gap*4:
            spans.append([i,i+1])
        else:
            spans[-1][1]=i+1
    out=[]
    for a,b in spans:
        if b-a<minimum*4 or active[a:b].mean()<.5:
            continue
        note="持续声床 · 核对 BGM 或连唱" if b-a>min(1800,len(level)*.85) else "持续音乐 · 需试听"
        out.append([max(0,a*250-1000),min(len(level)*250,b*250+1000),note])
    return out


def features_of(block):
    samples=np.frombuffer(block,dtype='<i2').astype(np.float32)/32768
    frames=samples.reshape(-1,25,80)
    peaks=np.max(np.abs(frames),axis=2)
    rms=np.sqrt((frames**2).mean(axis=(1,2)))
    sign=frames>=0
    zcr=(sign[:,:,1:]!=sign[:,:,:-1]).mean(axis=(1,2))
    duty=(peaks>np.maximum(.001,rms[:,None]*.5)).mean(axis=1)
    return peaks.ravel(),np.column_stack([20*np.log10(rms+1e-7),zcr,duty]).astype('f4')


def analyse(src,track,length,folder,cancel,progress,partial=None,segments=None,cache_home=None):
    folder=Path(folder)
    stat=Path(src).stat()
    progress(0,"核对录播内容")
    key=digest(src,cancel)
    if cache_home is not None:
        from .cache import wave_folder
        folder=wave_folder(cache_home,folder,key,track)
    else:folder.mkdir(exist_ok=True,parents=True)
    target=folder/f"{key}-{track}-v1.npz" if folder else None
    if target and target.is_file():
        try:
            with np.load(target,allow_pickle=False) as f:
                return f["fine"],f["features"],key
        except Exception:
            pass
    cmd=[binary('ffmpeg'),'-nostdin','-v','error','-i',str(src),'-map',f'0:a:{track}',
         '-vn','-ac','1','-af','aresample=8000:async=1:first_pts=0','-f','s16le','pipe:1']
    peaks,stats=[],[]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAGS) as proc:
        try:
            count=0
            last=time.monotonic()
            published=set()
            while block:=proc.stdout.read(160000):
                if cancel():
                    raise InterruptedError
                count+=len(block)
                fine,features=features_of(block+bytes((-len(block))%4000))
                peaks.append(fine)
                stats.append(features)
                progress(min(99,int(count*100/(length*16))),"生成波形并检测歌曲")
                if segments and len(stats)%6==0:
                    from .detection import ranked
                    # Edge refinement needs future audio. Only publish closed intervals.
                    complete=count//16-45000
                    # Bound repeated work on multi-hour recordings. The final pass
                    # still uses the original whole-stream reference levels.
                    base=max(0,len(stats)-180)
                    offset=base*10000
                    spans=ranked(np.concatenate(stats[base:]),peaks=np.concatenate(peaks[base:]))
                    closed=[]
                    for a,b,note in spans:
                        if base and a<60000:continue
                        if b+offset>complete or b+offset<complete-60000:continue
                        keypair=(a+offset,b+offset)
                        if keypair not in published:
                            closed.append([*keypair,note])
                            published.add(keypair)
                    if closed:segments((key,closed))
                if partial and (len(peaks)==1 or time.monotonic()-last>.8):
                    partial(np.concatenate(peaks))
                    last=time.monotonic()
            published=set()
            if proc.wait(timeout=8) or not count:
                raise ValueError("音频未完整解码")
        finally:
            if proc.poll() is None:
                proc.kill()
    if cancel():
        raise InterruptedError
    if stat.st_mtime_ns!=Path(src).stat().st_mtime_ns:
        raise ValueError("录播正在变化，已中止分析")
    fine,features=np.concatenate(peaks),np.concatenate(stats)
    if target:
        try:
            with tempfile.TemporaryDirectory(dir=folder) as td:
                temp=Path(td)/'wave.npz'
                np.savez(temp, fine=fine, coarse=np.maximum.reduceat(fine,np.arange(0,len(fine),100)),features=features)
                os.replace(temp,target)
        except OSError:progress(99,'波形缓存无法写入，当前结果仍可使用')
    return fine,features,key
