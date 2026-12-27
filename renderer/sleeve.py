"""Style B — a moving record sleeve. Geometry uses the shared 1920 x 1080 grid."""
from PIL import Image, ImageOps
import moderngl
from hashlib import sha256
if __package__:
    from .credits import album_title
else:
    from credits import album_title

PAPER = (.967, .952, .905)
BLACK = (.067, .067, .078)
WHITE = (.99, .978, .946)
VIDEO = (72, 68, 910, 704)

BACKGROUND = """
#version 330
in vec2 v_uv;
out vec4 f_color;
uniform vec3 dye, edge;
uniform float clock_s, opacity;
void main(){
    vec2 p = v_uv;
    vec2 u = p - vec2(.26+.09*sin(clock_s*.24), .47+.12*cos(clock_s*.18));
    float l = exp(-2.5*dot(u,u));
    float k = smoothstep(.1,1.23,p.x*.82+p.y*.55+.07*sin(4.*p.x+clock_s*.23));
    vec3 ink = vec3(.049,.044,.071);
    vec3 c = mix(ink,dye,.54*l);
    c = mix(c,edge,.33*k*k);
    c *= 1.-.41*smoothstep(.48,.68,p.x)*(1.-smoothstep(.25,.66,abs(p.y-.45)));
    float grain=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
    f_color=vec4(c+(grain-.5)*.016,opacity);
}
"""

# The record is analytic. Groove contrast fades below the pixel grid.
ART = """
#version 330
in vec2 v_uv;
out vec4 f_color;
uniform sampler2D u_tex;
uniform float u_alpha, spin;
uniform int mode;
uniform vec3 dye;
void main(){
    vec2 p=2.*v_uv-1.;
    float r=length(p);
    float a=atan(p.y,p.x);
    if(mode==0){
        f_color=vec4(texture(u_tex,v_uv).rgb,u_alpha);
    }else if(mode==1){
        float light=pow(abs(cos(a+.57+.08*sin(spin))),12.);
        float track=smoothstep(.25,.27,r)*(1.-smoothstep(.95,.98,r));
        float groove=.5+.5*cos(r*672.);
        float band=pow(.5+.5*cos(r*41.),24.);
        vec3 disc=vec3(.057,.054,.067)+(.15+.10*dye)*light;
        disc+=track*(groove*.045+band*.048)*(1.-smoothstep(.004,.01,fwidth(r)));
        disc+=.12*smoothstep(.987,.994,r);
        if(r<.30)disc=mix(dye,vec3(.98,.93,.85),.18+.15*cos(a-spin));
        if(r<.034)disc=vec3(.055);
        f_color=vec4(disc,u_alpha*(1.-smoothstep(.995,1.,r)));
    }else{
        // Original typographic sleeve for songs without supplied album artwork.
        vec2 q=p-vec2(.56,-.43);
        float d=length(vec2(q.x*.72,q.y));
        float ribbon=smoothstep(.44,.46,d)*(1.-smoothstep(.89,.90,d));
        vec3 base=mix(vec3(.071,.042,.11),dye,.52*(1.-v_uv.y));
        float lines=.5+.5*sin(d*174.-q.y*9.);
        vec3 c=mix(base,mix(dye,vec3(1.,.89,.64),.33+.52*lines),ribbon);
        f_color=vec4(c,u_alpha);
    }
}
"""


def prepare_art(path):
    """Decode once per scene, never sample the output framebuffer for colors."""
    if not path:
        return None, (.92,.34,.21), (.34,.24,.66)
    with Image.open(path) as src:
        if src.width*src.height > 32000000:
            raise ValueError('专辑封面超过 3200 万像素，请使用较小的图片')
        src.thumbnail((1600,1600),Image.Resampling.LANCZOS)
        im=ImageOps.exif_transpose(src).convert('RGB')
    im=ImageOps.fit(im,(min(im.size),)*2,method=Image.Resampling.LANCZOS)
    swatches=im.resize((48,48)).quantize(7).convert('RGB').getcolors()
    def score(pair):
        n,c=pair
        return n**.33*(max(c)-min(c)+12)*max(c)**.5
    def tone(c):
        return tuple((v+30)/(max(c)+46) for v in c)
    first=max(swatches,key=score)[1]
    second=max(swatches,key=lambda z:sum((a-b)**2 for a,b in zip(first,z[1]))*z[0]**.2)[1]
    return im,tone(first),tone(second)


def smooth(v):
    v=min(1.,max(0.,v))
    return v*v*(3-2*v)


