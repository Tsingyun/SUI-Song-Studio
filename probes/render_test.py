import sys
from pathlib import Path
import tempfile,subprocess
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from studio.export import export
from studio.domain import Song
s=Song(1000,4000,title='测试',cover=500,tail=500)
s.load('[00:00.2]看星光落满云海|Lights\n[00:01.3]沿河的风','test')
with tempfile.TemporaryDirectory() as folder:
    for h in (1080,1440,2160):
        for fps in (30,60):
            for mode in ('cpu','nvenc'):
                if len(sys.argv)>1 and sys.argv[1:]!=[str(h),str(fps),mode]:
                    continue
                print(h,fps,mode,flush=True)
                spec=dict(song=s.data(),src=str(root/'scratch/gpu/input.mp4'),track=0,height=h,fps=fps,
                          bitrate=16000000,folder=folder,encoder=mode)
                dest=export(spec,lambda *x:None,lambda:None)
                print(Path(dest).stat().st_size,flush=True)

