"""Offline comparison. Pass file stems, each with .npy (N x 3) and .json
containing ref: [[start_seconds, end_seconds, ...], ...]. Do not commit data.
"""
import sys,json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio.media import candidates
from studio.detection import ranked

def pair(ref,spans):
    matches=[]
    for i,(a,b,*_) in enumerate(ref):
        for j,(x,y,_) in enumerate(spans):
            x,y=x/1000,y/1000
            score=max(0,min(b,y)-max(a,x))/(max(b,y)-min(a,x))
            if score>=.5:matches.append((score,i,j,abs(a-x),abs(b-y)))
    used=set()
    out={}
    for score,i,j,start,end in sorted(matches,reverse=True):
        if i not in out and j not in used:
            out[i]=(score,start,end)
            used.add(j)
    return out

if __name__=='__main__':
    for detector in (candidates,ranked):
        total,count,hours=0,0,0
        matched=[]
        for name in sys.argv[1:]:
            ref=json.loads(Path(name+'.json').read_text(encoding='utf8'))['ref']
            features=np.load(name+'.npy',allow_pickle=False)
            spans=detector(features)
            pairs=pair(ref,spans)
            print(detector.__name__,len(spans),'missed',sorted(set(range(len(ref)))-pairs.keys()))
            if not ref:continue
            hours+=len(features)/14400
            total+=len(ref)
            count+=len(spans)
            matched.extend(pairs.values())
        if matched:
            print('coverage',len(matched),total,'candidates',count,'unmatched/h',round((count-len(matched))/hours,2),
                  'median IoU / start / end',np.median(matched,axis=0))

