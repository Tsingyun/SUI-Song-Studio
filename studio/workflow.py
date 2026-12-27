"""Task-driven desktop flow. Bind replies to a performance and its input revision."""
from pathlib import Path
import hashlib,json,re
from renderer.credits import album_title

def query_text(s):
    title='' if s.title=='未命名' else s.title
    return title+(' - '+s.artist if s.artist and s.artist!=s.automatic_artist else '')

def split_query(text):
    parts=re.split(r'\s+[-—–－]\s+',text.strip(),maxsplit=1)
    return parts[0],parts[1] if len(parts)>1 else ''

def fingerprint(s):
    data=json.dumps([[r.ms,r.text,r.trans,r.words] for r in s.rows],ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()

def new_clip(a,b,note):
    return Song(int(a),int(b),title='',detected=[int(a),int(b)],detection_note=note)

def overlaps(region,a,b):
    x,y=region
    return min(y,b)-max(x,a) >= .5*min(y-x,b-a)

from PySide6.QtCore import QTimer
from . import delivery
from . import lyrics
from .domain import Song,stamp,uid


class Workflow:
    def populate(self,replace_empty=False):
        if len(self.songs)!=1 or not self.song:return
        if not self.song.provisional and not (replace_empty and not self.song.title and not self.song.rows
                and not self.song.detected and not self.song.tracking and self.song.start==0
                and self.song.end==self.wave.length):return
        songs=[new_clip(a,b,note) for a,b,note in self.wave.suggestions if b-a>=500]
        if not songs:
            songs=[Song(0,self.wave.length,title='')]
            self.message('未找到明确演唱区间，已选全场。可拖动两端或查找遗漏片段。')
        self.db.save(songs)
        self.songs=songs
        self.relist(0)
        self.fields['title'].setFocus()

    def integrate(self,spans,final=False):
        # Keep the selected editor, playback and all manual edits intact.
        clean=[[int(a),min(int(b),self.wave.length),note] for a,b,note in spans
               if min(b,self.wave.length)-a>=500]
        self.wave.suggestions=clean if final else self.wave.suggestions+clean
        self.wave.update()
        if self.song and self.song.provisional:
            if clean or final:self.populate()
            return
        added=[]
        for a,b,note in clean:
            if any(overlaps(region,a,b) for region in self.dismissed):continue
            if any(overlaps(s.detected or [s.start,s.end],a,b) or overlaps([s.start,s.end],a,b)
                   for s in self.songs+added):continue
            added.append(new_clip(a,b,note))
        if not added:return
        self.db.save(self.songs+added)
        for s in added:
            self.songs.append(s)
            self.list.addItem(self.card(s,len(self.songs)))
        self.overview()

    def restore_bounds(self):
        s=self.song
        if not s or not s.detected:return self.message('此片段没有检测记录')
        self.bounds(*s.detected)
        self.wave.fit()
        self.seek(s.start)

    def card(self,s,n):
        title=s.title or ('正在检测…' if s.provisional else '待输入歌名')
        name=title+(' · '+s.artist if s.artist else '')
        status=s.status(self.meta['length'])
        if self.delivered(s):status='已导出'
        elif s.ready(self.meta['length']):status='请试听 · 可导出' if s.match=='参考' else '歌词已载入 · 可导出'
        elif status=='等待歌名':status='已检测 · 请试听' if s.detected else '请核对片段'
        return f"{n:02}   {name}\n{stamp(s.start)[:-4]} – {stamp(s.end)[:-4]}   {stamp(s.end-s.start)[:-4]}\n{status}"

    def delivered(self,s):
        return any(data==s.data() for data in self.completed.get((s.id,self.tracks.currentIndex()),[]))

    def overview(self):
        length=self.meta['length']
        total=len(self.songs)
        done=sum(self.delivered(s) for s in self.songs)
        failed=sum(s.match in ('查询失败','未找到歌词') for s in self.songs)
        check=sum((s.match=='参考' or not s.ready(length)) and not self.delivered(s)
                  and s.match not in ('查询失败','未找到歌词','匹配中') and not s.provisional for s in self.songs)
        self.count.setText(str(total))
        self.stats.setText(f'{total} 首   已导出 {done}   待检查 {check}   匹配失败 {failed}')
        self.stats.setToolTip('导出目录  '+str(self.output()))
        waiting=self.waiting_cover(self.song)
        ok=bool(self.song and self.song.ready(length) and self.db.get('sha') and not self.loading and not waiting)
        self.export_button.setEnabled(ok)
        self.export_button.setToolTip('正在获取专辑封面' if waiting else '导出当前歌曲   Ctrl+E' if ok else '请先完成检测、填写歌名并核对歌词时间轴')

    def describe(self):
        s=self.song
        if not s:return
        self.range_summary.setText(f'{stamp(s.start)}   –   {stamp(s.end)}')
        self.clip_title.setText(s.title[:32] or '片段 '+str(self.list.currentRow()+1).zfill(2))
        self.overview()
        self.restore_cut.setVisible(bool(s.detected and s.detected!=[s.start,s.end]))
        self.match_label.setText(('原唱  '+s.artist if s.artist else s.status(self.meta['length'])))
        self.match_label.setToolTip(s.artist+'   '+album_title(s.album))
        hints={'参考':'已采用最接近的版本，请试听核对',
               '请选择版本':'有多个版本或时间轴不可靠，请选择',
               '待换版':'已保留原歌词和修订，选择版本后替换',
               '未找到歌词':'检查歌名、补充原唱或导入 LRC',
               '查询失败':'网络不可用，请重试或导入 LRC',
               '匹配中':'正在查找带时间轴的歌词…'}
        hint=hints.get(s.match,'')
        if s.rows and s.status(self.meta['length'])=='请检查时间轴':hint='请检查未定时、逆序或片段外的歌词'
        self.summary.setText(hint or ('专辑  '+album_title(s.album) if s.album else ''))
        self.summary.setToolTip('\n'.join([album_title(s.album),s.vocal,*[f'{k}  {v}' for k,v in s.credits.items()]]))
        self.summary.setVisible(bool(hint or s.album))
        self.lyric_tools.setVisible(bool(s.rows))
        self.table.setVisible(bool(s.rows))
        self.space.setVisible(not s.rows)
        self.lyric_info.setVisible(bool(s.rows))
        self.empty_lyrics.setVisible(not s.rows and s.match not in ('匹配中','请选择版本'))
        self.alternatives.setVisible(bool(s.rows or self.options.get(s.id) or s.match=='请选择版本'))
        self.alternatives.setText('查看其他版本' if s.rows else '查看候选')
        self.versions.hide()
        if s.match in ('请选择版本','待换版') and self.options.get(s.id):self.show_versions()

    def network_changed(self,on):
        marker=self.home/'offline'
        if on:marker.unlink(missing_ok=True)
        else:marker.touch()
        self.requests.clear()
        self.cover_requests.clear()
        self.cover_seen.clear()
        if self.song:self.overview()
        for task in self.songs:
            if task.match=='匹配中' or (task is self.song and task.title and not task.rows):
                self.schedule(task)
            elif task is self.song:self.auto_cover(task)

    def commit_fields(self):
        s=self.song
        if not s or s.provisional:return
        title,artist=split_query(self.fields['title'].text())
        if query_text(s)==self.fields['title'].text().strip():return
        self.cover_requests.pop(s.id,None)
        s.title,s.artist,s.automatic_artist=title,artist,''
        if s.match=='手动':self.requests.pop(s.id,None)
        if s.rows and s.match=='手动':
            self.save(False)
            return
        if s.rows and s.matched_key and [title,artist,s.version]==s.matched_key[:3]:
            self.requests.pop(s.id,None)
            s.match=s.matched_key[3]
            s.artist=s.automatic_artist=s.matched_key[4]
            self.save(False)
            return
        self.schedule(s)

    def schedule(self,s,manual=False,show=False):
        token=self.requests[s.id]=uid()
        self.options.pop(s.id,None)
        if manual or show:self.message('正在查找版本 · '+s.title)
        if not show:
            if s.rows and manual and s.match in ('自动','参考','已选','手动'):
                show=True
            else:
                s.match='匹配中' if s.title and s.title!='未命名' else ''
            if s is self.song:self.save(False)
            else:self.persist_task(s)
            if not s.match:return
        def run():
            if self.requests.get(s.id)!=token or not any(x is s for x in self.songs):return
            self.lookup(s,token,manual,show)
        QTimer.singleShot(0 if manual or show else 780,run)

    def search(self):
        if not self.song or not self.song.title:return self.message('请先输入歌名')
        self.schedule(self.song,True)

    def lookup(self,s,token,manual,show):
        args=(s.title,s.artist if s.artist!=s.automatic_artist else '',s.version,(s.end-s.start)/1000)
        online=self.online.isChecked()
        original=s.match
        library=self.home/'assets.sqlite'
        def query(t):
            if t.isInterruptionRequested():raise InterruptedError
            items,notice=lyrics.search(*args,online,library,manual,cancel=lambda:t.isInterruptionRequested() or self.requests.get(s.id)!=token)
            options,state=lyrics.rank(items,*args)
            return options,state,notice
        def finish(result):
            if (self.requests.get(s.id)!=token or not any(x is s for x in self.songs)
                or s.match!=original):return
            choices,state,notice=result
            self.options[s.id]=choices
            if show:
                if self.song is s:
                    if choices:self.show_versions()
                    else:self.message(notice or '暂无其他版本，可重新查询或导入歌词')
                return
            if not choices:
                s.match='查询失败' if notice else '未找到歌词'
            elif s.rows and (not s.matched_rows or not s.matched_key or fingerprint(s)!=s.matched_rows
                             or s.shift or s.rate!=1000000 or s.matched_key[3]=='已选'):
                s.match='待换版'
            elif state=='请选择版本':s.match=state
            else:self.adopt(s,choices[0],state)
            self.persist_task(s)
            if s.match in ('自动','参考'):self.auto_cover(s)
            if self.song is s:
                if notice:self.message(notice)
        self.background(query,finish,lambda e:finish(([],'查询失败',e)))

    def persist_task(self,s):
        if self.song is s:
            self.fields['title'].setText(query_text(s))
            self.message(s.status(self.meta['length'])+' · '+s.title)
            self.save()
        else:
            self.db.save(self.songs)
            i=next(i for i,x in enumerate(self.songs) if x is s)
            self.list.item(i).setText(self.card(s,i+1))
            self.overview()

    def adopt(self,s,x,state):
        if s.matched_key and (s.matched_key[0],s.matched_key[4],s.album)!=(x['title'],x['artist'],x['album']):
            s.artwork=''
            s.artwork_disabled=False
        s.matched_key=[x['title'],s.artist if s.artist!=s.automatic_artist else '',s.version,state,x['artist']]
        s.load(x['raw'],x['origin'])
        s.credits=lyrics.credits(x)
        s.matched_rows=fingerprint(s)
        s.title=x['title']
        s.artist=s.automatic_artist=x['artist']
        s.album=x['album']
        s.match=state
        if s is self.song:
            self.translation.setChecked(any(r.trans for r in s.rows))
            self.mode.setChecked(True)
            if self.fields['title'].hasFocus():self.list.setFocus()
            if not self.player.isPlaying() and self.player.position()<=s.start+500 and s.visible():
                self.seek(s.start+s.visible()[0][0]+100)

    def alternate(self):
        if self.versions.isVisible():
            self.versions.hide()
            self.alternatives.setText('查看其他版本' if self.song.rows else '查看候选')
        elif self.options.get(self.song.id):self.show_versions()
        else:self.schedule(self.song,show=True)

    def show_versions(self):
        self.versions.clear()
        choices=self.options.get(self.song.id,[])
        self.shown=[]
        for x in choices:
            if not any((x['artist'],x['album'])==(v['artist'],v['album']) for v in self.shown):
                self.shown.append(x)
        self.shown=(self.shown[:3]+[x for x in choices if x not in self.shown[:3]])[:5]
        for x in self.shown:
            kind='LRC' if x['timed'] else '需打点'
            self.versions.addItem(f"{x['title']} · {x['artist']}\n{kind} · {x['lang']} · {round(x['duration'])} 秒 · {album_title(x['album'])}")
            self.versions.item(self.versions.count()-1).setToolTip(x['origin']+'\n'+x.get('source_artist',x['artist'])+'\n'+x['snippet'])
        self.versions.show()
        self.alternatives.setText('收起候选')

    def select_version(self,i):
        s=self.song
        if i<0 or not self.versions.isVisible():return
        x=self.shown[i]
        if s.rows and not self.confirm_replace():return
        self.adopt(s,x,'已选')
        self.persist_task(s)
        self.auto_cover(s)
        lib=self.home/'assets.sqlite'
        self.background(lambda t:lyrics.remember(lib,x),lambda _:None)

    def audition_edge(self,end):
        if not self.song:return
        s=self.song
        a=max(s.start,s.end-8000) if end else s.start
        self.seek(a)
        self.audition=(a,s.end if end else min(s.end,a+8000))
        self.player.play()

    def output(self):
        return Path(delivery.preferences(self.home).get('folder') or self.db.get('output',str(self.home/'Exports')))

    def open_output(self):
        if self.db:delivery.open_folder(self,self.output())

    def ask_again(self):
        prefs=delivery.preferences(self.home)
        if prefs:
            delivery.remember(self.home,prefs['settings'],prefs['folder'],False)
        self.message('下次导出将显示设置窗口')

    def export_ready(self):
        if self.waiting_cover(self.song):
            self.message('正在匹配专辑封面，完成后即可导出')
            return False
        if self.loading or not self.song or not self.db.get('sha') or self.song.provisional:
            self.message('请等待录播分析完成')
            return False
        return True

    def waiting_cover(self,s):
        return bool(s and s.style in ('B','C') and s.id in self.cover_requests)

    def auto_cover(self,s,refresh=False):
        if not s or not s.title or not s.artist or not s.rows or s.provisional:return
        if not refresh and (s.artwork or s.artwork_disabled or s.match not in ('自动','参考','已选')):return
        from .artwork import fetch
        identity=(s.title,s.artist,s.album,s.version)
        if not refresh and self.cover_seen.get(s.id)==identity:return
        self.cover_seen[s.id]=identity
        token=self.cover_requests[s.id]=uid()
        previous=s.artwork
        project=self.db.root
        online=self.online.isChecked()
        if s is self.song:
            self.overview()
            self.message('正在匹配专辑封面 · '+s.title)
        def work(task):
            return fetch(self.home,project,identity,online,
                         lambda:task.isInterruptionRequested() or self.cover_requests.get(s.id)!=token,refresh)
        def done(result):
            if self.cover_requests.get(s.id)!=token:return
            self.cover_requests.pop(s.id,None)
            if s is self.song:self.overview()
            if not any(x is s for x in self.songs) or previous!=s.artwork:return
            if identity!=(s.title,s.artist,s.album,s.version):return
            if result:
                key,album=result
                s.artwork=key
                s.artwork_disabled=False
                if not s.album:s.album=album
                if self.song is s:
                    self.save(False)
                    self.message('专辑封面已载入 · '+s.title)
                else:self.persist_task(s)
            elif self.song is s:
                self.message('未取得可靠封面，保留当前画面 · 可在预览菜单重试')
        self.background(work,done,lambda _:done(None))

    def retry_cover(self):
        if not self.song or not self.song.artist or not self.song.rows:
            return self.message('请先匹配歌曲和原唱')
        if not self.online.isChecked():return self.message('请先打开联网匹配')
        if self.song.artwork and not self.confirm_art_change():return
        self.auto_cover(self.song,True)

    def art_path(self,s):
        if not s.artwork:return ''
        if not re.fullmatch('[0-9a-f]{64}',s.artwork):raise ValueError('专辑封面标识无效')
        return str(self.db.root/'art'/(s.artwork+'.png'))

    def submit_song(self,s,folder,cfg):
        self.enqueue(dict(src=self.src,song=s.data(),art_path=self.art_path(s),track=self.tracks.currentIndex(),
                          folder=str(folder),hash=self.db.get('sha'),**cfg))

    def quick_export(self):
        if not self.export_ready():return
        prefs=delivery.preferences(self.home)
        if not prefs.get('skip') or not Path(prefs['folder']).is_dir():
            return self.export_dialog()
        if self.song.title=='未命名':return self.message('请填写歌名')
        try:self.song.validate(self.meta['length'])
        except ValueError as e:return self.warn(e)
        self.submit_song(self.song,prefs['folder'],prefs['settings'])
