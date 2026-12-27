"""Clip-local music analysis, shared by the preview thread and export worker."""
from dataclasses import dataclass
from pathlib import Path
import subprocess
import threading
import time

import numpy as np

from .media import binary, FLAGS

RATE = 16000
HOP = 160
WINDOW = 512
HZ = RATE // HOP


def average(x, n):
    total = np.cumsum(np.pad(x, (n,n), mode='edge'), dtype=float)
    return (total[2*n:] - np.r_[0.,total[:len(x)-1]])/(2*n+1)


@dataclass(frozen=True)
class Rhythm:
    levels: np.ndarray
    beats: np.ndarray
    strengths: np.ndarray

    def energy(self, t):
        x = max(0.,t*HZ)
        i = int(x)
        if i >= len(self.levels)-1:
            return float(self.levels[-1])
        return float(self.levels[i]*(i+1-x) + self.levels[i+1]*(x-i))

    def pulse(self, t):
        # Short anticipation and longer decay, with maximum exactly on the attack.
        k = self.beats.searchsorted(t)
        value = 0.
        for j in (k-1,k):
            if 0 <= j < len(self.beats):
                dt = t-self.beats[j]
                phase = min(1.,abs(dt)/(.055 if dt<0 else .26))
                value = max(value,self.strengths[j]*(1-phase)**2*(1+2*phase))
        return float(value)

    def nearest(self, t, radius=.21):
        k = self.beats.searchsorted(t-radius)
        best = None
        while k<len(self.beats) and self.beats[k]<=t+radius:
            candidate = float(self.beats[k])
            if best is None or abs(candidate-t)<abs(best-t):
                best = candidate
            k+=1
        return best

    def section(self, start, end):
        a,b = int(max(0,start)*HZ),int(end*HZ)
        return float(self.levels[a:b].mean()) if b>a and a<len(self.levels) else self.energy(start)


def features(block):
    # Every chunk includes a half-window on either side. No false attacks at joins.
    frames=np.lib.stride_tricks.sliding_window_view(block,WINDOW)[::HOP]
    db=10*np.log10(np.mean(frames*frames,axis=1)+1e-10)
    spec=np.abs(np.fft.rfft(frames*np.hanning(WINDOW),axis=1))[:,1:193]
    bands=np.log1p(spec.reshape(len(frames),48,4).sum(axis=2)*2)
    return db,bands.astype('f4')


def analyse(parts, cancel=lambda:None):
    """Consume mono signed 16-bit PCM; retain only short-time features."""
    pending=bytes(WINDOW)
    last=None
    levels=[]
    attacks=[]
    for part in parts:
        cancel()
        pending+=part
        count=(len(pending)//2-WINDOW)//HOP
        if count<=0:continue
        data=np.frombuffer(pending,dtype='<i2').astype('f4')/32768
        db,bands=features(data)
        bands=bands[:count]
        delta=np.maximum(0,np.diff(bands,axis=0,prepend=bands[:1] if last is None else last))
        attacks.append(delta.mean(axis=1)+.48*delta[:,:3].mean(axis=1))
        levels.append(db[:count])
        last=bands[-1:].copy()
        pending=pending[count*HOP*2:]
    if not levels:
        raise ValueError('所选音轨没有可分析的声音数据')
    db=np.concatenate(levels)
    # Average linear power before converting to dB so rests cannot erase short kicks.
    loud=10*np.log10(np.maximum(1e-10,average(10**(db/10),12)))
    floor,peak=np.percentile(loud,[10,95])
    floor=max(-65,peak-23,min(floor,peak-10))
    level=np.clip((loud-floor)/max(10,peak-floor),0,1)
    flux=np.concatenate(attacks)
    flux[db < max(-62,peak-36)]=0
    novelty=np.maximum(0,flux-1.25*average(flux,14))
    # Re-estimate tempo and phase in overlapping 12-second windows. Only accept
    # observed peaks close to the local grid; never free-run across silence.
    hits={}
    for center in range(0,len(db)+200,400):
        cancel()
        left=max(0,center-600)
        x=novelty[left:center+600]
        if len(x)<150 or x.max()<.008:continue
        x=np.minimum(x,np.percentile(x[x>0],90)*2)
        env=average(x,2)
        env=env-env.mean()
        ac=np.correlate(env,env,'full')[len(x)-1:]
        lags=np.arange(32,101)
        weight=np.exp(-.5*(np.log(lags/52)/.6)**2)
        lag=lags[np.argmax(ac[lags]*weight)]
        if ac[0]<=1e-12 or ac[lag] < .14*ac[0]:continue
        phase=np.bincount(np.arange(len(x))%lag,weights=env).argmax()
        for j in range(phase,len(x),lag):
            lo=max(0,j-8)
            ix=lo+x[lo:j+9].argmax()
            if x[ix]<.09*x.max():continue
            n=left+ix
            if center-200 <= n < center+200:
                hits[n]=min(1.,.25+.75*x[ix]/x.max())
    kept=[]
    for n in sorted(hits):
        if kept and n-kept[-1]<24:
            if hits[kept[-1]]>=hits[n]:continue
            kept.pop()
        kept.append(n)
    return Rhythm(level.astype('f4'),np.asarray(kept,dtype=float)/HZ,
                  np.array([hits[n] for n in kept]))


def extract(path, track, start_ms, end_ms, cancel=lambda:None):
    duration=(end_ms-start_ms)/1000
    args=[binary('ffmpeg'),'-nostdin','-v','error','-ss',str(start_ms/1000),
          '-t',str(duration),'-i',str(path),'-map',f'0:a:{track}',
          '-af','aresample=16000:async=1:first_pts=0','-ac','1','-f','s16le','-']
    cancel()
    proc=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAGS)
    done=threading.Event()
    deadline=time.monotonic()+max(40,duration*.5)
    failures=[]
    def watch():
        while not done.wait(.15):
            try:
                cancel()
                if time.monotonic()>deadline:raise TimeoutError('节拍分析超时')
            except Exception as exc:
                failures.append(exc)
                proc.kill()
                return
    thread=threading.Thread(target=watch,daemon=True)
    thread.start()
    try:
        def parts():
            while chunk:=proc.stdout.read(RATE*2*6):
                yield chunk
            if proc.wait(timeout=5):
                if failures:raise failures[0]
                raise ValueError('节拍分析无法解码所选音轨')
        result=analyse(parts(),cancel)
        if failures:raise failures[0]
        return result
    finally:
        done.set()
        if proc.poll() is None:proc.kill()
        proc.wait(timeout=5)
        proc.stdout.close()
        thread.join(1)


class PreviewAudio:
    """One in-memory clip, independent of lyric, artwork and style edits."""
    key=None
    rhythm=None

    def load(self,path,track,song,cancel):
        stat=Path(path).stat()
        key=(str(path),stat.st_size,stat.st_mtime_ns,track,song.start,song.end)
        if key!=self.key:
            rhythm=extract(path,track,song.start,song.end,cancel)
            self.key,self.rhythm=key,rhythm
        return self.rhythm
