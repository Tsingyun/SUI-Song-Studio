"""Disposable application data. Project edits and confirmed library assets never live here."""
import hashlib
import shutil
import os
import re
import sqlite3
import tempfile
from contextlib import contextmanager, closing
from pathlib import Path

ROOT=Path('F:/SUI Song Studio/Cache')
WAVE=re.compile(r'[a-f0-9]{64}-[0-9]+-v1\.npz')
COVER=re.compile(r'[a-f0-9]{64}\.(?:png|json)')


def folder(home,group):
    if os.name!='nt' or not Path('F:/').is_dir():return None
    scope=hashlib.sha256(str(Path(home).resolve()).casefold().encode()).hexdigest()[:16]
    path=ROOT/scope/group
    try:
        path.mkdir(parents=True,exist_ok=True)
        if path.resolve()!=path.absolute():return None
        with tempfile.TemporaryFile(dir=path):pass
    except OSError:return None
    return path


def atomic(path,data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        part=Path(tmp)/'part'
        part.write_bytes(data)
        os.replace(part,path)


@contextmanager
def query_store(library,assets):
    """Store only LRCLIB responses on F. Move legacy responses after a durable commit."""
    root=folder(Path(library).parent,'lyrics')
    legacy=assets.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='queries'").fetchone()
    cache=None
    try:
        if root:
            try:
                cache=sqlite3.connect(root/'responses.sqlite',timeout=3)
                cache.execute('CREATE TABLE IF NOT EXISTS queries(k TEXT PRIMARY KEY,ts REAL,body TEXT)')
                if legacy:
                    with assets:
                        assets.execute('BEGIN IMMEDIATE')
                        with cache:
                            cache.executemany('INSERT INTO queries VALUES(?,?,?) ON CONFLICT(k) DO UPDATE SET '
                                'ts=excluded.ts,body=excluded.body WHERE excluded.ts>queries.ts',
                                assets.execute('SELECT k,ts,body FROM queries'))
                        assets.execute('DROP TABLE queries')
            except sqlite3.Error:
                if cache:cache.close()
                cache=None
        if cache is None:
            cache=sqlite3.connect(':memory:')
            cache.execute('CREATE TABLE queries(k TEXT PRIMARY KEY,ts REAL,body TEXT)')
            if legacy:
                cache.executemany('INSERT INTO queries VALUES(?,?,?)',assets.execute('SELECT k,ts,body FROM queries'))
        yield cache
    finally:
        if cache:cache.close()


def migrate_wave(previous,root):
    # Never remove a legacy file until a byte-identical copy exists on F.
    if not root or not WAVE.fullmatch(previous.name):return
    if not previous.is_file() or previous.resolve()!=previous.absolute():return
    target=root/previous.name
    if target.resolve()!=target.absolute() or target==previous:return
    original=previous.stat()
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=root) as td:
            tmp=Path(td)/'wave'
            shutil.copyfile(previous,tmp)
            os.replace(tmp,target)
    with previous.open('rb') as src,target.open('rb') as dst:
        while True:
            block=src.read(1048576)
            if block!=dst.read(1048576):return
            if not block:break
    if previous.stat().st_mtime_ns==original.st_mtime_ns:previous.unlink()


def wave_folder(home,old,key,track):
    root=folder(home,'wave')
    try:migrate_wave(old/f'{key}-{track}-v1.npz',root)
    except OSError:pass
    return root


def migrate(home):
    root=folder(home,'wave')
    if not root:return
    for project in (home/'Projects').glob('*'):
        if not (project/'project.sqlite').is_file():continue
        for path in (project/'cache').glob('*-v1.npz'):
            try:migrate_wave(path,root)
            except OSError:pass
    library=home/'assets.sqlite'
    if library.is_file():
        from .lyrics import _gate
        with _gate,closing(sqlite3.connect(library)) as assets,query_store(library,assets):pass


def entries(home):
    for group,pattern in [('wave',WAVE),('art',COVER),('lyrics',re.compile('responses[.]sqlite'))]:
        root=folder(home,group)
        if not root:continue
        for p in root.iterdir():
            if pattern.fullmatch(p.name) and p.is_file() and p.resolve()==p.absolute():
                yield group,p,p.stat().st_size


def clean(home,files):
    # Only invalidate the exact recognized cache files in the user's confirmed list.
    removed=skipped=0
    for group,p,size in entries(home):
        if p not in files:continue
        try:
            if group=='lyrics':
                with closing(sqlite3.connect(p,timeout=1)) as db:
                    with db:db.execute('DELETE FROM queries')
                    db.execute('VACUUM')
                removed+=max(0,size-p.stat().st_size)
            else:
                p.unlink()
                removed+=size
        except (OSError,sqlite3.Error):skipped+=1
    return removed,skipped
