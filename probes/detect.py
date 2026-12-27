"""Run the reviewed RC4 pure functions only. No launcher or web server."""
import ast, hashlib, io, math, subprocess, time
from array import array
from pathlib import Path
from tempfile import TemporaryDirectory
import sys, numpy as np, psutil

root=Path(__file__).resolve().parents[1]
rc=root/'research/rc4'
assert subprocess.check_output(['git','-C',rc,'rev-parse','HEAD']).decode().strip()=='efad0589056bf78240af52da91f4db39cbf0ec97'
SAMPLE_RATE,FINE,COARSE=6000,60,3600
for file,names in [('clip_tools.py',{'suggest','candidates'}),('clip_waveform.py',{'build_peak_index','indexed_window'})]:
    source=(rc/file).read_bytes().replace(b'\r\n',b'\n')
    assert source==subprocess.check_output(['git','-C',rc,'show','HEAD:'+file]).replace(b'\r\n',b'\n')
    nodes=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),file,'exec'))

with TemporaryDirectory() as temp:
    path=Path(temp)
    # [0,60) sparse bursts, [60,120) soft bed, [120,135) audition,
    # [150,215) long signal with 2s gap, [230,350) continuous pair.
    t=np.arange(360*6000)/6000
    amp=np.select([t<60,t<120,t<135,t<150,t<215,t<230,t<350],
        [5000*(t%1<.22),350,5000,0,6000*((t<180)|(t>=182)),0,5000],0)
    stream=io.BytesIO((amp*np.sin(t*np.where(t<290,330,440)*2*np.pi)).astype('<i2').tobytes())
    job=dict(kind='source',path=path,state='done',duration=360)
    start=time.perf_counter()
    build_peak_index(job,stream)
    job['waveform']=indexed_window(job,0,360,1200)
    print("360s",candidates(job,{}),round(time.perf_counter()-start,4))
    for label,values in [('steady BGM',[500]*9000),('gapped voice',([5000]*35+[0]*15)*180),('silent',[0]*9000)]:
        print(label,suggest(values,90,45,5))
    del t,amp,stream
    peaks=array('H')
    peaks.frombytes((path/'fine.peaks').read_bytes())
    before=psutil.Process().memory_info().rss
    start=time.perf_counter()
    peaks=peaks*30
    rows=suggest(peaks,10800,45,5)
    print("3h peak-only",len(rows),"seconds",round(time.perf_counter()-start,4),"index",len(peaks)*2,
          "RSS delta",psutil.Process().memory_info().rss-before)

    if "--long" in sys.argv:
        job.update(duration=10800,progress=0)
        start=time.perf_counter()
        ram=psutil.Process()
        with subprocess.Popen(["ffmpeg","-v","error","-f","lavfi","-i",
               "sine=frequency=330:sample_rate=6000:duration=10800","-f","s16le","pipe:1"],
               stdout=subprocess.PIPE) as proc:
            n=build_peak_index(job,proc.stdout)
            assert proc.wait(timeout=5)==0 and n==10800*6000
        job["waveform"]=indexed_window(job,0,10800,1200)
        print("3h stream",n,time.perf_counter()-start,candidates(job,{}),
              sum(x.stat().st_size for x in path.glob("*.peaks")),ram.memory_info().peak_wset)
