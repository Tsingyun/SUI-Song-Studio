"""Offline LRC-first experiment against pinned MIT renderer. Run network.py once for optional timestamps."""
import sys, time, re, json, hashlib, subprocess as sp
from pathlib import Path
root=Path(__file__).resolve().parents[1]
base=root/'scratch'
d=base/('gpu' if '--gpu' in sys.argv else 'software')
d.mkdir(parents=True,exist_ok=True)
repo=root/'research/cutter'
assert sp.check_output(['git','-C',repo,'rev-parse','HEAD']).decode().strip()=='af1050f5e5c3948913b8f50a11fe01c2325c1ecd'
assert not sp.check_output(['git','-C',repo,'diff','HEAD','--','renderer/live_render.py'])
sys.path.insert(0,str(repo))
from renderer.live_render import LiveRenderer, parse_lrc

def run(*args):
    sp.run(['ffmpeg','-nostdin','-y','-v','error',*map(str,args)],check=True,timeout=90)

def info(p):
    return json.loads(sp.check_output(['ffprobe','-v','error','-show_entries',
        'stream=codec_name,width,height,duration,nb_frames,start_time','-of','json',p]))['streams']

def lines(raw,anchor,cut,delta,ratio=1):
    # Positive file offset advances lyrics. Positive UI delta delays them.
    offset=int(re.search(r'\[offset:([+-]?\d+)\]',raw,re.I)[1]) if re.search(r'\[offset:',raw,re.I) else 0
    out=[]
    for row in raw.splitlines():
        body=re.sub(r'^(?:\[\d+:\d+(?:\.\d+)?\])+','',row)
        for m,s,f in re.findall(r'\[(\d+):([0-5]\d)(?:\.(\d{1,3}))?\]',row):
            ms=int(m)*60000+int(s)*1000+int(f.ljust(3,'0'))
            out.append((anchor-cut+round((ms-offset)*ratio)+delta,body))
    return sorted(out)

