from studio import lyrics
from studio.domain import Song
from studio.chinese import artist_name
from studio.delivery import DEFAULT,preferences,remember


def test_known_artist_aliases_and_mixed_credits():
    assert artist_name('AMBER   KUO')=='郭采洁'
    assert artist_name('郭采潔（Amber Kuo）')=='郭采洁'
    assert artist_name('Jolin Tsai & Jay Chou')=='蔡依林 & 周杰伦'
    assert artist_name('Amber Kuo Band')=='Amber Kuo Band'
    assert artist_name('Aimer')=='Aimer'


def test_original_credit_not_a_second_singer():
    hit=dict(artist='Amber Kuo',title='愛人呢',album='愛',duration=229,
             origin='LRCLIB #2',raw='[00:01]愛過\n[00:04]從前\n[00:07]記憶')
    for artist in ['','郭采洁','Amber Kuo']:
        options,state=lyrics.rank([hit,dict(hit,artist='郭采洁')],'爱人呢',artist,'',229)
        assert state==('自动' if artist else '参考') and len(options)==1
        assert options[0]['artist']=='郭采洁' and options[0]['source_artist']=='Amber Kuo'
    assert hit['artist']=='Amber Kuo'
    assert Song(0,8000,artist='Amber Kuo').artist=='Amber Kuo'
    assert Song(0,8000,artist='Amber Kuo',automatic_artist='Amber Kuo').artist=='郭采洁'


def test_alias_lookup_and_offline(tmp_path,monkeypatch):
    calls=[]
    def remote(q):
        calls.append(q)
        if 'Amber Kuo' not in q:return []
        return [dict(artist='Amber Kuo',title='愛人呢',album='',duration=225,origin='LRCLIB #2',
                     raw='[00:01]愛過\n[00:02]明天\n[00:03]過去')]
    monkeypatch.setattr(lyrics,'fetch',remote)
    for online in (True,False):
        items,_=lyrics.search('爱人呢','郭采洁','',225,online,tmp_path/'lib.db')
        assert items[0]['artist']=='郭采洁'
    assert calls==['爱人呢 郭采洁','爱人呢 Amber Kuo']


def test_export_preferences(tmp_path):
    assert not preferences(tmp_path)
    folder=tmp_path/'歌切 成片'
    remember(tmp_path,DEFAULT,folder,True)
    assert preferences(tmp_path)==dict(settings=DEFAULT,folder=str(folder),skip=True)
    remember(tmp_path,DEFAULT,folder,False)
    assert not preferences(tmp_path)['skip']
    (tmp_path/'export.json').write_text('{"settings":2}')
    assert preferences(tmp_path)=={}

def test_missing_export_directory_reopens_dialog(tmp_path):
    from studio.workflow import Workflow
    w=Workflow()
    w.home=tmp_path
    w.export_ready=lambda:True
    w.export_dialog=lambda:'dialog'
    remember(tmp_path,DEFAULT,tmp_path/'removed',True)
    assert w.quick_export()=='dialog'


def test_no_duplicate_even_after_worker_started():
    from studio.window import Window
    from types import SimpleNamespace
    messages=[]
    w=SimpleNamespace(queue=[],current=('key',),active_data={'title':'repeat'},message=messages.append)
    Window.enqueue(w,{'title':'repeat'})
    assert not w.queue and messages==['这项导出已在队列中']
