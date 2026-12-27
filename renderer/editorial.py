"""C / Experimental Music Editorial. Absolute-time score and GPU print layers."""
from bisect import bisect_right
from collections import Counter, OrderedDict
from dataclasses import dataclass
from math import sin, cos, pi
import re
import unicodedata

import moderngl
import numpy as np
from PIL import Image, ImageDraw
if __package__:
    from .credits import album_title
else:
    from credits import album_title
if __package__:
    from .sleeve import prepare_art, smooth
else:
    from sleeve import prepare_art, smooth

INK = (.047, .042, .063)
PAPER = (.966, .944, .88)
RED = (1., .19, .075)
LIME = (.86, 1., .09)
NAMES = dict(edit='EDITORIAL', type='TYPE EXPLOSION', color='CHROMATIC',
             poem='POETIC MOTION', rest='INTERLUDE')


@dataclass(frozen=True)
class Cue:
    start: float
    stop: float
    mode: str
    force: float
    gesture: str
    chapter: int
    cut: float


def timed_lines(text, parse, word_re, line_re):
    # A tag marks the start of a run and does not itself occupy a glyph.
    lines=parse(text)
    by_time={l['t']:l for l in lines}
    for raw in text.splitlines():
        if not word_re.search(raw):continue
        parsed=parse(raw)
        if not parsed:continue
        line=by_time[parsed[0]['t']]
        body=line_re.sub('',raw).strip()
        pos=0
        stamp=line['t']
        offsets=[]
        for match in word_re.finditer(body):
            offsets.extend([stamp]*(match.start()-pos))
            stamp=max(stamp,int(match[1])*60+float(match[2].replace(':','.')))
            pos=match.end()
        offsets.extend([stamp]*(len(body)-pos))
        plain=word_re.sub('',body)
        lead=len(plain)-len(plain.lstrip())
        line['words']=offsets[lead:lead+len(line['text'])]
    return lines


