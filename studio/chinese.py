"""Chinese script variants via Windows NLS, without touching manually imported lyrics."""
import ctypes
import os
import re
from functools import lru_cache


@lru_cache(maxsize=2048)
def convert(text,traditional=False):
    if not re.search('[一-鿿]',text):return text
    if os.name!='nt':
        try:
            from opencc import OpenCC
        except ImportError:return text
        return OpenCC('s2t' if traditional else 't2s').convert(text)
    api=ctypes.windll.kernel32.LCMapStringEx
    flags=0x04000000 if traditional else 0x02000000
    n=api('zh-CN',flags,text,-1,None,0,None,None,0)
    if not n:return text
    buf=ctypes.create_unicode_buffer(n)
    return buf.value if api('zh-CN',flags,text,-1,buf,n,None,None,0) else text


def simplified(item):
    # Classify the original body, never transliterate kana or Japanese titles.
    x=item.copy()
    raw=x['raw']
    if re.search('[ぁ-ヿ가-힣]',raw+x['title']):return x
    if not re.search('[一-鿿]',raw):return x
    x.setdefault('native_simplified',convert(raw)==raw)
    for key in ('title','artist','album','raw'):
        # NLS maps 麼 to 麽. Normalize common particles for mainland lyrics.
        x[key]=re.sub(r'([什怎多那这要为干凭])麽',r'\1么',convert(x[key]))
    return x

# Exact artist credits only. Never transliterate arbitrary names, song titles or lyrics.
ARTISTS={
    'Amber Kuo':'郭采洁','Jolin Tsai':'蔡依林','Jay Chou':'周杰伦','JJ Lin':'林俊杰',
    'Eason Chan':'陈奕迅','Stefanie Sun':'孙燕姿','Faye Wong':'王菲','G.E.M.':'邓紫棋',
    'Hebe Tien':'田馥甄','Fish Leong':'梁静茹','A-Lin':'黄丽玲','Elva Hsiao':'萧亚轩',
    'Cyndi Wang':'王心凌','Rainie Yang':'杨丞琳','Angela Chang':'张韶涵','A-Mei':'张惠妹',
    'Rene Liu':'刘若英','Tanya Chua':'蔡健雅','Karen Mok':'莫文蔚','Joey Yung':'容祖儿',
    'Jacky Cheung':'张学友','Leslie Cheung':'张国荣','Teresa Teng':'邓丽君',
    'David Tao':'陶喆','Leehom Wang':'王力宏','Khalil Fong':'方大同','Yoga Lin':'林宥嘉',
    'Hacken Lee':'李克勤','Richie Jen':'任贤齐','Mayday':'五月天','Jolin 蔡依林':'蔡依林',
    'Zhou Shen':'周深','Charlie Zhou':'周深','Jane Zhang':'张靓颖','Yisa Yu':'郁可唯',
    'Della Ding':'丁当','Lala Hsu':'徐佳莹','Joker Xue':'薛之谦','Eric Chou':'周兴哲',
    'Ariel Lin':'林依晨','Penny Tai':'戴佩妮','Sandy Lam':'林忆莲','Wakin Chau':'周华健',
    'G.E.M. 鄧紫棋':'邓紫棋','G.E.M.邓紫棋':'邓紫棋','Amber Kuo 郭采潔':'郭采洁'
}


def _key(text):
    import unicodedata
    return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())


_NAMES={_key(k):v for k,v in ARTISTS.items()}


def artist_name(name):
    pieces=re.split(r'(\s*(?:、|,|，|&|/|\bfeat\.\s+)\s*)',name,flags=re.I)
    for i in range(0,len(pieces),2):
        part=pieces[i]
        translated=_NAMES.get(_key(part))
        if not translated and convert(part) in ARTISTS.values():translated=convert(part)
        if not translated:
            pair=re.fullmatch(r'(.+?)\s*[(（]([^()（）]+)[)）]',part)
            if pair:
                a,b=pair.groups()
                if _NAMES.get(_key(a))==convert(b):translated=convert(b)
                elif _NAMES.get(_key(b))==convert(a):translated=convert(a)
        pieces[i]=translated or part
    return ''.join(pieces)
