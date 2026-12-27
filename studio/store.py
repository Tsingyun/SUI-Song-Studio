"""工程只保存素材引用。修订和导出快照不可变。"""
import json
import os
import sqlite3
from pathlib import Path
from .domain import uid, Song


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',',':'))


class Project:
    def __init__(self, folder):
        self.root = Path(folder).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root/'project.sqlite'
        self.lock = open(self.root/'.writer','a+b')
        self.lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.lock.close()
            raise ValueError("工程已由另一窗口打开")
        try:
            self.db = sqlite3.connect(self.path,timeout=2)
            version = self.db.execute('pragma user_version').fetchone()[0]
            if version not in (0,1):
                raise ValueError("不支持此工程版本")
            if self.db.execute("pragma quick_check").fetchone()[0] != "ok":
                raise ValueError("工程损坏，请打开备份")
            if not version and self.db.execute("select name from sqlite_master").fetchone():
                raise ValueError("文件不是 SUI 工程")
            self.db.execute("pragma journal_mode=WAL")
            self.db.execute("pragma synchronous=FULL")
            self.db.executescript("""
            BEGIN;
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS edits(n INTEGER PRIMARY KEY, payload TEXT);
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, snapshot TEXT, state TEXT, detail TEXT);
            UPDATE jobs SET state='interrupted' WHERE state IN ('queued','running','validating');
            PRAGMA user_version=1;
            COMMIT;
            """)
        except BaseException:
            self.close()
            raise

    def get(self, key, default=None):
        row=self.db.execute("SELECT value FROM meta WHERE k=?",(key,)).fetchone()
        return json.loads(row[0]) if row else default

    def _set(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)",(k,dump(v)))

    def set(self, k, v):
        with self.db:
            self._set(k,v)

    def songs(self):
        row=self.db.execute("SELECT payload FROM edits WHERE n=?",(self.get('cursor',0),)).fetchone()
        return [Song(**x) for x in json.loads(row[0])] if row else []

    def save(self,songs):
        data=dump([s.data() for s in songs])
        n=self.get('cursor',0)
        if self.db.execute("SELECT payload FROM edits WHERE n=?",(n,)).fetchone()==(data,):
            return
        with self.db:
            self.db.execute("DELETE FROM edits WHERE n>?",(n,))
            self.db.execute("INSERT INTO edits VALUES(?,?)",(n+1,data))
            self._set('cursor',n+1)

    def step(self,direction):
        i=self.get('cursor',0)+direction
        if self.db.execute("SELECT 1 FROM edits WHERE n=?",(i,)).fetchone():
            self.set('cursor',i)
        return self.songs()

    def enqueue(self,snapshot):
        key=uid()
        with self.db:
            self.db.execute("INSERT INTO jobs VALUES(?,?,'queued','')",(key,dump(snapshot)))
        return key

    def mark(self,key,state,detail=''):
        with self.db:
            self.db.execute("UPDATE jobs SET state=?, detail=? WHERE id=?",(state,detail,key))

    def history(self):
        return [(k,json.loads(s),state,detail) for k,s,state,detail in
                self.db.execute("SELECT * FROM jobs ORDER BY rowid DESC")]

    def close(self):
        if hasattr(self,'db'):
            self.db.close()
        self.lock.close()


def save_art(folder,source):
    """Store an immutable local copy shared by revisions and queued jobs."""
    import hashlib
    import tempfile
    from renderer.sleeve import prepare_art
    image,_,_=prepare_art(source)
    dest=folder/'art'
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as td:
        tmp=Path(td)/'cover.png'
        image.save(tmp,format='PNG')
        key=hashlib.sha256(tmp.read_bytes()).hexdigest()
        out=dest/(key+'.png')
        if not out.exists():os.replace(tmp,out)
    return key
