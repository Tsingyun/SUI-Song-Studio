from types import SimpleNamespace
import pytest
from studio.domain import Song
from studio.store import Project
from studio import lyrics
from studio.workflow import Workflow


def hit(artist='原唱',**kw):
    return dict(dict(title='星夜',artist=artist,album='星夜',duration=200,origin=artist,
        raw='[offset:+120]\n[00:01]月亮\n[00:04]星光\n[00:09]夜空'),**kw)


def choose(items,artist='',version='',duration=200):
    return lyrics.rank(items,'星夜',artist,version,duration)


def test_confidence():
    assert choose([hit()])[1]=='自动'
    assert choose([hit()],duration=300)[1]=='参考'
    assert choose([hit(),hit('同名')])[1]=='请选择版本'
    assert choose([hit(confirmed=True),hit('同名',confirmed=True)])[1]=='请选择版本'
    assert choose([hit(),hit('同名')],'同名')[0][0]['artist']=='同名'
    assert choose([hit()],'别人')[1]=='请选择版本'
    assert choose([hit()],version='Live')[1]=='请选择版本'
    assert choose([hit(raw='[00:02]星\n[00:01]光\n[00:05]雨')])[1]=='请选择版本'
    assert choose([hit(raw='未打点')])[1]=='请选择版本'
    assert choose([])==([],'未找到歌词')


def test_cache_and_offline(tmp_path,monkeypatch):
    calls=[]
    def fetch(q):
        calls.append(q)
        return [hit()]
    monkeypatch.setattr(lyrics,'fetch',fetch)
    args=('星夜','','',200)
    db=tmp_path/'assets.db'
    for online in (True,True,False):
        assert lyrics.search(*args,online,db)[0][0]['timed']
    assert calls==['星夜']
    lyrics.search(*args,True,db,True)
    assert len(calls)==2


def test_detect_once_and_restore(tmp_path):
    w=Workflow()
    w.db=Project(tmp_path)
    w.wave=SimpleNamespace(suggestions=[(30,40000,''),(90000,180000,'')],length=200000)
    w.song=Song(0,200000,provisional=True)
    w.songs=[w.song]
    w.relist=lambda i:None
    w.fields={'title':SimpleNamespace(setFocus=lambda:None)}
    w.populate()
    a,b=w.songs
    assert a.id!=b.id and a.anchor==30 and b.anchor==90000
    w.song=a
    w.adopt(b,hit(),'自动')
    assert b.at(0)==880 and b.vocal=='岁己 SUI'
    b.start+=100
    assert b.at(0)==780
    w.db.save(w.songs)
    w.populate()
    assert w.db.songs()==w.songs==[a,b]
    w.db.close()


def test_late_result_cannot_replace_manual_work(tmp_path):
    w=Workflow()
    s=Song(0,200000,title='星夜',match='匹配中')
    w.song=s
    w.songs=[s]
    w.home=tmp_path
    w.online=SimpleNamespace(isChecked=lambda:False)
    w.requests={s.id:1}
    w.options={}
    callbacks=[]
    w.background=lambda fn,done,fail:callbacks.append(done)
    w.lookup(s,1,False,False)
    w.requests[s.id]=2
    callbacks[0](([hit()],'自动',''))
    assert not s.rows
    w.lookup(s,2,False,False)
    s.load('[00:00]我的修订','local')
    callbacks[1](([hit()],'自动',''))
    assert s.rows[0].text=='我的修订'
    s.match='待换版'
    with pytest.raises(ValueError):s.validate(200000)
