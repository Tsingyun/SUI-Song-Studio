import os,threading
import numpy as np
import pytest
from studio import resources,alignment
from studio.detection import refine
from studio.export import compare_audio
from studio import export


def test_admission(monkeypatch):
    states=iter([100,1500,3800,4000])
    monkeypatch.setattr(resources,'commit_mib',lambda:next(states))
    monkeypatch.setattr(resources.time,'sleep',lambda _:None)
    messages=[]
    assert resources.wait_memory(2160,lambda n,m:messages.append(m),lambda:None)==4000
    assert len(messages)==3
    monkeypatch.setattr(resources,'commit_mib',lambda:0)
    with pytest.raises(MemoryError):
        resources.wait_memory(1080,lambda *a:None,lambda:None,timeout=0)
    def stop():raise InterruptedError
    with pytest.raises(InterruptedError):
        resources.wait_memory(1080,lambda *a:None,stop)


@pytest.mark.skipif(os.name!='nt',reason='Win32 mutex')
def test_render_mutex_and_cancel():
    waiting=threading.Event()
    cancelled=threading.Event()
    def check():
        if waiting.is_set():raise InterruptedError
    def compete():
        try:
            with resources.render_slot(lambda *a:waiting.set(),check):
                raise AssertionError('overlap')
        except InterruptedError:
            cancelled.set()
    with resources.render_slot(lambda *a:None,lambda:None):
        thread=threading.Thread(target=compete)
        thread.start()
        thread.join(3)
        assert cancelled.is_set()
    with resources.render_slot(lambda *a:None,lambda:None):pass


def test_drift_across_song(monkeypatch):
    lags=iter([-190,-100,0,90,190])
    monkeypatch.setattr(export,'event_lag',lambda *a:next(lags))
    monkeypatch.setattr(export.subprocess,'check_output',lambda *a,**k:b'')
    with pytest.raises(ValueError,match='漂移'):
        compare_audio(np.zeros(1),dict(duration=120,cover_sec=3,cutStart=5,source='local'),0,lambda:None)


def test_refine_no_cut_inside_quiet_verse():
    f=np.tile([-19.,.16,.99],(1000,1))
    f[160:197]=[-55,.03,.22]
    f[400:430]=[-55,.03,.22]
    a,b=refine(f,100,900,35)
    assert a<160*250 and b>880*250
    f[:120]=[-70,.01,0]
    a,b=refine(f,100,900,35)
    assert 27000<a<30000


def test_isolated_asr_timestamp(monkeypatch):
    lines=list('abcdefg')
    expected=list(range(0,35000,5000))
    def suggest(text,tokens):
        if len(text)>1:return [(i,t+100,1.) for i,t in enumerate(expected)]
        i=lines.index(text[0])
        return [(0,expected[i]+(1150 if i==3 else 100),1.)]
    monkeypatch.setattr(alignment,'suggest',suggest)
    result=alignment.align_timed(lines,[],expected)
    assert result[3]==(3,15100,0)
    assert all(a[1]<b[1] for a,b in zip(result,result[1:]))
