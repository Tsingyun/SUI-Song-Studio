from pathlib import Path
import sys
import pytest
from studio import lyrics,media
from studio.domain import Song
from studio.alignment import suggest
from studio.export import worker
from studio.store import Project
import json


def test_anchor_coverage():
    assert suggest(['风中有雨','今晚','未匹配'],list(zip('风中有雨今晚',range(50,650,100))))==[(0,50,1.),(1,450,1.)]
    assert suggest(['沿着星光'],[('星',400)])==[]
    assert 'funasr' not in sys.modules


def test_queue_immutable(tmp_path):
    a=Song(0,5000)
    a.load('[00:00.250]<00:00.250>星<00:00.500>光|Light','local')
    db=Project(tmp_path)
    key=db.enqueue(dict(song=a.data()))
    a.move(0,730)
    assert a.lrc()=='[00:00.730]<00:00.730>星<00:00.980>光'
    assert a.lrc(True)=='[00:00.730]Light'
    assert Song(**db.history()[0][1]['song']).at(0)==250
    db.mark(key,'cancelled')
    db.close()


def test_search_offline(tmp_path,monkeypatch):
    library=tmp_path/'assets.sqlite'
    args=('星光','小明','',180,False,library)
    monkeypatch.setattr(lyrics.requests,'get',lambda *a,**k:pytest.fail('network'))
    assert lyrics.search(*args)==([], '')
    item=dict(title='星光',artist='小明',album='',timed=True,raw='[00:02]雨',duration=190,origin='local')
    lyrics.remember(library,item)
    assert lyrics.search(*args)[0][0]['raw']==item['raw']


def test_cancel_worker(tmp_path):
    (tmp_path/'job').write_text('{"parent": 1}')
    (tmp_path/'stop').touch()
    worker(tmp_path)
    assert json.loads((tmp_path/'status').read_text(encoding='utf8'))[0]==-2


def test_cache_reuse_and_change(tmp_path,monkeypatch):
    import numpy as np
    path=tmp_path/'track'
    path.write_bytes(b'aaa')
    key=media.digest(path)
    np.savez(tmp_path/f'{key}-0-v1.npz',fine=[1],features=[2])
    def fail(*a,**k):raise RuntimeError('miss')
    monkeypatch.setattr(media.subprocess,'Popen',fail)
    def call():return media.analyse(path,0,5000,tmp_path,lambda:False,lambda *a:None)
    assert call()[2]==key
    path.write_bytes(b'aba')
    with pytest.raises(RuntimeError,match='miss'):call()


def test_catalog_conflicts(tmp_path):
    f=tmp_path/'songs.json'
    f.write_text(json.dumps([dict(song_name='夜',artist='甲',date_list='2020'),dict(song_name='夜',artist='乙')]))
    original=f.read_bytes()
    data=lyrics.read_catalog(f)
    assert len(data)==2 and data[0][2]=='2020' and data[1][1]=='乙'
    assert f.read_bytes()==original
