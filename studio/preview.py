"""预览采用独立 GL 线程。仅保留最新请求，避免 UI 积压解码帧。"""
import tempfile
import threading
from pathlib import Path
import av
import numpy as np
from PySide6.QtCore import QThread,Signal
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoFrame,QVideoFrameFormat
from .export import scene, LiveRenderer


def direct_planes(frame):
    """Keep decoder YUV planes intact for standard limited-range HD sources."""
    fmt=QVideoFrameFormat.PixelFormat
    if (frame.width(),frame.height())!=(1920,1080) or frame.pixelFormat() not in (fmt.Format_NV12,fmt.Format_YUV420P):
        return None
    if frame.surfaceFormat().colorRange()==QVideoFrameFormat.ColorRange.ColorRange_Full:return None
    if not frame.map(QVideoFrame.MapMode.ReadOnly):return None
    try:
        def plane(i,h,w):
            return np.frombuffer(frame.bits(i),np.uint8,count=frame.bytesPerLine(i)*h).reshape(h,-1)[:,:w]
        y=plane(0,1080,1920).copy()
        if frame.pixelFormat()==fmt.Format_NV12:return y,plane(1,540,1920).copy()
        uv=np.empty((540,1920),np.uint8)
        uv[:,::2]=plane(1,540,960)
        uv[:,1::2]=plane(2,540,960)
        return y,uv
    finally:frame.unmap()


class Canvas(LiveRenderer):
    def _build_cover(self):
        # Interactive edits should not allocate the poster on every revision.
        self.cover_ready=False

    def _draw_cover(self,i):
        if not self.style_b and not self.style_c and not self.cover_ready:
            super()._build_cover()
            self.cover_ready=True
        super()._draw_cover(i)

    def _open_pipes(self):
        self.body_frames=round(self.duration*self.fps)
        self.pad_frames=0
        self.last=None
        self._decoded=None

    def _exchange(self,*args):
        return self.planes

    def _emit(self):
        rgb=self.fbo.read(components=3,alignment=1)
        self.result=QImage(rgb,self.W,self.H,self.W*3,QImage.Format_RGB888).mirrored(False,True)

    def draw(self,frame,t):
        i=max(0,round(t*self.fps/1000)+self.cover_frames)
        if i>=self.cover_frames:
            self.planes=direct_planes(frame)
            if self.planes is None:
                image=frame.toImage().convertToFormat(QImage.Format_RGBA8888)
                if image.isNull():
                    return None
                raw=np.frombuffer(image.constBits(),np.uint8).reshape(image.height(),image.width(),4)
                yuv=av.VideoFrame.from_ndarray(raw,format='rgba').reformat(
                    width=1920,height=1080,format='nv12',dst_colorspace='ITU709').to_ndarray()
                self.planes=(yuv[:1080],yuv[1080:])
            if not self.style_c and (self.last is None or i<self.last or i>self.last+4):
                self.scrollY=0
                self._crop_x=None
                self._amb_ready=False
                for sp in self.sprites:
                    for k in ('act','bl','bs'):
                        sp.pop(k,None)
                for j in range(max(self.cover_frames,i-65),i):
                    self._update_motion((j-self.cover_frames)*self.dt)
        self.render_frame(i)
        self.last=i
        return self.result


class Preview(QThread):
    ready=Signal(int,QImage)
    error=Signal(str)

    def __init__(self):
        super().__init__()
        self.pending=None
        self.cond=threading.Condition()

    def submit(self,rev,song,frame,t,source='',track=0):
        with self.cond:
            self.pending=(rev,song,frame,t,source,track)
            self.cond.notify()

    def release_scene(self):
        with self.cond:
            self.pending=('release',None,None,0,'',0)
            self.cond.notify()

    def stop(self):
        self.requestInterruption()
        with self.cond:
            self.cond.notify()

    def run(self):
        from .rhythm import PreviewAudio
        audio=PreviewAudio()
        current=None
        canvas=None
        from .cache import folder
        scratch=folder(self.cache_home,'preview') if hasattr(self,'cache_home') else None
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            try:
                while True:
                    with self.cond:
                        self.cond.wait_for(lambda:self.pending or self.isInterruptionRequested())
                        if self.isInterruptionRequested():
                            break
                        rev,song,frame,t,source,track=self.pending
                        self.pending=None
                    try:
                        if current!=rev:
                            if canvas and hasattr(canvas,'ctx'):
                                canvas.ctx.release()
                            canvas=None
                            current=None
                            if rev=='release':continue
                            with self.cond:
                                if self.cond.wait_for(lambda:self.isInterruptionRequested() or
                                        (self.pending and self.pending[0]!=rev),.055):continue
                            job=scene(song,'',Path(tmp),1080,30)
                            if source and song.style=='C' and track>=0:
                                def cancel():
                                    with self.cond:
                                        if self.isInterruptionRequested() or (self.pending and self.pending[0]!=rev):
                                            raise InterruptedError()
                                try:
                                    job['rhythm']=audio.load(source,track,song,cancel)
                                except InterruptedError:
                                    continue
                            canvas=Canvas(job,'')
                            canvas.prepare()
                            current=rev
                        with self.cond:
                            if self.pending and self.pending[0]!=rev:continue
                        image=canvas.draw(frame,t)
                        if image is not None:
                            self.ready.emit(rev,image)
                    except BaseException as e:
                        if canvas and hasattr(canvas,'ctx'):canvas.ctx.release()
                        current=canvas=None
                        self.error.emit(str(e) or type(e).__name__)
            finally:
                if canvas and hasattr(canvas,'ctx'):
                    canvas.ctx.release()