def score(lines, duration, mode, rhythm=None):
    """Infer sections from phrase gaps, pace and refrains, never from frame history."""
    keys = [re.sub(r'[^\w]', '', l['text']).lower() for l in lines]
    count = Counter(keys)
    result = []
    chapter = 0
    for i, line in enumerate(lines):
        start = line['t']
        following = lines[i+1]['t'] if i+1 < len(lines) else duration
        words = line.get('words') or []
        limit = max(start+min(9, 3+len(keys[i])*.4), max(words, default=start)+.65)
        stop = min(following, limit if following-limit > 1.5 else following)
        gap = max(.01, stop-start)
        if i == 0 or start-result[-1].stop > 1 or (i >= 4 and i%6 == 0):
            chapter += 1
        neighbours = lines[max(0,i-1):i+3]
        pace = (neighbours[-1]['t']-neighbours[0]['t']) / max(1,len(neighbours)-1)
        refrain = count[keys[i]] > 1 and len(keys[i]) >= 2
        density = len(keys[i])/(gap*(2 if keys[i].isascii() else 1))
        force = min(1., .12 + .29*smooth((5-pace)/3) + .23*smooth(density/5)
                    + .30*refrain + .15*start/max(duration,.01))
        cut=start
        level=None
        if rhythm is not None:
            level=rhythm.section(start,stop)
            lead=rhythm.section(max(0,start-2),start)
            force=min(1.,.52*force+.48*level+.23*max(0,level-lead))
            if result and start-result[-1].stop<.05:
                radius=min(.34,gap*.21,(start-result[-1].start)*.21)
                beat=rhythm.nearest(start,radius)
                if beat is not None:cut=beat
        gesture = 'arc'
        for pattern, effect in [('坠|落|沉|fall','fall'), ('碎|裂|break|shatter','split'),
                                ('散|消失|远去|fade','drift'), ('烧|燃|火|fire','heat'),
                                ('拥|抱|靠近|hold','join'), ('飞|翔|空|fly','rise'),
                                ('独|寂|alone','still')]:
            if re.search(pattern,line['text'],re.I):
                gesture = effect
                break
        style = mode
        if style not in ('edit','type','poem','color'):
            if level is not None and level<.34:
                style='poem' if gap>=2.1 else 'edit'
            elif force >= (.74 if level is not None else .69):
                style = 'type' if (chapter+i//3)%3 or start > duration*.77 else 'color'
            elif gap > 2.1 and (gesture != 'arc' or chapter%4 == 2):
                style = 'poem'
            elif force > .51 or chapter%4 == 3:
                style = 'color'
            else:
                style = 'edit'
            if level is not None and result and start-result[-1].stop<.05:
                # Keep a spread open over adjacent phrases of similar intensity.
                prev=result[-1]
                if abs(prev.force-force)<.095 and prev.chapter==chapter and i%3:
                    style=prev.mode
            # Avoid strobing between paper and black on tightly spaced attacks.
            if result and start-result[-1].start<1.05 and start-result[-1].stop<.1:
                style=result[-1].mode
        result.append(Cue(start, stop, style, force, gesture, chapter, cut))
    return result


# One print plate handles text masks, record grooves, jacket and procedural ink.
# Signed distance in design pixels. Only the outer print margin is softened.
APERTURE = """
uniform vec2 paperSize;
uniform vec3 spot;
uniform vec3 binding;
float vignette(vec2 uv, inout vec3 c){
    vec2 xy=(uv-.5)*paperSize;
    float soft=binding.x;
    float r=(xy.x*xy.y<0. ? 42. : 126.)+soft*82.;
    vec2 q=abs(xy)-paperSize*.5+r;
    float d=r-length(max(q,vec2(0.)))-min(max(q.x,q.y),0.);
    float feather=mix(20.,64.,soft);
    if(d>=max(42.,feather))return 1.;
    if(d<=0.)return 0.;
    float a=smoothstep(0.,feather,d);
    float rim=1.-smoothstep(1.,2.4,abs(d-7.));
    float line=1.-smoothstep(.2,1.5,abs(d-14.));
    float u=fract(atan(xy.y,xy.x)/6.283185+.5);
    float sweep=pow(.5+.5*cos(12.56637*u-binding.z),6.);
    float tint=(.18+.46*sweep+.19*binding.y);
    c=mix(c,spot,(1.-smoothstep(0.,42.,d))*.42);
    c=mix(c,spot,rim*.86);
    c=mix(c,vec3(1.,.98,.9),line*tint);
    return max(a,max(rim*.87,line*tint));
}
"""


PLATE = """
#version 330
in vec2 v_uv;
uniform sampler2D src;
uniform vec4 ink, fx;
uniform vec3 dye;
uniform int kind;
out vec4 frag;
void main(){
    vec2 p = v_uv - .5;
    float t=fx.x;
    if(kind==0){
        vec2 uv=v_uv;
        uv.x+=fx.y*sign(sin(uv.y*14.))*sin(3.*uv.y+1.);
        uv.y+=fx.z*sin(15.*uv.x+3.*t);
        float a=texture(src,uv).r;
        if(fx.w<0.){
            vec2 d=1.8*fwidth(uv);
            float edge=max(max(texture(src,uv+d).r,texture(src,uv-d).r),
                           max(texture(src,uv+vec2(-d.x,d.y)).r,texture(src,uv+vec2(d.x,-d.y)).r));
            a=max(0.,edge-a);
        }
        frag=vec4(ink.rgb,ink.a*a);
    }else if(kind==4){
        float d=length(p);
        float aa=max(.0001,fwidth(d));
        float arc=1.-smoothstep(aa*.45,aa*1.55,abs(d-.493));
        frag=vec4(ink.rgb,ink.a*arc);
    }else if(kind==1){
        frag=vec4(texture(src,v_uv).rgb,ink.a);
    }else if(kind==2){
        float r=length(p);
        if(r>.5)discard;
        float a=atan(p.y,p.x)+t*.43;
        float shine=pow(abs(cos(a*2.+.2)),12.);
        vec3 c=vec3(.052+.18*shine+.033*sin(565.*r));
        if(r<.17)c=dye;
        if(r<.022)c=ink.rgb;
        frag=vec4(c,ink.a);
    }else{
        p.x*=1.778;
        p+=vec2(.41*cos(t*.43),.16*sin(t*.64));
        float d=length(p)+.11*sin(5.*p.x+2.*t+sin(p.y*7.));
        float z=sin(d*12.-t*2.);
        vec3 c=mix(ink.rgb,dye,smoothstep(-.75,.85,z)*fx.y);
        float bands=smoothstep(.46,.53,fract(d*34.-t*.6));
        c=mix(c,vec3(.99,.23,.09),fx.z*bands*smoothstep(.2,.85,d));
        frag=vec4(c,ink.a);
    }
}
"""


def groups(text):
    # Preserve Latin words, combining marks and closing punctuation.
    units = []
    for token in re.findall(r"[A-Za-z0-9]+(?:['’.-][A-Za-z0-9]+)*|.", text):
        if units and (unicodedata.combining(token[0]) or token[0] in ' ，。、？！：；…！,.!?）”」ー'):
            units[-1] += token
        else:
            units.append(token)
    return units


def rows(text):
    units = groups(text)
    def width(s):
        return sum(.55 if c.isascii() else 1. for c in s)
    length = width(text)
    if length < 13 or len(units)<2:
        return [text]
    running = 0.
    best = length
    k = 1
    for n,u in enumerate(units[:-1],1):
        running += width(u)
        cost=abs(running-length*.5)
        if u[-1] in '，。 、,.!?':cost*=.8
        if cost<best:
            k,best=n,cost
    return [''.join(units[:k]).rstrip(), ''.join(units[k:]).lstrip()]


class Edition:
    def __init__(self,r,vertex,font,lang):
        self.r, self.font, self.lang = r,font,lang
        self.cache = OrderedDict()
        self.memory = 0
        j = r.job
        self.power = min(1.5,max(.2,j.get('editorial_strength',100)/100))
        self.rhythm=j.get('rhythm')
        self.cues = score(r.lines,r.duration,j.get('editorial_mode'),self.rhythm)
        self.pulse=0.
        self.energy=.45
        self.starts = [c.start for c in self.cues]
        self.cuts = [c.cut for c in self.cues]
        self.title = j.get('title') or ''
        self.voice = j.get('vocal') or ''
        self.album = album_title(j.get('album'))
        self.credits = self.voice + ('     /     原唱  '+j['artist'] if j.get('artist') else '')
        try:
            art,self.dye,self.edge = prepare_art(j.get('artwork'))
        except (ValueError,OSError):
            art,self.dye,self.edge = prepare_art(None)
        self.has_art = art is not None
        if art is None:
            art=Image.new('RGB',(1,1))
        self.art = r.ctx.texture(art.size,3,art.tobytes(),alignment=1)
        self.art.build_mipmaps()
        self.art.repeat_x=self.art.repeat_y=False
        self.prog = r.ctx.program(vertex_shader=vertex,fragment_shader=PLATE)
        self.prog['u_res'].value = (1920,1080)
        self.prog['src'].value = 0
        self.prog['dye'].value = self.dye
        self.buf = r.ctx.buffer(reserve=96,dynamic=True)
        self.vao = r.ctx.vertex_array(self.prog,[(self.buf,'2f 2f','in_pos','in_uv')])
        self.t=0
        self.shear=0
        self.layouts=[rows(l['text']) for l in r.lines]

    def layer(self,kind,x,y,w,h,color=INK,alpha=1,angle=0,tex=None,fx=(0,0,0)):
        if alpha <= 0 or min(w,h)<=0:return
        p=self.prog
        p['fx'].value=(self.t*self.power,*fx)
        p['ink'].value=(*color,alpha)
        p['kind'].value=kind
        (tex or self.art).use(0)
        a,b=cos(angle),sin(angle)
        dx,dy=w*.5,h*.5
        def vertex(u,v):
            i,j=u*w-dx,v*h-dy
            i-=j*self.shear
            return (x+dx+i*a-j*b,y+dy+i*b+j*a,u,v)
        corners=[vertex(0,0),vertex(1,0),vertex(0,1),vertex(1,1)]
        self.buf.write(np.array([corners[k] for k in (0,1,2,2,1,3)],dtype='f4').tobytes())
        self.vao.render(moderngl.TRIANGLES)

    def box(self,x,y,w,h,color,alpha=1):
        self.r.p_sol['u_color'].value=(*color,alpha)
        self.r._quad('sol',x,y,w,h)

    def mask(self,text,role,weight,px):
        key=(text,role,weight,px)
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        kind=role+('_jp' if self.lang(text)=='ja' else '_sc')
        font=self.font(kind,px,weight)
        width=font.getlength(text)
        if kind.endswith('_jp') and any('一'<=c<='鿿' for c in text):
            missing=bytes(font.getmask(chr(0x10ffff)))
            if any(bytes(font.getmask(c))==missing for c in set(text) if '一'<=c<='鿿'):
                kind=role+'_sc'
                font=self.font(kind,px,weight)
                width=font.getlength(text)
        if width>5500:
            font=self.font(kind,max(1,px*5300/width),weight)
        l,t,b,d=font.getbbox(text)
        im=Image.new('L',(max(1,b-l+4),max(1,d-t+4)))
        ImageDraw.Draw(im).text((2-l,2-t),text,font=font,fill=255)
        im=im.crop(im.getbbox() or (0,0,1,1))
        # Transparent margin for shearing, outline and displacement.
        pad=max(3,int(im.height*.075))
        tile=Image.new('L',(im.width+pad*2,im.height+pad*2))
        tile.paste(im,(pad,pad))
        tex=self.r.ctx.texture(tile.size,1,tile.tobytes(),alignment=1)
        tex.repeat_x=tex.repeat_y=False
        tex.build_mipmaps()
        self.memory+=tile.width*tile.height
        self.cache[key]=(tex,im.width,im.height,pad)
        while self.memory>80*1024*1024 and len(self.cache)>1:
            old=self.cache.popitem(last=False)[1][0]
            self.memory-=old.width*old.height
            old.release()
        return self.cache[key]

    def text(self,s,x,y,w,h,color=INK,weight=800,role='sans',align=0,angle=0,
             alpha=1,fx=(0,0,0),narrow=1,slant=0):
        if not s.strip() or alpha<=0:return
        tex,a,b,pad=self.mask(s,role,weight,64 if h<=43 else 160 if h<=80 else 440)
        k=min(w/(a*narrow+abs(slant)*b),h/b)
        tw,th=k*a*narrow,k*b
        x+=abs(slant)*th*(.5-align)
        self.shear=slant
        self.layer(0,x+(w-tw)*align-pad*k*narrow,y+(h-th)*.5-pad*k,
                   tw+2*pad*k*narrow,th+2*pad*k,color,alpha,angle,tex,fx)
        self.shear=0

    def record(self,x,y,size,turn):
        self.layer(2,x+size*.32,y,size,size,PAPER)
        if self.has_art:
            self.layer(1,x,y,size,size,angle=turn)
        else:
            self.layer(3,x,y,size,size,INK,angle=turn,fx=(.95,.56,0))
            self.text(self.title,x+size*.05,y+.32*size,.9*size,.36*size,PAPER,900,angle=turn)

    def poster(self,t):
        self.t=t
        age=t+self.r.cover_frames*self.r.dt
        transition=min(.32,self.r.cover_frames*self.r.dt*.4)
        move=smooth((t+transition)/max(.0001,transition))
        # Sheet leaves before the first sung frame, even on zero-prelude songs.
        self.box(0,0,1920,1080,PAPER)
        self.box(0,0,1920,24,INK)
        self.text('Live Editions',52,44,555,76,INK,680,'serif',slant=.2)
        self.star(660,85,41,RED)
        self.text('EXPERIMENTAL     MUSIC     JOURNAL',719,80,580,22,INK,600)
        self.text('SIDE     /     C',1480,69,380,38,INK,700,align=1)
        self.box(52,141,1814,4,INK)
        shift=move*1550
        self.record(1030+shift,207,740,-.12+.034*sin(age*self.power))
        self.text('S O U N D     &     V I S I O N',61-shift,221,690,23,INK,600)
        self.layer(4,-90-shift,313,1170,411,RED,angle=-.36+.056*sin(age*self.power))
        self.star(876-shift,244,133,RED)
        self.text(self.title,60-shift,295,896,430,INK,820,'serif',narrow=.90,slant=.115,
                  fx=(.005*(1-smooth(age/.32))*self.power,0,0))
        self.box(54-shift,786,186+486*smooth(age/1.3),4,INK)
        self.text(self.credits,56-shift,836,907,60,INK,650)
        self.text(self.album,56-shift,925,897,39,INK,400,'serif')
        self.box(0,1010,1920,70,RED)
        self.text('S U I      /      L I V E      R E C O R D I N G',56,1033,1200,24,INK,800)
        self.text('C   /   LIVE',1500,1030,360,30,INK,800,align=1)
        if move and (not self.starts or self.starts[0]>.04):
            self.box(0,0,1920*move,1080,RED)

    def star(self,x,y,size,color):
        for k in range(6):
            a=k*pi/6+self.t*.18*self.power
            self.r.p_sol['u_color'].value=(*color,1)
            u,v=cos(a)*size/2,sin(a)*size/2
            q=[(x+i*u-j*v*.15,y+i*v+j*u*.15) for i,j in
               [(-1,-1),(1,-1),(-1,1),(-1,1),(1,-1),(1,1)]]
            self.r.vbo['sol'].write(np.array(q,dtype='f4').tobytes())
            self.r.vao['sol'].render(moderngl.TRIANGLES)

    def page(self,t):
        self.t=t
        i=bisect_right(self.starts,t+1e-8)-1
        cue=self.cues[i] if i>=0 and t<self.cues[i].stop else None
        if self.rhythm is not None:
            self.energy=self.rhythm.energy(t)
            self.pulse=self.rhythm.pulse(t)*(.32+.68*self.energy)*self.power
        # The print plate and the sung words have independent clocks. Turning a
        # page slightly early must never reveal a word before its LRC timestamp.
        page=bisect_right(self.cuts,t+1e-8)-1
        plate=self.cues[page] if cue and page>=0 else None
        mode=plate.mode if plate else 'rest'
        turn=0.
        if plate and page and self.cues[page-1].mode!=mode:
            turn=(1-smooth((t-plate.cut)/.38))*min(1.,self.power)*(.38+.62*self.energy)
        self.mode=mode
        side=1 if plate and plate.chapter%2==0 else -1
        force=plate.force if plate else .3
        age=t-cue.start if cue else 0
        span=cue.stop-cue.start if cue else 1
        life=age/span
        kick=(1-smooth(age/min(.37,.3*span)))*self.power
        if self.rhythm is not None:
            kick=kick*(.29+.56*self.energy)+.24*self.pulse
        accent={'edit':RED,'type':LIME,'poem':self.dye,'rest':RED,'color':LIME}[mode]
        paper=mode in ('edit','rest')
        fg=INK if paper else PAPER
        bg=PAPER if paper else INK
        self.box(0,0,1920,1080,bg)
        vertical=mode=='poem' and re.fullmatch(r'[一-鿿ぁ-ヿ]{2,14}', self.r.lines[i]['text'])
        if mode=='color':
            self.layer(3,0,0,1920,1080,(.14,.03,.56),fx=(.68+.29*self.energy,.27+.25*self.energy+.08*self.pulse,0))
            for n in range(3):
                self.layer(4,-330+n*91,260,2500,450+n*80,LIME,.82,
                           -.28+.32*sin(t*.7*self.power+n*.1)+.025*self.pulse)
        elif mode=='poem':
            self.layer(3,0,0,1920,1080,INK,fx=(.19,.0,0))
        if mode=='rest':
            self.record(60,203,549,-.094+.045*sin(.7*t)+.018*self.pulse)
            self.text(self.title,52,807,653,137,INK,760,"serif",slant=.11)
            self.text(self.album or self.credits,46,963,693,32,INK,500)
            self.panel=(775,142,1095,821)
        elif mode=='edit':
            self.text(f'{i+1:02}',30 if side<0 else 1440,132,445,400,RED,660,'serif',narrow=.79,slant=.14)
            self.panel=(362+side*(-95),112,1136,670)
            cx=1728 if side<0 else 172
            self.star(cx,454,158+28*self.pulse,INK)
            self.layer(4,cx-242,367,484,174,RED,angle=-.91+.11*sin(t*self.power))
            if self.has_art:
                self.layer(1,66 if side<0 else 1606,448,246,246,angle=.09*side)
        elif mode=='poem':
            self.panel=(450+side*224,135,1020,746 if vertical else 570)
            rx=39 if side>0 else 1334
            self.layer(2,rx,202,530,530,PAPER,.48)
            self.layer(4,rx-166,307,873,330,self.dye,.75,-1.04+.14*sin(t*self.power))
        else:
            for j in (-1,0,1):
                self.text(self.r.lines[i]['text'],-200+side*(life-.5)*240,98+j*220,2320,660,
                          accent,900,align=.5,angle=-.105,alpha=.88 if not j else .52,
                          fx=(0,0,-1),slant=.15)
            w=1140+force*148-65*kick
            self.panel=(960-w/2+side*62,120,w,660)
        x,y,w,h=self.panel
        # The print opens on the measured attack without moving the source timeline.
        inset=turn*45
        self.panel=x+inset,y+inset*h/w,w-2*inset,h-2*inset*h/w
        self.ink=accent
        self.r._draw_video(t)
        if mode in ('edit','rest'):
            # Printed registration mark sits over the edge of the photograph.
            px,py,pw,ph=self.panel
            self.star(px+pw-24,py+34,58+self.pulse*11,accent)
        if cue:
            line=self.r.lines[i]
            translation=self.r.trans.get(round(cue.start*1000),'')
            if vertical:
                self.column(line,cue,age,life,side,translation)
            else:
                self.lyric(line,cue,i,translation,age,life,kick)
        self.box(0,0,1920,86,bg)
        self.star(64,43,42,accent)
        label=NAMES[mode]
        if mode=='rest':
            if i<0:label='PRELUDE'
            elif i==len(self.cues)-1:label='CODA'
        self.text(label,108,28,534,32,fg,720,narrow=.89,slant=.13)
        self.text('    /    '.join(filter(None,(self.title,self.voice))),670,30,788,26,fg,650,align=.5)
        self.text(f'{i+1:03}    /    {len(self.cues):03}',1460,26,412,34,fg,800,align=1)
        self.box(45,84,1830,2,fg)
        self.box(0,1067,1920*min(1,t/max(.01,self.r.duration)),13,accent)
        if self.r.cover_frames and t<.29:
            wipe=min(.29,self.starts[0] if self.starts else .29)
            if t<wipe:self.box(1920*smooth(t/wipe),0,1920,1080,RED)

    def column(self,line,cue,age,life,side,tr):
        s=line['text']
        parts=[s] if len(s)<=6 else [s[:(len(s)+1)//2],s[(len(s)+1)//2:]]
        x=350 if side==1 else 1568
        offset=0
        words=line.get('words') or []
        timed=len(words)==len(s) and max(words)>min(words)
        step=min(185,700/max(map(len,parts)))
        for col,part in enumerate(parts):
            for j,letter in enumerate(part):
                onset=words[offset]-cue.start if timed else offset*.06*min(1,(cue.stop-cue.start)/2)
                k=1-smooth((age-onset)/.44)
                a=k*self.power
                dx,dy,fx=self.gesture(cue,life,offset/len(s),a)
                dy-=8*self.pulse*sin((offset+1)*pi/(len(s)+1))
                self.text(letter,x+(len(parts)-1-2*col)*114+dx*.5-step*.44,
                          174+col*72+step*j+dy*.55,step*.88,step*.89,PAPER,640,'serif',.5,
                          alpha=1-.52*k,fx=fx)
                offset+=1
        self.text(tr,64,972,1792,50,PAPER,500,align=.5)

    @staticmethod
    def gesture(cue,life,frac,a):
        dx=dy=split=heat=0
        if cue.gesture=='fall':dy=-a*56
        elif cue.gesture=='rise':dy=a*42
        elif cue.gesture=='join':dx=(frac-.5)*92*a
        elif cue.gesture=='split':split=a*.036
        elif cue.gesture=='heat':heat=.025*sin(life*pi)
        elif cue.gesture=='drift':dx=sin(frac*17)*14*smooth((life-.77)/.23)
        elif cue.gesture!='still':dx=a*43*sin(frac*pi)
        return dx,dy,(split,heat,0)

    def lyric(self,line,cue,i,tr,age,life,kick):
        mode=self.mode
        s=line['text']
        ink=INK if mode=='edit' else PAPER
        lines=self.layouts[i]
        base=971 if tr else 1022
        height=(234 if mode=='poem' else 292 if mode=='edit' else 347)
        if len(lines)>1:height+=34
        y=base-height
        if mode=='type' and cue.mode=='type' and age < .46 and cue.stop-cue.start>1.35 and (i%2==0 or cue.force>.85):
            impact=(1-smooth(age/.46))*min(1,self.power)
            height+=385*impact
            y-=462*impact
            self.box(0,86,1920,981,INK,min(.93,.93*impact))
        if mode=='edit':
            self.box(0,y-12,1920,1067-y,PAPER)
            self.box(44,y-12,1832,4,INK)
        elif mode=='color':
            self.box(0,y-7,1920,1074-y,INK,.72)
        else:
            self.box(0,y-10,1920,1077-y,INK,.91)
        if mode=='poem' and len(lines)==1 and len(groups(s))<=15:
            self.verse(s,line,cue,y,height,age,life,kick)
        else:
            for n,part in enumerate(lines):
                slot=height/len(lines)
                top=y+slot*n+9-min(6,4*self.pulse)
                align=(n+i//2)%2 if mode=='edit' or len(lines)>1 else .5
                if mode=='type':
                    scale=1+(.16+.2*cue.force)*kick
                    width=1740*scale
                    x=(1920-width)*.5
                    fx=(.013*kick,0,0)
                    if kick>.03:
                        self.text(part,x+64*kick,top-39*kick,width,slot-20,RED,900,
                                  align=align,fx=(0,0,-1),narrow=.81,slant=.12)
                    self.text(part,x,top,width,slot-20,LIME,900,align=align,fx=fx,narrow=.81,slant=.12)
                    if len(lines)==1 and len(part)<7:
                        self.layer(4,65,top-23,1790,slot,RED,.96,-.135+.06*sin(life*pi))
                elif mode=='color':
                    for delta,color in [(-1,(.1,.97,1)),(1,(1,.09,.39)),(0,PAPER)]:
                        dx=delta*(4+22*kick+4*sin(4*life)*self.power+3*self.pulse)
                        self.text(part,62+dx,top,1796,slot-24,color,720,align=align,slant=-.06,
                                  fx=(0,.018*sin(life*pi)*self.power,0),narrow=.89)
                else:
                    # Optical alignment alternates from the page spine to the fore edge.
                    shift=kick*44*(1-2*align)
                    self.text(part,67+shift,top+kick*9,1786,slot-24,ink,745 if mode=='edit' else 560,
                              'serif',align=align,narrow=.94,slant=.085 if mode=='edit' else 0)
        if mode!='poem':
            # Source word boundaries drive the moving rule. Plain LRC uses phrase time.
            words=line.get('words') or []
            pos=life
            if words and words[-1]>words[0]:
                j=max(0,bisect_right(words,self.t)-1)
                end=words[j+1] if j+1<len(words) else cue.stop
                pos=(j+smooth((self.t-words[j])/max(.01,end-words[j])))/len(words)
            self.box(48+1740*pos,1042,84,6,RED if mode=='edit' else LIME)
        if tr:self.text(tr,68,990,1784,44,ink,540,align=.5)

    def verse(self,s,line,cue,y,h,age,life,kick):
        parts=groups(s)
        widths=[max(.45,self.font('serif_sc',100,550).getlength(p)/100) for p in parts]
        em=min(177.,1660/sum(widths))
        x=960-sum(widths)*em/2
        words=line.get('words') or []
        timed=len(words)==len(s) and max(words)>min(words)
        pos=0
        for j,(part,width) in enumerate(zip(parts,widths)):
            frac=j/max(1,len(parts)-1)
            onset=words[pos]-cue.start if timed else frac*min(.55,(cue.stop-cue.start)*.32)
            pos+=len(part)
            settle=1-smooth((age-onset)/min(.38,(cue.stop-cue.start)*.25))
            a=settle*self.power
            dx,dy,fx=self.gesture(cue,life,frac,a)
            dy+=sin(frac*pi+life*3)*(12*self.power+6*self.pulse)
            width*=em
            self.text(part.rstrip(),x+dx,y+dy+(h-min(h,em))*.5,width*.96,min(h,em),PAPER,550,'serif',.5,
                      alpha=1-.48*settle,fx=fx)
            x+=width
