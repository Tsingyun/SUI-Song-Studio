"""Run the frozen binary against the calibration clip, then check audio peaks."""
import sys,tempfile,subprocess,os,json
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from studio.domain import Song
from studio.media import inspect,digest

release=root/'dist/Release-0.10.0/离线示例'
exe=root/'dist/SUI-Studio-0.10.0/SUI-Studio-0.10.0.exe'
src=release/'时间校准.mp4'
s=Song(0,inspect(src)['length'],title='时间校准')
s.load(src.with_suffix('.lrc').read_text(encoding='utf-8-sig'),'example')
with tempfile.TemporaryDirectory() as tmp:
    job=Path(tmp)
    (job/'job').write_text(json.dumps(dict(src=str(src),track=0,song=s.data(),height=1080,fps=30,
        bitrate=12000000,encoder='cpu',hash=digest(src),parent=os.getpid(),folder=tmp)),encoding='utf8')
    with (job/'log').open('wb') as log:
        subprocess.run([str(exe),'--worker',tmp],stderr=log,check=True,timeout=180,creationflags=subprocess.CREATE_NO_WINDOW)
    n,path=json.loads((job/'status').read_text(encoding='utf8'))
    assert n==100,(path,(job/'log').read_text(errors='replace')[:1200])
    pcm=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',path,'-vn','-ac','1','-ar','8000','-f','s16le','-']),dtype='<i2')
    peaks=np.max(abs(pcm[:len(pcm)//80*80].reshape(-1,80)),axis=1)
    edges=np.flatnonzero(np.diff((peaks>900).astype(int))>0)+1
    assert len(edges)==6 and np.max(abs(edges-np.arange(300,1500,200)))<3,edges
    print('audio event ms:',edges*10)

