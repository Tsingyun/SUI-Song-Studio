"""Offline checks for progressive recognition and the single-field inspector."""
import json
import sqlite3
from types import SimpleNamespace
import pytest
from studio import lyrics
from studio.workflow import Workflow,split_query,query_text,fingerprint,new_clip
from studio.domain import Song
from studio.store import Project


def recording(**kw):
    return dict(dict(title='星星',artist='甲歌手',album='夜空',origin='LRCLIB #10',
                     duration=200,raw='[00:01]一二三四五六七八\n[00:10]山河湖海春夏秋冬\n[00:30]看星星'),**kw)


@pytest.mark.parametrize('query,expected',[
    (' 爱人呢 - Amber Kuo ',('爱人呢','Amber Kuo')),
    ('またあした',('またあした','')),
    ('Re-entry — A-Lin',('Re-entry','A-Lin')),
])
def test_entry(query,expected):
    assert split_query(query)==expected
    s=Song(0,200000,title=expected[0],artist=expected[1])
    assert split_query(query_text(s))==expected


def test_appending_while_typing(tmp_path):
    w=Workflow()
    w.db=Project(tmp_path)
    selected=new_clip(2000,61000,'首段')
    selected.start=3050
    selected.title='还在输入'
    w.song=selected
    w.songs=[selected]
    w.wave=SimpleNamespace(suggestions=[],update=lambda:None,length=300000)
    w.list=SimpleNamespace(addItem=lambda x:None)
    w.dismissed=[[201000,255000]]
    w.overview=lambda:None
    w.card=lambda s,n:s.title
    w.integrate([(2100,61200,''),(71000,154000,''),(201010,254920,'')],True)
    assert len(w.songs)==2 and w.songs[0] is selected
    w.db.close()
    db=Project(tmp_path)
    a,b=db.songs()
    assert a.start==3050 and a.detected==[2000,61000] and a.title=='还在输入'
    assert b.start==71000 and b.anchor==b.start
    db.close()


def test_release_evidence_and_explicit_artist():
    cover=recording(artist='乙歌手',album='星星',origin='LRCLIB #20')
    options=[cover,recording(),recording(album='精选',duration=201,origin='LRCLIB #30')]
    found,state=lyrics.rank(options,'星星','','',200)
    assert found[0]['artist']=='甲歌手' and state=='参考'
    assert lyrics.rank(options,'星星','乙歌手','',200)[0][0]['artist']=='乙歌手'
    assert lyrics.rank(options[:2],'星星','','',200)[1]=='请选择版本'


def test_no_network_when_confirmed(tmp_path,monkeypatch):
    db=tmp_path/'history.db'
    lyrics.remember(db,recording())
    monkeypatch.setattr(lyrics,'fetch',lambda _:pytest.fail('unexpected request'))
    hits,_=lyrics.search('星星','','',280,True,db)
    assert hits[0]['confirmed']
    with pytest.raises(InterruptedError):
        lyrics.search('星星','','',200,True,db,True,cancel=lambda:True)


def test_performance_text_separate_from_source(tmp_path):
    db=tmp_path/'history.db'
    item=recording()
    lyrics.remember(db,item)
    for text in ['修改一','修改二']:
        s=Song(0,200000,title='星星')
        s.load(item['raw'],item['origin'])
        prior=fingerprint(s)
        s.rows[0].text=text
        s.shift=880
        assert prior!=fingerprint(s)
        lyrics.save_text(db,s.data())
    with sqlite3.connect(db) as c:
        saved=[json.loads(x[0]) for x in c.execute('SELECT body FROM corrections')]
        assert len(saved)==2 and all('shift' not in x for x in saved)
    hits,_=lyrics.search('星星','','',200,False,db)
    assert hits[0]['raw']==item['raw']


def test_credits_and_readiness():
    info=lyrics.credits(recording(raw='[year:2007]\n[00:00]作词：甲\n[00:01]作曲：乙'))
    assert info=={'发行年份':'2007','作词':'甲','作曲':'乙'}
    s=new_clip(0,200000,'')
    assert not s.ready(s.end)
    s.title='星星'
    s.load(recording()['raw'],'本地')
    assert s.ready(s.end)
    s.match='待换版'
    assert not s.ready(s.end)


def test_mainland_particles_keep_japanese():
    from studio.chinese import simplified
    assert simplified(recording(raw='什麽 那麽'))['raw']=='什么 那么'
    assert simplified(recording(raw='また 什麽'))['raw']=='また 什麽'
