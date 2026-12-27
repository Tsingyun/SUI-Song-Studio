"""Read-only public endpoint smoke test. Never log lyric bodies or credentials."""
import requests, re, json, concurrent.futures
from pathlib import Path

def query(provider):
    root = Path(__file__).resolve().parents[1]/"scratch"
    root.mkdir(exist_ok=True)
    data = {"source":provider}
    def get(url, params, method="GET"):
        r=requests.request(method,url,params=params if method=="GET" else None,
             data=params if method=="POST" else None,timeout=10,
             headers={"User-Agent":"SUISongStudioResearch/0.1"})
        data.setdefault("status",[]).append(r.status_code)
        r.raise_for_status()
        return r.json()
    try:
        if provider=="QQ":
            o=get("https://c.y.qq.com/lyric/fcgi-bin/fcg_query_lyric_new.fcg",
                dict(songmid="0039MnYb0qxYhV",format="json",nobase64=1))
            data["code"]=o.get("code")
            l=o.get("lyric","")
        elif provider.startswith("163"):
            path="cloudsearch/pc" if provider=="163post" else "search/get/web"
            o=get("https://music.163.com/api/"+path,dict(s="晴天 周杰伦",type=1,limit=5,offset=0),
                  "POST" if provider=="163post" else "GET")
            data["code"]=o.get("code")
            songs=o.get("result",{}).get("songs",[])
            key=songs[0]["id"] if songs else 186016
            data.update(count=len(songs),id=key)
            l=get("https://music.163.com/api/song/lyric",dict(id=key,lv=-1,tv=-1,kv=-1)).get("lrc",{}).get("lyric","")
        else:
            items=get("https://lrclib.net/api/search",dict(q=provider))
            data["count"]=len(items)
            hit=next((x for x in items if x.get("syncedLyrics")),None)
            if not hit: return data
            data.update(id=hit["id"],artist=hit["artistName"],title=hit["trackName"])
            l=hit["syncedLyrics"]
            # Only retain anonymous timing stamps for a synthetic preview.
            ts=re.findall(r"\[\d+:\d+\.\d+\]",l)
            if ts: (root/(provider+".json")).write_text(json.dumps(ts))
        data["stamps"]=len(re.findall(r"\[\d+:\d+(?:\.\d+)?\]",l))
    except Exception as e:
        data["error"]=type(e).__name__
    return data

if __name__=="__main__":
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for row in pool.map(query,["晴天 周杰伦","夜に駆ける","Coldplay Yellow","163get","163post","QQ"]):
            print(row,flush=True)
