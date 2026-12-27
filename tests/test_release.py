import json
import numpy as np
import pytest
from studio.detection import ranked
from studio.tracking import track
from studio import tracking
from studio.offline_asr import tokens_for
from studio.alignment import align_timed
from studio.domain import Song
from studio.export import scene
from renderer.live_render import LiveRenderer


def test_conversation_bed_and_music():
    f=np.tile([-38.,.12,.89],(2000,1))
    assert not ranked(f)
    f[400:1200]=[-18,.1,.98]
    f[600:640]=[-55,.05,.4]
    spans=ranked(f)
    assert len(spans)==1 and spans[0][:2]==[96000,304000]
    assert not ranked(f[:2])


def test_overlap_ownership():
    class Engine:
        def generate(self,input,**kw):
            return [{'text':'甲乙丙','timestamp':[[500],[3500],[24500]]}]
    assert tokens_for(Engine(),np.zeros(32*16000))==[['甲',500],['乙',3500],['乙',24500]]


def test_refrain_rejects_jump(monkeypatch):
    from studio import alignment
    def anchors(lines,tokens):
        if len(lines)>1:return [(0,200,1),(1,2200,1),(2,4200,1),(3,83000,1)]
        return []
    monkeypatch.setattr(alignment,'suggest',anchors)
    result=align_timed(['甲乙']*4,[],[1000,3000,5000,7000])
    assert result[-1]==(3,6200,0)
    assert not align_timed(['甲乙'],[],[100])


def test_face_evidence_and_interpolation(tmp_path,monkeypatch):
    black=np.zeros((720,1280,3),np.uint8)
    monkeypatch.setattr(tracking,'frames',lambda *a:iter([black]*4))
    with pytest.raises(ValueError,match='双眼'):track('',0,1000,0,lambda:False,lambda *x:None)
    s=Song(125,875,tracking=dict(start=0,end=1000,points=[[400,300],[600,300],[700,300],[800,300]]))
    job=scene(s,'',tmp_path,1080,30)
    render=LiveRenderer(job,'')
    render.track=json.loads((tmp_path/'face.json').read_text())
    assert render._track_xy(0)==(750,450)
    s.end=2000
    assert scene(s,'',tmp_path,1080,30)['track'] is None


def test_missing_frame_data_is_not_success(monkeypatch):
    monkeypatch.setattr(tracking,'frames',lambda *a:iter([]))
    with pytest.raises(ValueError,match='帧数'):track('',0,900,0,lambda:False,lambda *x:None)


def test_missing_fingerprint_blocks_inference(tmp_path):
    from studio.alignment import run_task
    src=tmp_path/'audio'
    src.write_bytes(b'changed')
    class Task:
        def isInterruptionRequested(self):return False
    with pytest.raises(ValueError,match='变化'):
        run_task(Task(),None,None,src,0,0,1000,[],[],'wrong')

