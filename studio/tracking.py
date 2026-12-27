"""SUI-specific optical anchors. Adapted from MIT tools/face_track.py
at af1050f, copyright 2026 Tsingyun. See renderer/LICENSE.
"""
import subprocess,threading,time
import numpy as np
import cv2
from .media import FLAGS,binary

def frames(src,start,end,video,stop):
    args=[binary('ffmpeg'),'-v','error','-xerror','-nostdin','-ss',str(start/1000),
          '-threads','3','-i',src,'-map',f'0:{video}','-t',str((end-start)/1000),
          '-vf','fps=4:start_time=0,scale=1280:720','-pix_fmt','bgr24','-f','rawvideo','-']
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAGS) as proc:
        done=threading.Event()
        last=time.monotonic()
        def watchdog():
            while not done.wait(.2):
                if stop() or time.monotonic()-last>30:
                    proc.kill()
                    return
        watcher=threading.Thread(target=watchdog,daemon=True)
        watcher.start()
        try:
            while block:=proc.stdout.read(1280*720*3):
                if stop():raise InterruptedError
                if len(block)!=1280*720*3:raise ValueError('跟踪解码中断')
                last=time.monotonic()
                yield np.frombuffer(block,np.uint8).reshape(720,1280,3)
            if stop():raise InterruptedError
            if proc.wait(timeout=8):raise ValueError('跟踪视频解码失败')
        finally:
            done.set()
            watcher.join(1)
            if proc.poll() is None:proc.kill()


