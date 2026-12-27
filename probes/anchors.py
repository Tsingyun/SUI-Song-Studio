"""Synthetic character timestamps stand in for an optional local worker. No actual model."""
from pathlib import Path
import sys, subprocess
repo=Path(__file__).resolve().parents[1]/'research/cutter'
assert subprocess.check_output(['git','-C',repo,'rev-parse','HEAD']).decode().strip()=='af1050f5e5c3948913b8f50a11fe01c2325c1ecd'
assert not subprocess.check_output(['git','-C',repo,'diff','HEAD','--','songcut'])
sys.path.insert(0,str(repo))
from songcut.char_align import align_lrc_chars
words=['云影从窗边慢慢移开','沿河的风吹亮夜色','星光落进蓝色的海','天边还有一盏灯','树叶轻轻拂过衣襟','门前放着昨天的信']
raw='\n'.join('[00:%02d.00]'%(i*5+1)+w for i,w in enumerate(words))
aligned,info=align_lrc_chars(raw,[(i*5+1.6+j*.3,c) for i,w in enumerate(words) for j,c in enumerate(w)],0,32)
assert aligned==raw.replace('.00]','.60]') and info['anchors']==6
assert align_lrc_chars(raw,[],0,32)[0] is None
assert not {'torch','funasr','whisperx'} & set(sys.modules)
print(info)
