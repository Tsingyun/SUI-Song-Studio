"""Optional, local, absolute-time SRT anchors. No transcription or inference."""
import re
from statistics import median
from difflib import SequenceMatcher
from .domain import ms_of,Song
from .chinese import convert


def clean(text):
    return ''.join(c for c in convert(text).casefold() if c.isalnum())


def anchors(song,raw):
    cues=[]
    for block in re.split(r'\n\s*\n',raw.replace('\r','')):
        m=re.search(r'(?m)^(\d+:\d\d:\d\d[,.]\d+)\s*-->[^\n]*\n(.+)',block,re.S)
        if not m:continue
        t=ms_of(m[1])-song.start
        if 0<=t<song.end-song.start:
            cues.append((t,clean(re.sub(r'<[^>]+>','',m[2]))))
    matched={}
    for i,row in enumerate(song.rows):
        line=clean(row.text)
        base=song.at(i)
        if base is None or len(line)<4:continue
        for j,(t,body) in enumerate(cues):
            if len(body)<3 or abs(t-base)>15000:continue
            part=(body+''.join(s for u,s in cues[j+1:j+4] if u-t<6500))[:len(line)]
            if line[:2]!=part[:2]:continue
            score=SequenceMatcher(None,line,part).ratio()
            if score>=.78 and (i not in matched or (score,-abs(t-base))>matched[i][:2]):
                matched[i]=(score,-abs(t-base),t-base)
    return [(i,d,score) for i,(score,_,d) in matched.items()]


def suggestions(song,raw):
    obs=anchors(song,raw)
    if len(obs)<3:return []
    delta=median([d for _,d,_ in obs])
    good=[(i,d,c) for i,d,c in obs if abs(d-delta)<=900]
    if len(good)<max(3,len(obs)*.65) or song.at(good[-1][0])-song.at(good[0][0])<20000:return []
    # Subtitle cues have rounding and segmentation noise. Fit robust local
    # medians, not every individual cue. Preserve the original word intervals.
    import numpy as np
    times=[song.at(i) for i,_,_ in good]
    shifts=[median([d for _,d,_ in good[max(0,k-2):k+3]]) for k in range(len(good))]
    # Use one lag unless several independent groups corroborate drift.
    # This avoids speeding up a verse because of one early subtitle cue.
    groups=np.array_split([d for _,d,_ in good],3)
    first,mid,last=[float(np.median(g)) for g in groups]
    if (len(good)<9 or abs(last-first)<500 or not min(first,last)<=mid<=max(first,last)):
        shifts=[median(d for _,d,_ in good)]*len(good)
    evidence={i:c for i,_,c in good}
    out=[]
    for i,row in enumerate(song.rows):
        t=song.at(i)
        if t is None:continue
        target=t+round(float(np.interp(t,times,shifts)))
        if 0<=target<song.end-song.start:out.append((i,target,evidence.get(i,0)))
    return out


def review(w,path):
    from .alignment import review_changes
    from .lyrics import read_file
    s=w.song
    if not s or not s.rows:return w.message('请先载入带时间轴的歌词')
    def compute(task):
        if path.stat().st_size>16*1024*1024:raise ValueError('字幕过大，请选同一场的 SRT 字幕')
        return suggestions(Song(**snap),read_file(path))
    snap=s.data()
    def done(changes):
        if s is not w.song or snap!=s.data():return
        if not changes:return w.message('同场字幕的歌词锚点不足或分歧较大，保留原轴')
        picked=review_changes(w,s,changes)
        if not picked or s is not w.song or snap!=s.data():return
        trial=Song(**snap)
        for i,t,_ in picked:trial.move(i,t)
        try:trial.validate(w.meta['length'])
        except ValueError as e:return w.message(str(e))
        s.rows=trial.rows
        w.save()
    w.background(compute,done)
