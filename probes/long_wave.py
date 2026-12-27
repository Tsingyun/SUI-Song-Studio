"""Long recording stress test, generated on demand. No user files touched."""
import sys,tempfile,time,subprocess
from pathlib import Path
import psutil
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from studio import media

for hours in (1,3,8):
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'long.mkv'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','color=s=64x64:r=1/10',
                        '-f','lavfi','-i','anullsrc=r=8000:cl=mono','-t',str(hours*3600),'-c:a','flac',
                        '-c:v','libx264','-preset','ultrafast',str(path)],check=True)
        t=time.monotonic()
        def scan():
            return media.analyse(path,0,hours*3600000,Path(folder),lambda:False,lambda *args:None,lambda data:None)
        result=scan()
        assert len(result[0])>=hours*360000
        took=time.monotonic()-t
        t=time.monotonic()
        assert scan()[2]==result[2]
        print(hours,'h',round(took,2),'s, reuse',round(time.monotonic()-t,3),
              's, python peak MiB',round(psutil.Process().memory_info().peak_wset/2**20),flush=True)
        del result

