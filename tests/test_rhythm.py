import numpy as np
import pytest

from renderer.credits import album_title
from renderer.editorial import score
from studio import rhythm
from studio.domain import Song
from studio.export import scene


def clicks(bpm, secs=18):
    audio=np.zeros(rhythm.RATE*secs)
    ticks=np.arange(.25,secs,60/bpm)
    wave=np.exp(-np.arange(1400)/260)*np.cos(np.arange(1400)*.22)
    for t in ticks:
        i=round(t*rhythm.RATE)
        if i+len(wave)<=len(audio):
            audio[i:i+len(wave)]=wave*(.07 if t<secs/2 else .93)
    return (audio*32000).astype('<i2').tobytes(),ticks


@pytest.mark.parametrize('tempo',[90,120,150])
def test_beat_tracking_and_join_continuity(tempo):
    pcm,ticks=clicks(tempo)
    x=rhythm.analyse([pcm])
    y=rhythm.analyse(pcm[i:i+34000] for i in range(0,len(pcm),34000))
    np.testing.assert_allclose(x.beats,y.beats)
    np.testing.assert_allclose(x.levels,y.levels)
    assert len(x.beats)>=.88*len(ticks)
    assert np.max(np.min(abs(x.beats[:,None]-ticks),axis=1))<.035
    assert x.section(11,17)>x.section(1,7)
    t=x.beats[5]
    assert x.pulse(t)>x.pulse(t+.15)
    assert x.pulse(t)==x.pulse(t)


def test_silence_and_energy_do_not_retime_lyrics():
    quiet=rhythm.analyse([bytes(32000*10)])
    assert quiet.pulse(3)==quiet.energy(4)==0 and not len(quiet.beats)
    music=rhythm.Rhythm(np.r_[np.zeros(400),np.ones(600)],np.array([4.17]),np.ones(1))
    lines=[dict(t=0,text='晚安'),dict(t=4,text='天空')]
    first,second=score(lines,10,'auto',music)
    assert second.start==4 and second.cut==4.17 and first.stop==4
    assert first.mode!=second.mode
    assert all(c.mode=='edit' for c in score(lines,10,'edit',music))


def test_preview_reuses_audio_only_for_same_clip(monkeypatch,tmp_path):
    p=tmp_path/'a'
    p.write_bytes(b'x')
    cache=rhythm.PreviewAudio()
    monkeypatch.setattr(rhythm,'extract',lambda *args:object())
    song=Song(0,9000)
    def read(track=0):return cache.load(p,track,song,lambda:None)
    ref=read()
    song.title='新标题'
    song.editorial_mode='color'
    assert read() is ref and read(1) is not ref
    ref=read()
    song.start+=1
    assert read() is not ref


def test_album_display_only(tmp_path):
    assert album_title(' 《《春》》 ')=='《春》'
    assert album_title('  ')==album_title(None)==''
    s=Song(0,8000,version='Live')
    for style in 'ABC':
        s.style=style
        assert not scene(s,'',tmp_path,1080,30)['album']
        s.album='Begin Again'
        assert album_title(scene(s,'',tmp_path,1080,30)['album'])=='《Begin Again》'
        assert s.album=='Begin Again'
        s.album=''


def test_selected_audio_track_and_cancel(tmp_path):
    from studio.media import binary, FLAGS
    import subprocess
    path=tmp_path/'two.mkv'
    subprocess.run([binary('ffmpeg'),'-nostdin','-v','error','-f','lavfi','-i',
                    'anullsrc=r=16000:cl=mono:d=10','-f','s16le','-ar','16000',
                    '-ac','1','-i','pipe:0','-map','0:a','-map','1:a','-c:a','pcm_s16le',
                    str(path)],input=clicks(120,10)[0],check=True,creationflags=FLAGS)
    assert len(rhythm.extract(path,0,1500,8500).beats)==0
    audible=rhythm.extract(path,1,1500,8500)
    assert len(audible.beats)>=12 and audible.beats[0]==pytest.approx(.25,abs=.04)
    calls=[]
    def stop():
        calls.append(True)
        if len(calls)>1:raise InterruptedError()
    with pytest.raises(InterruptedError):
        rhythm.extract(path,1,1500,8500,stop)
