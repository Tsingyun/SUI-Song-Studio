"""独立导出进程。目标只以不可覆盖方式发布，进度通过任务目录传递。"""
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import traceback
from fractions import Fraction
import numpy as np
import psutil
from .domain import Song
from .resources import wait_memory,render_slot,commit_mib
from .media import binary, inspect, FLAGS, digest
from renderer.live_render import LiveRenderer


def scene(song, source, folder, height, fps, video=0, bitrate=18000000):
    main=folder/'main.lrc'
    trans=folder/'trans.lrc'
    main.write_text(song.lrc() or '[00:00.000]待添加歌词',encoding='utf8')
    trans.write_text(song.lrc(True),encoding='utf8')
    tk=song.tracking
    path=None
    if tk and tk['start']<=song.start and song.end<=tk['end']:
        path=folder/'face.json'
        frames=[dict(x=x,y=y) for x,y in tk['points']]
        path.write_text(json.dumps(dict(fps=4,proc_w=1280,frames=frames,offset=(song.start-tk['start'])/1000)))
    return dict(track=str(path) if path else None,source=source,cutStart=song.start/1000,duration=(song.end-song.start)/1000,
                style=song.style,artwork=song.artwork,
                editorial_mode=song.editorial_mode,editorial_strength=song.editorial_strength,
                title=song.title,artist=song.artist,vocal=song.vocal,album=song.album,
                lrc=str(main),trans=str(trans),res=height/1080,fps=fps,video=video,
                crop=song.crop,cover_sec=song.cover/1000,tail_sec=song.tail/1000,
                fade_sec=min(2.6,(song.end-song.start)/4000),nvencPreset='p6',bitrate=bitrate)


def command(args,cancel,timeout):
    with tempfile.TemporaryFile() as log:
        proc=subprocess.Popen([binary('ffmpeg'),'-nostdin','-v','error',*map(str,args)],
                              stdout=subprocess.DEVNULL,stderr=log,creationflags=FLAGS)
        deadline=time.monotonic()+timeout
        try:
            while proc.poll() is None:
                cancel()
                if time.monotonic()>deadline:
                    raise TimeoutError("FFmpeg 超时")
                time.sleep(.1)
            if proc.returncode:
                log.seek(0)
                raise ValueError(log.read(1600).decode('utf8','replace') or "FFmpeg 处理失败")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def publish(file, folder, title):
    stem=re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', title).strip(' .')[:80] or 'Song'
    if re.match(r'^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)',stem,re.I):stem='_'+stem
    for i in range(1,10001):
        path=folder/(stem+('' if i==1 else f' ({i})')+'.mp4')
        try:
            if os.name=='nt':
                os.rename(file,path)
            else:
                os.link(file,path)
            return path
        except FileExistsError:
            continue
    raise FileExistsError("同名成片过多")


def event_lag(reference,output,margin=2000):
    """Estimate offset in 8 kHz samples. Reject ambiguous tones and silence."""
    ref=reference.astype(float)
    buf=output.astype(float)
    if len(ref)<2400 or len(buf)!=len(ref)+2*margin or ref.std()<40:return None
    ref-=ref.mean()
    n=1<<(len(buf)+len(ref)-2).bit_length()
    cross=np.fft.irfft(np.fft.rfft(buf,n)*np.fft.rfft(ref[::-1],n),n)[len(ref)-1:len(buf)]
    squares=np.r_[0,np.cumsum(buf**2)]
    score=cross/np.sqrt(np.maximum(1,squares[len(ref):]-squares[:-len(ref)])*np.dot(ref,ref))
    peak=int(score.argmax())
    others=score[abs(np.arange(len(score))-peak)>320]
    if score[peak]<.55 or (len(others) and score[peak]-others.max()<.1):return None
    return peak-margin


