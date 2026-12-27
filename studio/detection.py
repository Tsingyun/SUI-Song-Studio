"""Rank sustained, dense music above conversational and background beds."""
import numpy as np


def coarse(features,minimum=35,gap=6):
    if len(features)<20:return []
    rows=features[:len(features)//20*20].reshape(-1,20,3)
    levels=rows[:,:,0]
    low,mid,high=np.percentile(levels,[15,50,90],axis=1)
    duty=rows[:,:,2].mean(axis=1)
    base=np.percentile(mid,30)
    # Relative to the stream's normal talking level, with a bounded noise floor.
    strong=(mid>max(-39,base+7))&(duty>.93)&(low>base-3)
    bed=(mid>max(-44,base+2))&(duty>.91)&(high-low<20)
    active=strong|bed
    spans=[]
    for i in np.flatnonzero(active).tolist():
        if not spans or i-spans[-1][1]>max(4,gap//5):spans.append([i,i+1])
        else:spans[-1][1]=i+1
    # Split only long merged beds on a sustained dip. Preserve short interludes.
    refined=[]
    for i,j in spans:
        if j-i>90:
            ix=np.flatnonzero(active[i:j])+i
            gaps=np.flatnonzero(np.diff(ix)>3)
            for gap_index in gaps:
                refined.append((i,int(ix[gap_index])+1))
                i=int(ix[gap_index+1])
        refined.append((i,j))
    spans=refined
    result=[]
    for i,j in spans:
        if (j-i)*5<minimum or strong[i:j].sum()<max(5,(j-i)*.45):continue
        # Avoid attaching an extended conversational tail to a strong chorus.
        anchors=np.flatnonzero(strong[i:j])+i
        if anchors.size:
            i=max(i,int(anchors[0])-4)
            j=min(j,int(anchors[-1])+5)
        note='持续伴奏 · 需试听' if j-i<100 else '持续声床 · 核对 BGM 或连唱'
        a,b=refine(features,i*20,j*20,minimum)
        result.append([a,b,note])
    return result


def refine(features,start,end,minimum):
    """Find the quiet edge around a stable musical core. Indices use 250 ms."""
    left=max(0,start-16)
    right=min(len(features),end+16)
    region=features[left:right]
    level,_,duty=region.T
    loud=np.percentile(level,80)
    core=(level>=loud-8)&(duty>.9)
    votes=np.convolve(core.astype(float),np.ones(32),'same')
    active=np.flatnonzero(votes>=20)
    if len(active)>1 and active[-1]-active[0]>=max(minimum*4,len(region)*.55):
        # Do not weld sustained talking or a quieter bed onto a clear stop.
        # Require dense accompaniment before the break and a level change after it.
        for k in range(max(minimum*4,len(level)//2),len(level)-48,4):
            if (duty[k-48:k].mean()>.965 and duty[k:k+20].mean()<.92
                    and np.median(level[k-48:k])>np.median(level[k:k+100])+5
                    and np.median(level[k:])<loud-6):
                right=min(right,left+k+16)
                break
        quiet=(level<min(-39,loud-18))|(duty<.60)
        gaps=np.convolve(quiet.astype(float),np.ones(6),'same')>=5
        before=np.flatnonzero(gaps[:active[0]])
        after=np.flatnonzero(gaps[active[-1]:])+active[-1]
        if len(after):
            edge=left+int(after[0])+5
            if right-40<=edge<right:right=edge
        if len(before):
            edge=int(before[-1])-5
            if 0<edge<=120:left+=edge
    return left*250,right*250

def music_edges(features,a,b):
    """Recover soft introductions and fades using 250 ms blocks around a dense core."""
    level,_,duty=features.T
    left,right=a//250,b//250
    floor=np.percentile(level[left:right],80)
    # A low-duty lead-in ending with a stop followed by a sustained bed often
    # contains a sound check. Never trim across an already established chorus.
    start=left
    best=0
    for k in range(max(4,left-180),min(left+260,right-140)):
        if level[k]<-54 or level[k-1]>-58:continue
        if np.median(level[k:k+12])<-48 or duty[k:k+16].mean()<.91:continue
        if np.mean(level[k:max(k+20,left)]<-56)>.14:continue
        if k>left+28:
            pre=level[left:k]
            if (np.median(pre)>floor-8 or (duty[left:k]>.96).mean()>.82
                    or (duty[k:k+160]>.96).mean()<(duty[left:k]>.96).mean()+.1):continue
        strength=min(50,level[k]-level[k-1])+.12*abs(level[k-1])-.02*abs(k-left)
        if strength>best:
            best=strength
            start=k
    # Keep the decay including quiet music, but not a new conversation.
    stop=right
    for k in range(max(start+140,right-15),min(len(level)-4,right+64)):
        if level[k]<-60 and np.median(level[k:k+4])<-58:
            stop=k+2
            break
    return start*250,stop*250


def split_restart(features,start,end):
    """Recover a second sustained take after a long, deep stop inside a merged bed."""
    level,_,duty=features.T
    left,right=start//250,end//250
    if right-left<288:return None
    low=np.flatnonzero(level[left+140:right-140]<-65)+left+140
    if len(low)<8:return None
    for part in reversed(np.split(low,np.flatnonzero(np.diff(low)>5)+1)):
        if len(part)<8:continue
        a=int(part[-1])+1
        # Only split when both sides contain independent dense music. Keep
        # the continuation through soft verses up to a sustained fade.
        if (duty[a:a+200]>.96).mean()<.7 or (duty[max(left,a-160):a]>.96).mean()<.60:continue
        for k in range(right,min(len(level)-8,right+480)):
            if np.max(level[k:k+8])<-65:
                if k>right and (duty[right:k]>.96).mean()<.65:break
                return int(part[0]+1)*250,a*250,(k+3)*250
    return None


def ranked(features,minimum=35,gap=6,review=None,peaks=None):
    spans=coarse(features,minimum,gap)
    if not spans:return []
    reference=np.percentile(features[:,0],90)
    out=[]
    for idx,(a,b,note) in enumerate(spans):
        x=features[a//250:b//250]
        density=np.convolve((x[:,2]>.96).astype(float),np.ones(40)/40,'valid')
        # Quiet background with intermittent speech stays in the review list.
        if np.median(x[:,0])<reference-7 and np.mean(density>.90)<.55:
            if review is not None:review.append([a,b,'弱伴奏或谈话 · 需试听'])
            continue
        start,end=music_edges(features,a,b)
        restart=split_restart(features,start,end)
        if restart and (idx+1==len(spans) or restart[2]<=spans[idx+1][0]):
            before,after,tail=restart
            if review is not None:review.append([start,end,'原始合并区间 · 核对连唱'])
            out.append([start,before,'停顿前片段 · 请核对是否试唱'])
            start,end=after,tail
            note='停顿后重新起唱 · 请核对'
        if peaks is not None:start,end=fine_edges(peaks,start,end)
        if out and start<out[-1][1]:
            # Avoid merging two performances while expanding soft edges.
            boundary=max(out[-1][0]+minimum*1000,min(a,out[-1][1]))
            start=out[-1][1]=boundary
        if end-start<minimum*1000:
            if review is not None:review.append([a,b,note])
            continue
        out.append([start,end,note])
    return out


def fine_edges(peaks,start,end):
    """Locate a fade-in valley and stop in the 10 ms peak envelope."""
    p=start//10
    left=max(0,p-450)
    head=peaks[left:p+50]
    if len(head)>=60:
        energy=np.convolve(head.astype(float)**2,np.ones(15)/15,'valid')
        low=np.flatnonzero(energy<10**(-6.9))
        if len(low):
            # End of conversation before a quiet build-up, never cross a loud phrase.
            first=next((i for i in low if np.max(head[i:p-left+1],initial=0)<.04),None)
            if first is not None:start=(left+int(first))*10
        elif p-left>=15:
            # Hard onset after a soft break, keep two frames of lead-in.
            jumps=np.flatnonzero((head[1:]>.01)&(head[:-1]<.002))
            close=[int(i) for i in jumps if abs(i-(p-left))<25]
            if close:start=(left+min(close,key=lambda i:abs(i-p+left))-2)*10
    q=end//10
    lo=max(0,q-80)
    tail=peaks[lo:q+320]
    if len(tail)>=30:
        silent=np.flatnonzero(np.convolve((tail<.0002).astype(int),np.ones(30),'valid')==30)
        if len(silent) and np.max(tail[:silent[0]],initial=0)<.03:
            end=(lo+int(silent[0])+30)*10
    return max(0,start),min(len(peaks)*10,end)
