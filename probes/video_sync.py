"""Compare a central patch of the rendered performance against adjacent source frames.
For 1080p60 sources with the standard 980px crop and 30fps output.
"""
import subprocess,sys
import cv2
import numpy as np

def gray(path,t,w,h,n):
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-ss',str(t),'-i',str(path),
        '-frames:v',str(n),'-vf',f'scale={w}:{h},format=gray','-f','rawvideo','-'],timeout=30)
    return np.frombuffer(raw,'u1').reshape(n,h,w)

def check(src,out,start,duration,cover=3):
    for portion in (.1,.3,.5,.7,.9):
        t=round(duration*portion)
        # Downsample the visible panel to 1/4 source scale, excluding subtitles and fades.
        # A single static pose or blinking eye can match an unrelated frame.
        # Vote over a second and report the runner-up outside +/- 2 input frames.
        dst=gray(out,t+cover-.5,436,245,30)
        frames=gray(src,start+t-.9,480,270,110)
        curves=[]
        for i in range(0,30,2):
            patch=dst[i,33:190,28:166]
            curves.append([cv2.matchTemplate(f,patch,cv2.TM_CCOEFF_NORMED).max()
                           for f in frames[2*i:2*i+49]])
        scores=np.mean(curves,axis=0)
        best=int(np.argmax(scores))
        margin=float(scores[best]-scores[np.abs(np.arange(len(scores))-best)>2].max())
        print(t,round((best-24)*1000/60,1),round(float(scores[best]),4),
              round(float(scores[24]),4),'margin',round(margin,4),flush=True)


if __name__=='__main__':
    check(sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4]))

