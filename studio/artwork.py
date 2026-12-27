"""Original release lookup. Never send media, lyrics, or project paths."""
import hashlib
import io
import json
import re
import threading
import time
from urllib.parse import urljoin,urlsplit
import requests
from .cache import folder,atomic
from .chinese import artist_name,convert
from .lyrics import norm
from renderer.sleeve import prepare_art

_gate=threading.Lock()
_agent={'User-Agent':'SUI-Song-Studio/0.8 (desktop album lookup)'}
_special=re.compile(r'\blive\b|现场|演唱会|remix|伴奏|翻唱|karaoke|精选|合集|best of|tribute|deluxe|remaster',re.I)
_last_mb=0.


def possible(title,artist,album,version,name,people,record):
    if not name or not record or not norm(title) or norm(title)!=norm(name):return False
    if norm(artist_name(artist)) not in {norm(artist_name(a)) for a in people if a}:return False
    if album and norm(album)!=norm(record):return False
    text=convert(name+' '+record)
    if version and norm(version) not in norm(text):return False
    return not _special.search(text) or bool(_special.search(convert(title+' '+album+' '+version)))


def cloud(title,artist,album,version):
    r=requests.post('https://music.163.com/api/cloudsearch/pc',
                    data={'s':title+' '+artist,'type':1,'limit':25},
                    headers={**_agent,'Referer':'https://music.163.com/'},
                    timeout=(3,5),allow_redirects=False)
    r.raise_for_status()
    for song in (r.json().get('result') or {}).get('songs') or []:
        al=song.get('al') or {}
        people=[p.get('name') for p in song.get('ar') or []]
        if not possible(title,artist,album,version,song.get('name'),people,al.get('name')):continue
        url=al.get('picUrl') or ''
        if url:yield al['name'],url.replace('http://','https://',1)


def archive(title,artist,album,version):
    global _last_mb
    def quote(text):
        return '"'+re.sub(r'["\\]',' ',text)+'"'
    query='recording:'+quote(title)+' AND artist:'+quote(artist)
    time.sleep(max(0.,1.1-(time.monotonic()-_last_mb)))
    _last_mb=time.monotonic()
    r=requests.get('https://musicbrainz.org/ws/2/recording/',headers=_agent,
                   params={'query':query,'fmt':'json','limit':20},timeout=(3,6),allow_redirects=False)
    r.raise_for_status()
    releases=[]
    for song in r.json().get('recordings',[]):
        people=[a.get('artist',{}).get('name') for a in song.get('artist-credit',[])]
        for rec in song.get('releases',[]):
            group=rec.get('release-group') or {}
            if rec.get('status')!='Official' or group.get('secondary-types'):continue
            if not possible(title,artist,album,version,song.get('title'),people,rec.get('title')):continue
            if not re.fullmatch('[a-f0-9-]{36}',rec.get('id','')):continue
            releases.append((rec.get('date') or '9999',rec['title'],rec['id']))
    for _,name,uid in sorted(releases):
        yield name,'https://coverartarchive.org/release/'+uid+'/front'


def download(url,cancel):
    for _ in range(5):
        if cancel():raise InterruptedError
        parts=urlsplit(url)
        host=parts.hostname or ''
        if parts.scheme!='https' or not (host in ('coverartarchive.org','archive.org') or
               host.endswith(('.music.126.net','.archive.org'))):raise ValueError('封面来源无效')
        with requests.get(url,headers=_agent,timeout=(3,6),stream=True,allow_redirects=False) as r:
            if r.is_redirect:
                url=urljoin(url,r.headers['Location'])
                continue
            r.raise_for_status()
            buf=io.BytesIO()
            for data in r.iter_content(65536):
                if cancel():raise InterruptedError
                if buf.tell()+len(data)>16*1024*1024:raise ValueError('封面过大')
                buf.write(data)
            image,_,_=prepare_art(buf)
            out=io.BytesIO()
            image.save(out,format='PNG')
            return image.width,out.getvalue()
    raise ValueError('封面跳转过多')


def attach(project,png,album):
    key=hashlib.sha256(png).hexdigest()
    dest=project/'art'
    dest.mkdir(exist_ok=True)
    path=dest/(key+'.png')
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=key:atomic(path,png)
    return key,album


def fetch(home,project,identity,online,cancel,refresh=False):
    title,artist,album,version=identity
    # Preserve punctuation, e.g. 'A+B' and 'AB', across otherwise similar titles.
    token=hashlib.sha256(json.dumps([x.strip().casefold() for x in identity]).encode()).hexdigest()
    with _gate:
        if cancel():raise InterruptedError
        root=folder(home,'art')
        meta=root/(token+'.json') if root else None
        picture=root/(token+'.png') if root else None
        if root and not refresh:
            try:
                record=json.loads(meta.read_text('utf8'))
                if record.get('missing'):
                    if time.time()-record['ts']<3600:return None
                else:
                    payload=picture.read_bytes()
                    if hashlib.sha256(payload).hexdigest()==record['hash']:
                        return attach(project,payload,record['album'])
            except (OSError,ValueError,KeyError,TypeError,AttributeError):pass
        if not online:return None
        best=None
        failed=False
        for provider in (cloud,archive):
            if cancel():raise InterruptedError
            try:
                candidates=list(dict.fromkeys(provider(title,artist,album,version)))
                if not album and provider is cloud and len({norm(a) for a,_ in candidates})>1:continue
                if not album and provider is archive and candidates:
                    candidates=[pair for pair in candidates if norm(pair[0])==norm(candidates[0][0])]
                for name,url in candidates[:2]:
                    try:
                        width,payload=download(url,cancel)
                    except InterruptedError:raise
                    except (OSError,ValueError,requests.RequestException):
                        failed=True
                        continue
                    if width>=400 and (not best or width>best[0]):
                        best=width,payload,name
                    if best and best[0]>=1200:break
            except InterruptedError:raise
            except (OSError,ValueError,TypeError,KeyError,AttributeError,requests.RequestException):
                failed=True
            if best and best[0]>=1200:break
        if cancel():raise InterruptedError
        result=attach(project,best[1],best[2]) if best else None
        if root:
            try:
                if result:
                    atomic(picture,best[1])
                    atomic(meta,json.dumps(dict(hash=result[0],album=result[1])).encode())
                elif not failed:
                    atomic(meta,json.dumps(dict(missing=True,ts=time.time())).encode())
            except OSError:pass
        return result