def compare_audio(pcm,job,track,cancel):
    duration=job['duration']
    window=min(1.5,duration-1)
    lags=[]
    if window<.3:return lags
    for fraction in ((.06,.25,.5,.75,.94) if duration>=60 else (.1,.5,.9)):
        cancel()
        t=.3+fraction*(duration-window-1)
        start=round(8000*(job['cover_sec']+t))
        raw=subprocess.check_output([binary('ffmpeg'),'-v','error','-nostdin','-ss',str(job['cutStart']+t),
            '-i',job['source'],'-t',str(window),'-map',f'0:a:{track}','-af','aresample=8000:async=1:first_pts=0',
            '-ac','1','-f','s16le','-'],timeout=60,creationflags=FLAGS)
        ref=np.frombuffer(raw,dtype='<i2')
        lag=event_lag(ref,pcm[start-2000:start+len(ref)+2000])
        if lag is not None:
            lags.append(lag)
            if abs(lag)>400:raise ValueError(f'源音频与成片相差 {lag/8:.1f} ms，请复核素材时间戳')
    if len(lags)>=3 and abs(lags[-1]-lags[0])>320:
        raise ValueError('音频首尾相对漂移超过 40 ms，请复核时间轴')
    return lags


def check(path, job,frames,cancel,track):
    meta=inspect(path)
    r=subprocess.check_output([binary('ffprobe'),'-v','error','-show_entries',
        'stream=codec_type,nb_frames,duration,start_time,avg_frame_rate','-of','json',str(path)],
        timeout=45,creationflags=FLAGS)
    streams=json.loads(r)['streams']
    v,a=[next(x for x in streams if x['codec_type']==typ) for typ in ('video','audio')]
    fps=job['fps']
    if (meta['height']!=round(1080*job['res']) or meta['width']!=round(1920*job['res'])
            or Fraction(v['avg_frame_rate'])!=fps or int(v['nb_frames'])!=frames
            or any(abs(float(x['duration'])-frames/fps)>.06 or abs(float(x['start_time']))>.05 for x in (v,a))):
        raise ValueError("音视频时长、帧数或分辨率不符")
    command(['-xerror','-i',path,'-map','0:a:0','-ar',8000,'-ac',1,'-f','s16le',path.with_suffix('.pcm')],cancel,600)
    pcm=np.memmap(path.with_suffix('.pcm'),dtype='<i2',mode='r')
    try:
        first=round(job['cover_sec']*8000)
        last=first+round(job['duration']*8000)
        if len(pcm)<last-480 or (first>800 and np.max(np.abs(pcm[:first-800].astype(float)))>500):
            raise ValueError("片头声音或音轨长度异常")
        if not any(np.max(np.abs(pcm[i:i+8000].astype(float)))>50 for i in range(first,min(len(pcm),last),8000)):
            raise ValueError("音轨无有效声音")
        compare_audio(pcm,job,track,cancel)
    finally:
        pcm._mmap.close()
    del pcm
    # Verify representative decoded frames, excluding the intentional black tail.
    for part in (.15,.55,.75):
        t=job['cover_sec']+job['duration']*part
        raw=subprocess.check_output([binary('ffmpeg'),'-v','error','-ss',str(t),'-i',str(path),
            '-frames:v','1','-vf','scale=96:54,format=gray','-f','rawvideo','-'],timeout=30,creationflags=FLAGS)
        if len(raw)!=96*54 or max(raw)<15:
            raise ValueError("成片抽帧出现异常黑屏")


def export(data,progress,cancel):
    with render_slot(progress,cancel):
        return _export(data,progress,cancel)


