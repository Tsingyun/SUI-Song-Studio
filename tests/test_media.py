import subprocess
import numpy as np
import pytest
from studio import media


def test_bed():
    x=np.zeros((500,3))
    x[:,0]=-100
    x[70:320]=[-16,.1,.91]
    x[110:119]=[-90,.1,0]
    assert len(media.candidates(x))==1
    assert not media.candidates(x,100)
    assert not media.candidates(np.zeros((9,3)))


@pytest.mark.parametrize('suffix',['flv','mp4','mkv','mov'])
def test_wave(tmp_path,suffix):
    f=tmp_path/('测试 文件.'+suffix)
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=128x128:r=30:d=2',
                    '-f','lavfi','-i','sine=d=2','-c:v','libx264','-c:a','aac',str(f)],check=True)
    info=media.inspect(f)
    assert info['width']==128
    def scan(stop=False):
        return media.analyse(f,0,info['length'],tmp_path/'wave',lambda:stop,lambda *a:None)
    with pytest.raises(InterruptedError): scan(True)
    peaks,stats,key=scan()
    assert len(peaks)>=190 and stats.shape[1]==3
    assert np.array_equal(peaks,scan()[0])
    next((tmp_path/'wave').glob('*.npz')).write_bytes(b'bad')
    assert scan()[2]==key