def head_box(bgr: np.ndarray) -> tuple[int, int, int, int] | None:
    """白发亮块的外接框。只用来限定搜索范围。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, w = bgr.shape[:2]
    m = ((hsv[:, :, 2] >= 165) & (hsv[:, :, 1] <= 80)).astype(np.uint8) * 255
    m[:, : int(w * 0.18)] = 0          # 左侧弹幕栏
    m[:, int(w * 0.82):] = 0           # 右侧挂件栏
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, _lab, stats, _cent = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return None
    i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[i, cv2.CC_STAT_AREA] < 3000:
        return None
    # 太小的框不可信（多半是画面里的白色 UI）
    if stats[i, cv2.CC_STAT_WIDTH] < w * 0.08 or stats[i, cv2.CC_STAT_HEIGHT] < h * 0.10:
        return None
    return tuple(int(v) for v in stats[i, :4])      # type: ignore[return-value]


def eye_pair(bgr: np.ndarray, hb: tuple[int, int, int, int],
             hue_span: int = 8) -> tuple[float, float, float, tuple, tuple] | None:
    """头部框内找双眼。返回 (cx, cy, 眼距, 左瞳, 右瞳)，坐标是 PROC 图坐标。"""
    x, y, w, h = hb
    H, W = bgr.shape[:2]
    x0, x1 = max(0, x), min(W, x + w)
    y0, y1 = max(0, y), min(H, y + h)
    roi = bgr[y0:y1, x0:x1]
    if roi.shape[0] < 40 or roi.shape[1] < 40:
        return None
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    hh, ww = roi.shape[:2]
    m = (((hsv[:, :, 0] <= hue_span) | (hsv[:, :, 0] >= 180 - hue_span))
         & (hsv[:, :, 1] >= 110) & (hsv[:, :, 2] >= 90)).astype(np.uint8) * 255
    # 眼睛不会长在下半张脸以下：砍掉下 38%（下巴/衣领/手）
    m[int(hh * 0.62):, :] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, _lab, stats, cent = cv2.connectedComponentsWithStats(m, 8)
    blobs = []
    for i in range(1, n):
        a = int(stats[i, cv2.CC_STAT_AREA])
        bw, bh = int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT])
        if a < ww * hh * 0.0015 or a > ww * hh * 0.12:
            continue
        if bh == 0 or bw / bh < 0.55 or bw / bh > 3.2:
            continue
        blobs.append((a, float(cent[i][0]), float(cent[i][1])))
    if len(blobs) < 2:
        return None
    blobs.sort(key=lambda b: -b[0])
    best = None
    for i in range(min(6, len(blobs))):
        for j in range(i + 1, min(6, len(blobs))):
            a1, cx1, cy1 = blobs[i]
            a2, cx2, cy2 = blobs[j]
            dx, dy = abs(cx1 - cx2), abs(cy1 - cy2)
            if dx < ww * 0.06 or dx > ww * 0.55:
                continue
            if dy > dx * 0.42:                      # 必须大致水平并列
                continue
            if min(a1, a2) / max(a1, a2) < 0.30:    # 面积相近（同一对眼睛）
                continue
            score = (a1 + a2) - dy * 30 - abs(dx - ww * 0.26) * 4
            if best is None or score > best[0]:
                best = (score, (cx1, cy1, a1), (cx2, cy2, a2))
    if not best:
        return None
    _, p1, p2 = best
    c1 = (x0 + p1[0], y0 + p1[1])
    c2 = (x0 + p2[0], y0 + p2[1])
    d = float(np.hypot(c1[0] - c2[0], c1[1] - c2[1]))
    mx, my = (c1[0] + c2[0]) / 2.0, (c1[1] + c2[1]) / 2.0
    return mx, my, d, c1, c2


def _smooth(a: np.ndarray, k: int = 5, alpha: float = 0.35) -> np.ndarray:
    if a.size == 0:
        return a
    med = a.copy()
    h = k // 2
    for i in range(a.size):
        lo, hi = max(0, i - h), min(a.size, i + h + 1)
        med[i] = np.median(a[lo:hi])
    out = med.copy()
    for i in range(1, med.size):
        out[i] = out[i - 1] + alpha * (med[i] - out[i - 1])
    return out



def track(src,start,end,video,stop,progress):
    head_tpl = None
    prev = None          # 上一有效眼中心
    prev_head = None     # 上一有效头部框
    hold_since = None
    rows = []
    stats = {"eyes": 0, "tpl": 0, "hold": 0, "total": 0}


    for i, bgr in enumerate(frames(src,start,end,video,stop)):
        t = i / 4
        if i%8==0:progress(min(99,round(i*25000/(end-start))),'跟踪面部')
        if hold_since is not None and t-hold_since>2:
            prev=prev_head=head_tpl=None
        stats["total"] += 1
        hb = head_box(bgr)
        got = None
        src_kind = "hold"
        if hb:
            got = eye_pair(bgr, hb)
            if got:
                src_kind = "eyes"
        if got is None and head_tpl is not None and prev_head is not None:
            # 眼部判别失败（闭眼/手挡/表情）：在上一帧头部位置附近做模板匹配
            px, py, pw, ph = prev_head
            pad = int(pw * 0.35)
            sx0, sy0 = max(0, px - pad), max(0, py - pad)
            sx1 = min(bgr.shape[1], px + pw + pad)
            sy1 = min(bgr.shape[0], py + ph + pad)
            sub = bgr[sy0:sy1, sx0:sx1]
            th, tw = head_tpl.shape[:2]
            if sub.shape[0] >= th and sub.shape[1] >= tw:
                r = cv2.matchTemplate(sub, head_tpl, cv2.TM_CCOEFF_NORMED)
                _, mxv, _, mloc = cv2.minMaxLoc(r)
                if mxv >= 0.55:
                    # 模板左上 → 头部框左上 → 眼部落在头部框的固定相对位置
                    nx, ny = sx0 + mloc[0], sy0 + mloc[1]
                    rx, ry = (prev[0] - px) / max(1, pw), (prev[1] - py) / max(1, ph)
                    got = (nx + rx * tw, ny + ry * th, prev[2] if prev else 0, None, None)
                    hb = (nx, ny, tw, th)
                    src_kind = "tpl"
        if got is not None:
            mx, my, d = got[0], got[1], got[2]
            if prev is not None and d > 0:
                # 单帧位移上限：超过 12% 工作宽视为误检（换行/画面切换）
                if abs(mx - prev[0]) > bgr.shape[1] * 0.12:
                    got = None
                    src_kind = "hold"
        if got is None:
            stats["hold"] += 1
            if hold_since is None:
                hold_since = t
            if prev is not None:
                mx, my = prev[0], prev[1]
                d = prev[2]
            else:
                # 从未检出：给画面中位（宁可偏中间，也不许乱指）
                mx, my, d = bgr.shape[1] * 0.5, bgr.shape[0] * 0.38, 0.0
            hb_use = prev_head
        else:
            stats[src_kind] = stats.get(src_kind, 0) + 1
            hold_since = None
            hb_use = hb
            if src_kind == "eyes":
                # 首帧/换形象时更新模板（只在眼眶判别成功时更新，避免污染）
                if head_tpl is None or i % 60 == 0:
                    x, y, w, h = hb
                    head_tpl = bgr[y:y + h, x:x + w].copy()
            prev = (mx, my, d)
            prev_head = hb_use

        rows.append({"t": round(t, 3), "x": round(float(mx), 2), "y": round(float(my), 2),
                     "d": round(float(d), 2), "src": src_kind,
                     "head": list(hb_use) if hb_use else None})


    n=len(rows)
    if abs(n-(end-start)/250)>2 or not n:raise ValueError('跟踪帧数不符')
    if stats['eyes']<max(2,n*.04):raise ValueError('可靠双眼锚点不足，保留手动取景')
    good=[i for i,r in enumerate(rows) if r['src']!='hold']
    coords=[]
    for axis in ('x','y'):
        coords.append(_smooth(np.interp(np.arange(n),good,[rows[i][axis] for i in good])))
    return dict(start=start,end=end,points=[[round(x),round(y)] for x,y in zip(*coords)],
                eyes=stats['eyes'],observed=len(good))
