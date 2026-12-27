"""本地确认库和 LRCLIB。查询缓存与人工确认库分离，不保存演唱时间修订。"""
import json,time,threading
_gate=threading.Lock()
import sqlite3
from .cache import query_store
import re
import unicodedata
from difflib import SequenceMatcher
import requests
from .domain import parse
from .chinese import convert,simplified,artist_name,ARTISTS


def credits(item):
    result={}
    for name,key,pattern in [('发行年份','year',r'\[(?:year|date):\s*(\d{4})'),
                             ('作词','lyricist',r'(?:作词|填词|Lyrics by)\s*[:：]\s*([^\n\[]+)'),
                             ('作曲','composer',r'(?:作曲|Composed by)\s*[:：]\s*([^\n\[]+)'),
                             ('版本','version',r'[（(](Live[^)）]*|[^)）]*版|[^)）]*Remix)[)）]')]:
        hit=re.search(pattern,item.get('title','')+'\n'+item['raw'],re.I)
        value=item.get(key) or (hit[1].strip() if hit else '')
        if value:result[name]=str(value)[:100]
    return result


def save_text(library,snap):
    # Preserve the original lyric asset. Corrections are tied to this performance.
    text=[(r['id'],r['text'],r['trans']) for r in snap['rows']]
    with sqlite3.connect(library) as db:
        db.execute('CREATE TABLE IF NOT EXISTS corrections(id TEXT,origin TEXT,body TEXT,PRIMARY KEY(id,origin))')
        db.execute('INSERT OR REPLACE INTO corrections VALUES(?,?,?)',
                   (snap['id'],snap['origin'],json.dumps(dict(title=snap['title'],artist=snap['artist'],
                    version=snap['version'],raw=snap['raw'],lines=text))))


def norm(s):
    text=unicodedata.normalize('NFKC',s).casefold()
    if not re.search('[ぁ-ヿ가-힣]',text):text=convert(text)
    return re.sub(r'[\W_]+','',text)


def score(item,title,artist,version,seconds):
    def sim(a,b):
        return SequenceMatcher(None,norm(a),norm(b)).ratio()
    a=item['artist']
    name=item['title']
    s=50*sim(title,name)+25*(sim(a,artist) if artist else .65)
    if version:
        s+=13 if norm(version) in norm(name+item['album']) else -8
    elif re.search(r'\blive\b|伴奏|翻唱|remix',name,re.I):
        s-=7
    if item['timed']:
        s+=15
    if item['duration'] and seconds:
        s+=max(0,4-abs(item['duration']-seconds)/8)
    return s+5*int(item.get('confirmed',False))


def language(text):
    if re.search('[ぁ-ヿ]',text):return '日'
    if re.search('[가-힣]',text):return '韩'
    if re.search('[一-鿿]',text):return '中'
    return '其他'


