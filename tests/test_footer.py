"""A-style on-air footer only. Use the bundled variable fonts, no network."""
import pytest
from renderer.live_render import (LiveRenderer, footer_title, title_lang, FOOT_X,
    FOOT_WIDTH, FOOT_TITLE_HEIGHT, FOOT_TITLE_BOTTOM, FOOT_ARTIST_BASE,
    FOOT_VOCAL_BASE, PANEL_W, TITLE_PX)


@pytest.mark.parametrize('title',[
    '妥协','爱人呢','在银河中孤独摇摆','失恋ソング沢山聴いて 泣いてばかりの私はもう。',
    'I Really Want to Stay at Your House','刻在我心底的名字 · Gareth.T（Live!）',
    '遇见你的时候所有星星都落到我头上 × I Really Want to Stay at Your House —「特别收录」'*3,
    '長いタイトル'*120,
])
def test_title_ink_and_full_text(title):
    kind='sans_jp' if title_lang(title)=='ja' else 'sans_sc'
    mask,lines,size=footer_title(title,kind)
    assert ''.join(''.join(lines).split())==''.join(title.split())
    assert mask.getbbox() and 0<size<=TITLE_PX
    for scale in (1,2):
        assert (FOOT_X+mask.width/2)*scale < PANEL_W*scale
        assert 0<mask.width<=FOOT_WIDTH*2
        assert 0<mask.height<=FOOT_TITLE_HEIGHT*2
        assert FOOT_TITLE_BOTTOM<FOOT_ARTIST_BASE<FOOT_VOCAL_BASE<1032
    if title in ('妥协','爱人呢'):assert size==TITLE_PX
    if len(title)>100:assert len(lines)>1


def test_width_not_character_count():
    assert footer_title('i'*18,'sans_sc')[2]>footer_title('W'*18,'sans_sc')[2]
    assert footer_title('','sans_sc') is None


def test_credits_respect_ink_edges():
    r=LiveRenderer.__new__(LiveRenderer)
    r.sans='sans_sc'
    r._upload=lambda image:image
    for row,base in [([('原唱','甲、乙')],FOOT_ARTIST_BASE),
                     ([('演唱','岁己 SUI'),('专辑','《特别纪念版》'*12),('发行','2026')],FOOT_VOCAL_BASE)]:
        parts,scale=r._credit_line(row)
        edge=-1
        for sprite,x,_ in parts:
            assert x+sprite['ink_l']>edge
            edge=x+sprite['ink_r']
            _,top,_,bottom=sprite['tex'].getbbox()
            assert base+(top/2-sprite['base'])*scale > (FOOT_TITLE_BOTTOM if base==FOOT_ARTIST_BASE else FOOT_ARTIST_BASE+5)
            assert base+(bottom/2-sprite['base'])*scale < 1032
        assert edge*scale<=FOOT_WIDTH+.001
