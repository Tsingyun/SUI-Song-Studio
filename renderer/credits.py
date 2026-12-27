"""Presentation only. Never rewrite the album stored in a project."""
def album_title(value):
    text=(value or '').strip()
    if '》《' in text and text.startswith('《') and text.endswith('》'):return text
    while text.startswith('《') and text.endswith('》'):
        text=text[1:-1].strip()
    return '《'+text+'》' if text else ''
