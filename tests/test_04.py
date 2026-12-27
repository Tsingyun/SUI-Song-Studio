import json
import numpy as np
import pytest
from studio import detection,lyrics,subtitles
from studio.domain import Song
from studio.chinese import simplified,convert


def test_fine_fade_and_exit():
    peaks=np.ones(11000)*.03
    peaks[:800]=.15
    peaks[800:900]=.00001
    peaks[9920:10040]=np.linspace(.02,.0005,120)
    peaks[10040:]=0
    start,end=detection.fine_edges(peaks,10000,100000)
    assert (start,end)==(8000,100700)


def test_quiet_conversation_kept_for_review(monkeypatch):
    f=np.tile([-17.,.2,1.],(1500,1))
    f[:500]=[-30,.2,.8]
    monkeypatch.setattr(detection,'coarse',lambda *a:[[0,100000,'test']])
    extra=[]
    assert detection.ranked(f,review=extra)==[]
    assert extra[0][:2]==[0,100000]


def test_restart_and_soft_interlude():
    f=np.tile([-18.,.1,1.],(2000,1))
    f[500:525]=[-50,.1,.9]
    f[1520:1530]=[-85,0,0]
    assert detection.split_restart(f,10000,300000) is None
    f[500:525]=[-85,0,0]
    assert detection.split_restart(f,10000,300000)==(125250,131250,380750)


def test_traditional_fallback_offline_reuse(monkeypatch,tmp_path):
    calls=[]
    def fetch(q):
        calls.append(q)
        if q=='爱人呢':return []
        return [dict(origin='LRCLIB #2',title='愛人呢',artist='郭采潔',duration=222,album='愛',
                    raw='[00:01]愛過\n[00:02]這個\n[00:04]來時')]
    monkeypatch.setattr(lyrics,'fetch',fetch)
    db=tmp_path/'cache'
    for online in (True,False):
        choices,_=lyrics.search('爱人呢','','',222,online,db)
        assert choices[0]['artist']=='郭采洁' and '爱过' in choices[0]['raw']
        assert not choices[0]['native_simplified']
    assert calls==['爱人呢','愛人呢']


def test_preserve_japanese_and_local_user_text():
    v=dict(raw='[00:01]愛している',title='愛',artist='歌手',album='')
    assert simplified(v)==v
    s=Song(1000,9000)
    s.load('[00:01]愛過','manual')
    assert s.rows[0].text=='愛過'


def test_user_selected_library(tmp_path):
    d=dict(info=dict(artist='原唱'),lrc='[00:01]星\n[00:02]光\n[00:03]雨')
    (tmp_path/'_lrc_晨星.json').write_text(json.dumps(d))
    (tmp_path/'_lrc_bad.json').write_text('bad')
    (tmp_path/'ov_别的歌.lrc').write_text('ignore')
    db=tmp_path/'cache'
    assert lyrics.import_library(tmp_path,db)==1
    assert lyrics.search('晨星','','',190,False,db)[0][0]['artist']=='原唱'


def test_cues_absolute_once_reject_outlier_and_unrelated():
    s=Song(60000,145000)
    s.load('[offset:100]\n[00:01]今天第一句\n[00:15]明天第二句\n[00:31]月亮第三句\n[00:44]星星第四句','test')
    data='\n\n'.join(f'{i}\n00:01:{t:02},200 --> 00:01:{t+2:02},000\n{row.text}'
                     for i,(row,t) in enumerate(zip(s.rows,[1,15,31,53])))
    result=subtitles.suggestions(s,data)
    assert [t for i,t,c in result]==[1200,15200,31200,44200]
    assert result[-1][-1]==0 and s.at(0)==900
    assert not subtitles.suggestions(s,data.replace('00:01','00:04'))


def test_noisy_subtitles_keep_constant_rate(monkeypatch):
    s=Song(0,120000)
    s.load(chr(10).join(f'[00:{i*5+1:02}]第{i}行歌词' for i in range(12)),'test')
    noisy=[-600,-210,-320,-100,-290,-440,-170,-360,-250,-260,-700,-550]
    monkeypatch.setattr(subtitles,'anchors',lambda *_:[(i,d,1) for i,d in enumerate(noisy)])
    shifts={t-s.at(i) for i,t,_ in subtitles.suggestions(s,'')}
    assert len(shifts)==1
    monkeypatch.setattr(subtitles,'anchors',lambda *_:[(i,i*100,1) for i in range(12)])
    shifts=[t-s.at(i) for i,t,_ in subtitles.suggestions(s,'')]
    assert shifts[-1]-shifts[0]>=700
