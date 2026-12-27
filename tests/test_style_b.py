from pathlib import Path
import hashlib
import pytest
from PIL import Image
from renderer.sleeve import prepare_art, smooth, VIDEO
from studio.store import Project,save_art
from studio.domain import Song
from studio.export import scene
from studio.workflow import Workflow


def test_existing_projects_and_shared_timeline(tmp_path):
    song=Song(**dict(start=130000,end=180000,title='灯火',artist='原唱'))
    song.load('[offset:130]\n[00:03]灯火|Light\n[00:12]星辰','test')
    song.shift=45
    assert song.style=='A' and not song.artwork
    a=scene(song,'test.mp4',tmp_path,1080,30)
    before=[Path(a[tag]).read_bytes() for tag in ('lrc','trans')]
    song.style='B'
    b=scene(song,'test.mp4',tmp_path,2160,30)
    assert a.pop('style')=='A' and b.pop('style')=='B'
    assert a.pop('res')==1 and b.pop('res')==2
    assert before==[Path(b[tag]).read_bytes() for tag in ('lrc','trans')]
    assert a==b


def test_art_is_local_and_undoable(tmp_path):
    w=Workflow()
    w.db=Project(tmp_path)
    try:
        image=tmp_path/'original.png'
        Image.new('RGB',(350,260),(30,85,135)).save(image)
        s=Song(0,70000,title='灯火')
        w.db.save([s])
        s.style='B'
        s.artwork=save_art(tmp_path,image)
        assert save_art(tmp_path,image)==s.artwork
        w.db.save([s])
        assert w.db.step(-1)[0].style=='A'
        assert w.db.step(1)[0]==s
        copy=Path(w.art_path(s))
        assert hashlib.sha256(copy.read_bytes()).hexdigest()==s.artwork
        assert prepare_art(copy)[0].size==(260,260)
        image.unlink()
        assert copy.exists()
        s.artwork='../bad.png'
        with pytest.raises(ValueError):w.art_path(s)
    finally:w.db.close()


def test_style_and_art_belong_to_submitted_take(tmp_path):
    w=Workflow()
    w.db=Project(tmp_path)
    try:
        s=Song(2000,26000,title='灯火',style='B',artwork='a'*64)
        jobs=[]
        w.enqueue=jobs.append
        w.src='source'
        w.tracks=type('Tracks',(),dict(currentIndex=lambda _:0))()
        w.submit_song(s,tmp_path,dict(height=1080))
        s.style='A'
        s.artwork=''
        assert jobs[0]['song']['style']=='B'
        assert Path(jobs[0]['art_path']).name=='a'*64+'.png'
    finally:w.db.close()


def test_transition_and_frame_bounds():
    assert prepare_art('')[0] is None
    path=[smooth(i/48) for i in range(-1,50)]
    assert path==sorted(path) and path[0]==0 and path[-1]==1
    assert max(b-a for a,b in zip(path,path[1:]))<.032
    x,y,w,h=VIDEO
    assert x+w<1000 and y+h<802