def rank(items,title,artist,version,seconds):
    artist=artist_name(artist)
    candidates=[]
    for src in items:
        x=simplified(src) if src.get('origin','').startswith('LRCLIB #') else src.copy()
        mapped=artist_name(x['artist'])
        if mapped!=x['artist']:
            x.setdefault('source_artist',x['artist'])
            x['artist']=mapped
        try:rows,offset=parse(x['raw'])
        except (ValueError,OverflowError):continue
        times=[r.ms for r in rows]
        valid=all(t is not None for t in times) and all(a<b for a,b in zip(times,times[1:]))
        x['timed']=valid
        x['lang']=language(''.join(r.text for r in rows))
        x['snippet']=rows[0].text[:24]
        x['score']=score(x,title,artist,version,seconds)
        if x.get('local'):x['score']+=8
        if x.get('native_simplified') and x['lang']=='中':x['score']+=1.5
        if language(title) in ('日','韩') and language(title)!=x['lang']:x['score']-=12
        if len(norm(x['artist']))<2:x['score']-=5
        if not artist and re.search(r'[(（]',x['artist']):x['score']-=1
        if seconds and x['duration'] and abs(x['duration']-seconds)>max(45,seconds*.25):
            x['score']-=4
        if norm(x['album'])==norm(title):x['score']+=3
        if not version and re.search(r'\blive\b|伴奏|翻唱|remix|off vocal',x['album'],re.I):
            x['score']-=7
        if valid:
            x['score']+=min(4,len(set(r.text for r in rows))/5)
            if x['duration'] and times[-1]>x['duration']*1000+10000:x['score']-=16
        x['usable']=valid and len(rows)>=3 and any(0<=t-offset<seconds*1000 for t in times)
        candidates.append(x)
    # Corroborate an ambiguous title across distinct releases. A self-titled
    # single alone does not establish the original artist.
    exact=[x for x in candidates if x['usable'] and norm(x['title'])==norm(title)]
    if not artist and not version and len({norm(x['artist']) for x in exact})>1:
        for x in exact:
            if not x['origin'].startswith('LRCLIB #') or x.get('confirmed'):continue
            if norm(x['album'])==norm(title):x['score']-=3
            if not x['album'] or not x['duration']:continue
            body=norm(re.sub(r'\[[^\]]*\]', '',x['raw']))[:28]
            if len(body)<14:continue
            # A shared opening across performers supports the composition,
            # not any individual performer. Cap influence of duplicate covers.
            if any(norm(o['artist'])!=norm(x['artist']) and
                   norm(re.sub(r'\[[^\]]*\]', '',o['raw'])).startswith(body) for o in exact):
                x['score']+=2
            for other in exact:
                if (other['album'] and norm(x['album'])!=norm(other['album'])
                    and norm(x['artist'])==norm(other['artist'])
                    and abs(x['duration']-other['duration'])<=5
                    and norm(re.sub(r'\[[^\]]*\]', '',other['raw'])).startswith(body)):
                    x['score']+=6
                    break
    candidates.sort(key=lambda x:(x['usable'],x['score']),reverse=True)
    unique={}
    for x in candidates:
        unique.setdefault((norm(x['artist']),norm(x['title']),x['raw']),x)
    choices=list(unique.values())
    if not choices:return [],'未找到歌词'
    top=choices[0]
    if (not top['usable'] or norm(title)!=norm(top['title']) or not norm(top['artist'])
        or (artist and norm(artist)!=norm(top['artist']))
        or (version and norm(version) not in norm(top['title']+top['album']))
        or top['score']<76):
        return choices,'请选择版本'
    def singer(x):return norm(re.split(r'[(（]',x['artist'])[0])
    rival=next((x for x in choices[1:] if x['usable'] and singer(x)!=singer(top)
                and norm(x['title'])==norm(top['title'])),None)
    if rival and top['score']-rival['score']<3 and not artist:
        return choices,'请选择版本'
    uncertain=(rival and top['score']-rival['score']<10) or abs(top['duration']-seconds)>22 or top['score']<86
    return choices,'参考' if uncertain else '自动'


def fetch(query):
    r=requests.get('https://lrclib.net/api/search',params={'q':query},
                   headers={'User-Agent':'SUI-Song-Studio/0.6'},timeout=(4,8),allow_redirects=False)
    r.raise_for_status()
    results=[]
    for hit in r.json():
        raw=hit.get('syncedLyrics') or hit.get('plainLyrics')
        if not raw or hit.get('instrumental'):continue
        results.append(dict(origin='LRCLIB #'+str(hit['id']),title=hit['trackName'] or '',
                       artist=hit.get('artistName') or '',album=hit.get('albumName') or '',
                       duration=float(hit.get('duration') or 0),raw=raw))
    return results


