import pytest
from studio.domain import Song, ms_of, frame_ms, stamp
from studio.store import Project


def test_axis():
    s=Song(30000,40000,1500)
    s.load("[offset:+120]\n[00:29.30][00:32.77]云影|Clouds\n[00:36.18]星光","test")
    s.shift=70
    assert [t for t,_ in s.visible()]==[750,4220,7630]
    s.validate(50000)
    s.rate=1010000
    s.move(1,4700)
    assert s.at(1)==4700
    assert ms_of(stamp(-3912345))==-3912345
    assert frame_ms(30000,"30000/1001")==1001000
    assert frame_ms(24000,"24000/1001")==1001000


def test_versions(tmp_path):
    a,b=Song(0,9000),Song(10000,16000)
    a.load("[00:01]abc","A")
    b.load("txt","B")
    with pytest.raises(ValueError): b.validate(17000)
    db=Project(tmp_path)
    with pytest.raises(ValueError): Project(tmp_path)
    db.save([a,b])
    snap=db.enqueue(a.data())
    db.mark(snap,'running')
    b.title='new'
    db.save([a,b])
    assert db.step(-1)[1].title!=b.title
    db.close()
    db=Project(tmp_path)
    assert db.history()[0][2]=='interrupted'
    assert db.step(1)==[a,b] and a.id!=b.id
    db.close()