class Sleeve:
    def __init__(self,r,title_mask,language):
        self.r=r
        j=r.job
        im,self.dye,self.edge=prepare_art(j.get('artwork'))
        self.has_art=im is not None
        if im is None:
            im=Image.new('RGB',(1,1))
            # Stable print colors for different works, including offline projects.
            inks=[(.92,.34,.21),(.16,.54,.75),(.68,.24,.51),(.07,.55,.47)]
            seed=sha256((j.get('title') or '').encode('utf8')).digest()[0]
            self.dye=inks[seed%len(inks)]
        self.art=r.ctx.texture(im.size,3,im.tobytes(),alignment=1)
        self.art.build_mipmaps()
        self.art.filter=(moderngl.LINEAR_MIPMAP_LINEAR,moderngl.LINEAR)
        self.art.repeat_x=self.art.repeat_y=False
        self.accent=tuple(.58+.42*v for v in self.dye)
        self.title=None
        if title_mask:
            mask=title_mask[0]
            self.title=dict(tex=r._upload(mask),w=mask.width/2,h=mask.height/2)
        def label(text,size,weight=500):
            if not text:return None
            kind='sans_jp' if language(text)=='ja' else 'sans_sc'
            return r._label_b(text,kind,size,weight)
        self.session=label('L I V E    S E S S I O N',17,650)
        self.singer=label(j.get('vocal'),25,650)
        self.artist=label('原唱   '+j['artist'],23) if j.get('artist') else None
        album=album_title(j.get('album'))
        self.album=label(album,23)
        self.album_tag=label('专 辑',17,500) if self.album else None
        self.album_name=label(album,26,600) if self.album else None
        self.total=label(r._fmt_dur(r.duration),19,550)
        self.clock=None
        self.second=None

    def text(self,s,x,y,limit,color,alpha=1.,factor=1.,height=1000):
        if not s or alpha<=0:return
        width=s.get('ink_r',s['w'])-s.get('ink_l',0)
        k=min(factor,limit/max(1,width),height/s['h'])
        self.r._draw_tex(s,x-s.get('ink_l',0)*k,y-s.get('base',0)*k,
                         s['w']*k,s['h']*k,(*color,alpha),tint=-1)

    def rect(self,x,y,w,h,color,alpha=1.):
        self.r.p_sol['u_color'].value=(*color,alpha)
        self.r._quad('sol',x,y,w,h)

    def background(self,t,alpha=1.):
        p=self.r.p_bg
        for k,v in [('clock_s',t),('dye',self.dye),('edge',self.edge),('opacity',alpha)]:
            p[k].value=v
        self.r._quad('bg',0,0,1920,1080)

    def disc(self,x,y,size,pull,t):
        r=self.r
        p=r.p_img
        p['dye'].value=self.dye
        p['spin'].value=t*1.8
        p['mode'].value=1
        r._draw_img(self.art,x+size*pull,y+size*.014,size*.972,size*.972,1.)
        p['mode'].value=0 if self.has_art else 2
        self.rect(x+size*.012,y+size*.016,size,size,BLACK,.24)
        r._draw_img(self.art,x,y,size,size,1.)
        if not self.has_art:
            self.text(self.title,x+.064*size,y+.778*size,.86*size,WHITE,
                      factor=size/470,height=.11*size)
            self.text(self.singer,x+.07*size,y+.94*size,.78*size,WHITE,.86,size/960)

    def opening(self,t,move=0.):
        # At t=0 the exact same album continues moving over the first live frame.
        a=1.-smooth(move*2.7)
        self.background(t,1.-smooth((move-.33)/.67))
        u=smooth((t+self.r.cover_sec)/max(.001,self.r.cover_sec))
        x=118+14*u
        y=171-9*u
        size=738+18*u
        remain=1.-move
        self.disc(x*remain+742*move,y*remain+808*move,size*remain+174*move,
                  (.14+.22*u)*remain+.29*move,t)
        x=1210-30*u+42*move
        self.rect(x,264,600,1,WHITE,.48*a)
        self.text(self.session,x,239,360,self.accent,a,1.16)
        self.text(self.title,x,373+18*(1-u),630,WHITE,a,1.76,225)
        self.text(self.singer,x,672,605,WHITE,a,1.68)
        self.text(self.artist,x,751,610,WHITE,.88*a,1.27)
        self.text(self.album,x-10,802,610,WHITE,.74*a,1.18)

    def body(self,t):
        self.background(t)
        self.rect(52,48,950,984,PAPER)

    def footer(self,t):
        r=self.r
        self.text(self.title,95,802,608,BLACK,1.,1.12,116)
        # Pair the album with the sleeve and keep the performance credits under the title.
        self.text(self.singer,96,958,300,BLACK,1.,1.16)
        self.text(self.artist,96,998,300,BLACK,.73,.96)
        if self.album_name:
            for label,y,opacity in [(self.album_tag,954,.60),(self.album_name,995,.95)]:
                width=min(292,label['ink_r']-label['ink_l'])
                self.text(label,712-width,y,292,BLACK,opacity)
        self.text(self.session,1102,96,380,self.accent)
        if self.singer:
            span=min(320,self.singer['ink_r']-self.singer['ink_l'])
            self.text(self.singer,1824-span,96,320,WHITE,.88)
        self.rect(1102,121,722,1,WHITE,.26)
        pos=max(0,t-r.head_pad)
        total=max(.001,r.duration-r.head_pad)
        second=r._fmt_dur(pos)
        if self.second!=second:
            if self.clock:self.clock['tex'].release()
            self.second=second
            self.clock=r._label_b(second,'sans_sc',19,550)
        self.rect(1102,932,722,3,WHITE,.22)
        self.rect(1102,932,722*min(1.,pos/total),3,self.accent)
        self.text(self.clock,1102,980,160,WHITE)
        self.text(self.total,1824-self.total['ink_r']+self.total['ink_l'],980,160,WHITE,.68)
        if r.cover_frames and t<.8:
            self.opening(t,smooth(t/.8))
        else:
            self.disc(742,808,174,.29,t)
