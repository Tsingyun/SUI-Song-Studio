from pathlib import Path

from renderer.editorial import rows, score, timed_lines
from renderer.live_render import LRC_RE, WORD_RE, parse_lrc
from studio.domain import Song
from studio.export import scene
from studio.store import Project


def test_cut_and_word_offsets_survive_style_and_history(tmp_path):
    s=Song(10000,40000,anchor=11000,title='夜')
    s.load('[offset:100]\n[00:01.000]<00:01.000>飞向<00:01.500>夜空|Into the night','test')
    db=Project(tmp_path)
    try:
        db.save([s])
        s.style='C'
        s.editorial_mode='poem'
        s.editorial_strength=55
        db.save([s])
        assert db.step(-1)[0].style=='A'
        restored=db.step(1)[0]
        job=scene(restored,'video',tmp_path,2160,60)
        assert (job['style'],job['editorial_mode'],job['editorial_strength'])==('C','poem',55)
        lines=timed_lines(Path(job['lrc']).read_text(encoding='utf8'),parse_lrc,WORD_RE,LRC_RE)
        assert lines[0]['words']==[1.9,1.9,2.4,2.4]
        assert parse_lrc(Path(job['trans']).read_text(encoding='utf8'))[0]['t']==1.9
    finally:
        db.close()


def test_silence_and_refrain():
    lines=[dict(t=t,text='飞向夜空') for t in (0,2,4,6,22)]
    cues=score(lines,42,'auto')
    assert cues==score(lines,42,'auto')
    assert cues[3].stop<22 and cues[-1].stop<42
    assert cues[0].gesture=='rise'
    assert cues[1].force>cues[0].force
    assert 'type' in [c.mode for c in cues]
    for m in ('edit','poem','type','color'):
        assert all(c.mode==m for c in score(lines,42,m))


def test_long_bilingual_lines():
    for s in ['别让星空坠落 Please stay with me, forever.','星の光 日本語の歌詞が長くなっても','月光'*120]:
        pieces=rows(s)
        assert len(pieces)==2
        assert ''.join(pieces).replace(' ','')==s.replace(' ','')
        if 'forever' in s:assert 'forever' in pieces[-1]


def test_short_attacks_do_not_flash_between_pages():
    cues=score([dict(t=0,text='起'),dict(t=.4,text='飞向天空'),dict(t=.8,text='飞向天空')],4,'auto')
    assert len({c.mode for c in cues})==1
    assert [c.start for c in cues]==[0,.4,.8]