def _export(data,progress,cancel):
    src=data['src']
    song=Song(**data['song'])
    if song.style in ('B','C') and song.artwork:
        import hashlib
        art=Path(data.get('art_path',''))
        if song.style=='C' and not art.is_file():
            song.artwork=''
        elif not art.is_file() or hashlib.sha256(art.read_bytes()).hexdigest()!=song.artwork:
            raise ValueError('封面文件缺失或已改变，请重新选择专辑封面或移除封面')
        else:song.artwork=str(art)
    stat=Path(src).stat()
    meta=inspect(src)
    song.validate(meta['length'])
    if data.get('hash') and digest(src,lambda:cancel())!=data['hash']:
        raise ValueError("录播内容变化，请重新载入")
    folder=Path(data['folder'])
    folder.mkdir(exist_ok=True,parents=True)
    height,fps,rate=data['height'],data['fps'],data['bitrate']
    if height not in (1080,1440,2160) or fps not in (30,60):
        raise ValueError('不支持的规格')
    if shutil.disk_usage(folder).free < (song.end-song.start+song.cover+song.tail)*(rate+500000)/3000+100*2**20:
        raise ValueError("可用空间不足，请更换输出位置")
    os.environ.update(FFMPEG_BIN=binary('ffmpeg'),FFPROBE_BIN=binary('ffprobe'))
    with tempfile.TemporaryDirectory(dir=folder,prefix='.sui-') as td:
        temp=Path(td)
        job=scene(song,src,temp,height,fps,meta['video'],rate)
        if song.style=='C':
            from .rhythm import extract
            progress(0,'分析节拍与能量')
            job['rhythm']=extract(src,data['track'],song.start,song.end,cancel)
        silent=temp/'render.mp4'
        out=temp/'result.mp4'
        use=data.get('encoder','auto')
        modes={'auto':[(False,False),(True,False),(True,True)],'cpu':[(True,True)],'nvenc':[(False,False),(True,False)]}[use]
        for attempt,(cpu,soft) in enumerate(modes):
            available=wait_memory(height,progress,cancel)
            job.update(cpu_decode=cpu,software=soft,compact=available<5500 or attempt>0)
            label='x264' if soft else ('CPU → NVENC' if cpu else 'NVDEC → NVENC')
            progress(1,label)
            renderer=LiveRenderer(job,str(silent))
            def frame(i,total):
                cancel()
                if i%fps==0:
                    if commit_mib()<512:
                        raise MemoryError('系统可提交内存过低，已停止本次渲染')
                    progress(2+round(90*i/total),label)
            renderer.on_frame=frame
            renderer.cancel_check=cancel
            try:
                renderer.run()
                break
            except (RuntimeError,TimeoutError,subprocess.SubprocessError,MemoryError) as exc:
                cancel()
                if attempt+1==len(modes):
                    if isinstance(exc,MemoryError) or commit_mib()<1024:
                        raise MemoryError('渲染期间系统内存不足，关闭其他高负载任务后重试') from exc
                    raise
                progress(0,'编码管道异常，释放资源后切换备用路径')
                renderer=None
                import gc
                gc.collect()
                time.sleep(.4)
        frames=renderer.cover_frames+renderer.body_frames+round(job['tail_sec']*fps)
        progress(94,'混流')
        delay=round(renderer.cover_frames*48000/fps)
        duration=renderer.body_frames/fps
        filt=(f'aresample=48000:async=1:first_pts=0,atrim=duration={duration},asetpts=PTS-STARTPTS,'
              f'afade=t=out:st={max(0,duration-.45)}:d=0.45,adelay={delay}S:all=1,apad,asetpts=N/SR/TB')
        command(['-i',silent,'-ss',song.start/1000,'-t',duration,'-i',src,
                 '-map','0:v:0','-map',f"1:a:{data['track']}",'-af',filt,'-t',frames/fps,
                 '-c:v','copy','-c:a','aac','-b:a','256k','-movflags','+faststart',out],cancel,1800)
        progress(97,'验收')
        check(out,job,frames,cancel,data['track'])
        cancel()
        final=Path(src).stat()
        if (stat.st_size,stat.st_mtime_ns,stat.st_ino)!=(final.st_size,final.st_mtime_ns,final.st_ino):
            raise ValueError('原录播在渲染期间发生变化，未发布')
        return str(publish(out,folder,song.title))


def worker(folder):
    folder=Path(folder)
    def report(percent,message):
        tmp=folder/'status.new'
        tmp.write_text(json.dumps([percent,message]),encoding='utf8')
        for attempt in range(10):
            try:
                os.replace(tmp,folder/'status')
                break
            except PermissionError:
                if attempt==9:raise
                time.sleep(.01)
    def cancel():
        if (folder/'stop').exists() or not psutil.pid_exists(data['parent']):
            raise InterruptedError()
    try:
        data=json.loads((folder/'job').read_text(encoding='utf8'))
        cancel()
        report(0,'校验素材')
        path=export(data,report,cancel)
        report(100,path)
    except InterruptedError:
        report(-2,'已取消')
    except BaseException as exc:
        (folder/'error.log').write_text(traceback.format_exc(),encoding='utf8')
        report(-1,str(exc)[:300] or type(exc).__name__)
