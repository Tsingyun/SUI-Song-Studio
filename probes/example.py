"""Offline synthetic calibration scene. Does not access recordings."""
from pathlib import Path
import subprocess,sys
root=Path(__file__).resolve().parents[1]
folder=Path(sys.argv[1]) if len(sys.argv)>1 else root/'scratch'/'example'
folder.mkdir(exist_ok=False,parents=True)
subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','testsrc2=s=1280x720:r=30:d=12',
    '-f','lavfi','-i','aevalsrc=0.06*sin(2*PI*(330+55*floor(t/2))*t)*exp(-2*mod(t\\,2)):s=48000:d=12',
    '-map','0:v','-map','1:a','-c:v','libx264','-threads','3','-preset','veryfast','-crf','21',
    '-c:a','aac',str(folder/'时间校准.mp4')],check=True)
(folder/'时间校准.lrc').write_text("""[00:00.000]零秒 · 开始 | Start
[00:02.000]两秒 · 第一次换音 | Two
[00:04.000]四秒 · 再次换音 | Four
[00:06.000]六秒 · 進む | Six
[00:08.000]八秒 · 继续 | Eight
[00:10.000]十秒 · 尾声 | Ten
""",encoding='utf-8-sig')
(folder/'先读我.txt').write_text('把 MP4 拖入应用，再拖入同名 LRC。每两秒一次合成提示音，用来核对高亮。保留全段，默认片头三秒，所以成片第 5 秒对应第二行。示例仅用于时序检查。',encoding='utf-8-sig')

