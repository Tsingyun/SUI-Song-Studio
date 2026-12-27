"""Delayed video track and simultaneous flash/click regression, no external input."""
import tempfile,sys,subprocess
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio.domain import Song
from studio.export import export

def ff(*args):
    return subprocess.check_output(['ffmpeg','-v','error','-nostdin',*map(str,args)],timeout=60)

with tempfile.TemporaryDirectory() as tmp:
    source=Path(tmp)/'events.mkv'
    ff('-itsoffset','0.200','-f','lavfi','-i',
       "color=c=0x262626:s=1280x720:r=60:d=11.8,drawbox=c=white:t=fill:enable='lt(mod(t+0.2,2),0.15)'",
       '-f','lavfi','-i',r'aevalsrc=0.3*sin(2*PI*660*t)*lt(mod(t\,2)\,0.15):s=48000:d=12',
       '-c:v','libx264','-preset','ultrafast','-c:a','pcm_s16le',source)
    s=Song(0,12000,cover=1000)
    s.load('[00:00]测试\n[00:06]音画同步','local')
    out=export(dict(src=str(source),song=s.data(),height=1080,fps=30,track=0,folder=tmp,
                    bitrate=12000000,encoder='cpu'),lambda *a:None,lambda:None)
    frames=np.frombuffer(ff('-i',out,'-vf','crop=240:240:300:250,scale=1:1,format=gray','-f','rawvideo','-'),'u1')
    pcm=np.frombuffer(ff('-i',out,'-ac','1','-ar','8000','-f','s16le','-'),'<i2')
    for t in (3,5,7,9,11):
        frame=np.flatnonzero(frames[t*30-9:t*30+10]>150)[0]-9
        sample=np.flatnonzero(abs(pcm[t*8000-2400:t*8000+2400])>1000)[0]-2400
        print(t,frame,sample)
        assert abs(frame/30-sample/8000)<.034