def stamp(ms):
    return '[%02d:%02d.%03d]'%(ms//60000,ms//1000%60,ms%1000)

assert lines('[offset:+125]\n[00:01.2][00:02.345]A',1400,1000,50)==[(1525,'A'),(2670,'A')]
assert lines('[offset:-200]\n[00:02]X',0,0,0,1.01)==[(2222,'X')]
src=d/'input.mp4'
run('-f','lavfi','-i','testsrc2=size=1280x720:rate=30:duration=12','-f','lavfi','-i',
    'sine=f=330:r=48000:d=12','-c:v','libx264','-preset','ultrafast','-c:a','aac',src)
for ext in ['mp4','flv','mkv','mov']:
    path=src.with_suffix('.'+ext)
    if path!=src: run('-i',src,'-c','copy',path)
    assert len(info(path))==2
    run('-ss','1','-i',path,'-t','2','-vf','scale=320:-2','-f','null','-')
    print('IMPORT',ext)
ts=base/'晴天 周杰伦.json'
stamps=json.loads(ts.read_text())[:4] if ts.exists() else ['[00:29.30]','[00:32.77]','[00:36.18]','[00:39.61]']
raw='[offset:+120]\n'+'\n'.join(t+x for t,x in zip(stamps,['云影从窗边慢慢移开','沿河的风吹亮夜色','星光落进蓝色的海','天边还有一盏灯']))
# Simulated recording excerpt starts 28.5s into the accompaniment.
rows=[x for x in lines(raw,1500,30000,70) if 0<=x[0]<10000]
assert rows[0][0]==750
lrc=d/'mapped.lrc'
lrc.write_text('\n'.join(stamp(t)+s for t,s in rows),encoding='utf8')
assert [round(x['t']*1000) for x in parse_lrc(lrc.read_text(encoding='utf8'))]==[x[0] for x in rows]
print('TIMELINE',rows)
trans=d/'trans.lrc'
trans.write_text('\n'.join(stamp(t)+s for (t,_),s in zip(rows,['Clouds drift past','Night falls','Starlight on the sea'])),encoding='utf8')
job=dict(trans=str(trans),source=str(src),lrc=str(lrc),title='夜航测试',artist='Studio',vocal='SUI',cutStart=1,
    cover_sec=1,duration=10,tail_sec=1,fade_sec=1,res=1,fps=30,bitrate=9000000,nvencPreset='p6')
indices={0,51,53,156,157,243,359}
class Check(LiveRenderer):
    def _emit(self):
        if self.frame_no in indices:
            self.proofs[self.frame_no]=hashlib.sha256(self.fbo.read(components=3)).hexdigest()
        super()._emit()
class Preview(Check):
    def _open_pipes(self):
        self.body_frames=self.expected=300
        self.pad_frames=0
        self._decoded=object()
        if '--gpu' in sys.argv:
            self.dec=sp.Popen(['ffmpeg','-v','error','-ss','1','-t','12','-hwaccel','cuda',
                '-hwaccel_output_format','cuda','-i',self.src,'-vf','scale_cuda=1920:1080,fps=30,hwdownload,format=nv12',
                '-frames:v','300','-pix_fmt','nv12','-f','rawvideo','-'],stdout=sp.PIPE)
            return
        self.dec=sp.Popen(['ffmpeg','-v','error','-ss','1','-t','12','-threads','1','-filter_threads','1','-i',self.src,'-vf','scale=1920:1080,fps=30,format=nv12',
           '-frames:v','300','-pix_fmt','nv12','-f','rawvideo','-'],stdout=sp.PIPE)
    def _exchange(self,q):
        n=1920*1080
        y,c=self.dec.stdout.read(n),self.dec.stdout.read(n//2)
        assert len(y)==n and len(c)==n//2
        return y,c
    def _emit(self):
        rgb=self.fbo.read(components=3)
        if self.frame_no in indices:
            self.proofs[self.frame_no]=hashlib.sha256(rgb).hexdigest()
class Export(Preview):
    def _open_pipes(self):
        super()._open_pipes()
        self.encoder=sp.Popen(['ffmpeg','-y','-v','error','-filter_threads','1','-f','rawvideo','-pix_fmt','rgb24',
            '-s','1920x1080','-r','30','-i','pipe:0','-vf','vflip','-pix_fmt','yuv420p',
            '-c:v','libx264','-threads','2','-preset','ultrafast','-crf','17',str(d/'silent.mp4')],stdin=sp.PIPE)
    def _emit(self):
        rgb=self.fbo.read(components=3)
        if self.frame_no in indices:
            self.proofs[self.frame_no]=hashlib.sha256(rgb).hexdigest()
        self.encoder.stdin.write(rgb)

def render(cls):
    start=time.perf_counter()
    p=cls(job,'')
    p.proofs={}
    p.prepare()
    try:
        for i in range(360): p.render_frame(i)
        assert p.dec.wait(timeout=5)==0
        if hasattr(p,'encoder'):
            p.encoder.stdin.close()
            assert p.encoder.wait(timeout=20)==0
    finally:
        for worker in (p.dec,getattr(p,'encoder',None)):
            if not worker: continue
            if worker.poll() is None: worker.kill()
            worker.wait()
        p.dec.stdout.close()
    print(cls.__name__,360/(time.perf_counter()-start),flush=True)
    return p.proofs

if '--preview' in sys.argv:
    (d/'proofs.json').write_text(json.dumps(render(Preview)))
    sys.exit(0)
proofs=json.loads((d/'proofs.json').read_text())
if '--gpu' in sys.argv:
    r=Check(job,str(d/'silent.mp4'))
    r.proofs={}
    print('NVENC',360/r.run())
    export=r.proofs
else:
    export=render(Export)
assert all(export[i]==proofs[str(i)] for i in indices) and len(set(export.values()))>4
print('EQUAL',sorted(indices))
run('-i',d/'silent.mp4','-i',src,'-map','0:v','-map','1:a','-c:v','copy',
    '-af','atrim=start=1:end=11,asetpts=PTS-STARTPTS,adelay=1000:all=1,apad,asetpts=N/SR/TB','-c:a','aac','-t','12',d/'check.mp4')
streams=info(d/'check.mp4')
print('OUTPUT',streams)
assert int(streams[0]['nb_frames'])==360 and abs(float(streams[0]['duration'])-float(streams[1]['duration']))<.034
import numpy as np
audio=np.frombuffer(sp.check_output(['ffmpeg','-v','error','-i',d/'check.mp4','-vn','-ac','1','-ar','48000','-f','f32le','-']),dtype='<f4')
hits=np.flatnonzero(abs(audio)>.01)/48000
print('AUDIO',hits[0],hits[-1])
assert abs(hits[0]-1)<.01 and abs(hits[-1]-11)<.01
assert not {'torch','funasr','whisperx'} & set(sys.modules)