def search(title,artist,version,seconds,online,library,refresh=False,cancel=lambda:False):
    query=' '.join(v.strip() for v in (title,artist,version) if v.strip())
    notice=''
    with _gate,sqlite3.connect(library) as assets,query_store(library,assets) as db:
        assets.execute('CREATE TABLE IF NOT EXISTS assets(k TEXT PRIMARY KEY,body TEXT)')
        if cancel():raise InterruptedError
        found={}
        for k,v in assets.execute('select * from assets'):
            item=json.loads(v)
            if norm(title) in norm(item['title']):found[k]=item
        requested=set()
        def request(q):
            nonlocal notice
            if cancel():raise InterruptedError
            if q in requested:return
            requested.add(q)
            key=unicodedata.normalize('NFKC',q).casefold()
            try:
                row=db.execute('SELECT ts,body FROM queries WHERE k=?',(key,)).fetchone()
                hits=json.loads(row[1]) if row else []
            except (sqlite3.Error,ValueError):
                row,hits=None,[]
            if online and (refresh or not row or time.time()-row[0]>(604800 if hits else 300)):
                try:
                    hits=fetch(q)
                    try:
                        db.execute('INSERT OR REPLACE INTO queries VALUES(?,?,?)',(key,time.time(),json.dumps(hits)))
                        db.commit()
                    except sqlite3.Error:notice='歌词查询结果未能写入 F 盘'
                except (requests.RequestException,KeyError,TypeError,ValueError) as e:
                    notice='联网查询失败，保留已取得的结果 · '+type(e).__name__
            for hit in hits:found.setdefault(hit['origin'],hit)

        def state():
            return rank(list(found.values()),title,artist,version,seconds)[1]
        local,confidence=rank(list(found.values()),title,artist,version,seconds)
        trusted=local and local[0].get('confirmed') and confidence in ('自动','参考')
        if refresh or (not trusted and confidence!='自动'):
            request(query)
            if artist and state() in ('请选择版本','未找到歌词'):
                canonical=artist_name(artist)
                alias=canonical if canonical!=artist else next((k for k,v in ARTISTS.items() if v==convert(artist)),None)
                if alias:request(' '.join(v for v in (title,alias,version) if v))
            if language(title)=='中' and state() in ('请选择版本','未找到歌词'):
                alternate=convert(query,True) if convert(query)==query else convert(query)
                if alternate!=query:request(alternate)
                if artist and not version and state() in ('请选择版本','未找到歌词'):
                    request(convert(title))
                    if convert(title,True)!=convert(title):request(convert(title,True))
    return rank(list(found.values()),title,artist,version,seconds)[0],notice


def remember(library,item):
    with sqlite3.connect(library) as db:
        db.execute('CREATE TABLE IF NOT EXISTS assets(k TEXT PRIMARY KEY,body TEXT)')
        db.execute('INSERT OR REPLACE INTO assets VALUES(?,?)',(item['origin'],json.dumps(dict(item,confirmed=True))))


def read_file(path):
    data=path.read_bytes()
    for encoding in ('utf-8-sig','utf-16' if data[:2] in (b'\xff\xfe',b'\xfe\xff') else 'gb18030'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError('请将歌词另存为 UTF-8')


def read_catalog(path):
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if isinstance(data,dict):data=data.get('songs',[])
    if not isinstance(data,list):raise ValueError('需要歌曲数组')
    out=[]
    for x in data:
        if not isinstance(x,dict):continue
        title=str(x.get('song_name') or x.get('title') or '').strip()
        if title:
            out.append((title,str(x.get('artist') or ''),str(x.get('date_list') or ''),
                        str(x.get('song_translated_name') or ''),str(x.get('version') or '')))
    if not out:raise ValueError('没有可识别的 song_name 或 title 字段')
    return out


def import_library(folder,library):
    """Read only universal lyric assets, never performance overrides or artwork."""
    pending=[]
    for path in folder.glob('_lrc_*.json'):
        try:
            if path.stat().st_size>2_000_000 or path.is_symlink():continue
            data=json.loads(path.read_text(encoding='utf-8-sig'))
            info=data['info']
            title=path.stem[5:]
            artist=info.get('artist') or ''
            source=info.get('lyrics_source','')
            if source.startswith('lrclib:'):
                artist=source.split(':',1)[1].strip()
            if not all(isinstance(x,str) and x for x in (artist,title,data.get('lrc'))):continue
            if not isinstance(info.get('album') or '',str):continue
            if info.get('warn_artist_mismatch') and artist!=info.get('artist_checked_hint'):continue
            rows,_=parse(data['lrc'])
            if len(rows)<3 or any(r.ms is None for r in rows):continue
            if any(a.ms>=b.ms for a,b in zip(rows,rows[1:])):continue
            key='本地库 · '+title+' / '+artist
            item=simplified(dict(origin=key,title=title,artist=artist,raw=data['lrc'],
                     **{k:info[k] for k in ('year','lyricist','composer','version') if info.get(k)},
                     album=info.get('album') or '',duration=(info.get('netease_duration_ms') or 0)/1000,
                     local=True,timed=True))
            pending.append((key,json.dumps(item)))
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
    with sqlite3.connect(library) as db:
        db.execute('CREATE TABLE IF NOT EXISTS assets(k TEXT PRIMARY KEY,body TEXT)')
        db.executemany('INSERT INTO assets VALUES(?,?) ON CONFLICT(k) DO UPDATE SET body=excluded.body '
                       "WHERE NOT COALESCE(json_extract(assets.body,'$.confirmed'),0)",pending)
    return len(pending)
