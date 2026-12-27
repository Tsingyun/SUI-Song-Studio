from studio.export import publish
from studio.domain import Song
import pytest


def test_publish(tmp_path):
    old=tmp_path/'A.mp4'
    old.write_bytes(b'old')
    clip=tmp_path/'new'
    clip.write_bytes(b'new')
    assert publish(clip,tmp_path,'A').name=='A (2).mp4'
    assert old.read_bytes()==b'old'


def test_reversed():
    s=Song(0,4000)
    s.load("[00:02]late\n[00:01]early",'local')
    with pytest.raises(ValueError,match='逆序'):
        s.validate(4000)


def test_sync_signal():
    import numpy as np
    from studio.export import event_lag
    ref=np.random.default_rng(42).normal(0,500,8000)
    assert event_lag(ref,np.pad(ref,(2000,2000)))==0
    assert event_lag(ref,np.pad(ref,(2640,1360)))==640
    assert event_lag(ref,np.pad(ref,(1360,2640)))==-640
    assert event_lag(ref*0,np.zeros(12000)) is None
