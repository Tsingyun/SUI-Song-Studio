"""录播、伴奏、歌词与输出的时间换算。所有持久时间均为整数毫秒。"""
from dataclasses import dataclass, field, asdict
from fractions import Fraction
from uuid import uuid4
import re


def uid():
    return uuid4().hex


def stamp(ms):
    sign = "-" if ms < 0 else ""
    m, r = divmod(abs(round(ms)), 60000)
    return f"{sign}{m:02}:{r//1000:02}.{r%1000:03}"


def ms_of(text):
    text = text.strip().replace(",", ".")
    parts = text.lstrip("+-").split(":")
    if len(parts) > 3 or not re.fullmatch(r"[+-]?(?:\d+:){0,2}\d+(?:\.\d{1,3})?", text):
        raise ValueError("请输入 分:秒.毫秒")
    total = 0
    for i, part in enumerate(parts):
        if i and Fraction(part) >= 60:
            raise ValueError("秒或分钟超出范围")
        total = total*60 + Fraction(part)
    return round(total*1000) * (-1 if text.startswith("-") else 1)


def frame_ms(n, fps):
    return round(n * 1000 / Fraction(str(fps)))


@dataclass
class Line:
    ms: int | None
    text: str
    trans: str = ""
    words: list = field(default_factory=list)
    id: str = field(default_factory=uid)


def parse(raw):
    tags = re.findall(r"\[offset\s*:\s*([+-]?\d+)\s*\]", raw, re.I)
    offset = int(tags[-1]) if tags else 0
    rows = []
    for s in raw.lstrip("\ufeff").splitlines():
        s = s.strip()
        if not s or re.match(r"^\[[a-zA-Z]+:", s):
            continue
        times = []
        while match := re.match(r"^\[((?:\d+:){1,2}\d{1,2}(?:[.,]\d{1,3})?)\]\s*", s):
            times.append(ms_of(match[1]))
            s = s[match.end():]
        text, _, trans = s.partition("|")
        words = [(ms_of(m[1]), m[2]) for m in re.finditer(r"<([\d:.,]+)>([^<]*)", text)]
        plain = re.sub(r"<[\d:.,]+>", "", text).strip()
        if not plain:
            continue
        for ms in times or [None]:
            rows.append(Line(ms, plain, trans.strip(), [[t-times[0], w] for t,w in words] if times else []))
    if not rows:
        raise ValueError("没有可用歌词")
    return rows, offset


@dataclass
class Song:
    start: int
    end: int
    anchor: int | None = None
    title: str = "未命名"
    artist: str = ""
    vocal: str = "岁己 SUI"
    version: str = ""
    id: str = field(default_factory=uid)
    raw: str = ""
    origin: str = ""
    rows: list = field(default_factory=list)
    offset: int = 0
    shift: int = 0
    rate: int = 1000000
    cover: int = 3000
    tail: int = 700
    crop: int = 50
    tracking: dict = field(default_factory=dict)

    match: str = ""
    album: str = ""
    automatic_artist: str = ""
    provisional: bool = False
    detected: list = field(default_factory=list)
    detection_note: str = ""
    credits: dict = field(default_factory=dict)
    matched_key: list = field(default_factory=list)
    matched_rows: str = ""
    style: str = "A"
    artwork: str = ""
    artwork_disabled: bool = False
    editorial_mode: str = "auto"
    editorial_strength: int = 100

    def ready(self,length):
        if self.title=="未命名":return False
        try:self.validate(length)
        except ValueError:return False
        return True

    def status(self,length):
        if self.provisional:return "检测中"
        if self.match in ("匹配中","请选择版本","未找到歌词","查询失败","待换版"):return self.match
        if not self.title or self.title=="未命名":return "等待歌名"
        if not self.rows:return "等待歌词"
        try:self.validate(length)
        except ValueError:return "请检查时间轴"
        return "歌词待核对" if self.match=="参考" else "可预览 · 可导出"

    def __post_init__(self):
        if self.anchor is None:
            self.anchor = self.start
        if self.artist and self.artist==self.automatic_artist:
            from .chinese import artist_name
            self.artist=self.automatic_artist=artist_name(self.artist)
        self.rows = [Line(**x) if isinstance(x, dict) else x for x in self.rows]

    def load(self, text, source):
        self.rows, self.offset = parse(text)
        self.match="手动"
        self.raw, self.origin = text, source
        self.shift, self.rate = 0, 1000000

    def local(self, ms):
        return self.anchor-self.start + round(Fraction((ms-self.offset)*self.rate, 1000000)) + self.shift

    def original(self, t):
        return round(Fraction((t-self.shift-self.anchor+self.start)*1000000, self.rate))+self.offset

    def move(self, i, t):
        self.rows[i].ms = self.original(t)

    def at(self, i):
        ms = self.rows[i].ms
        return None if ms is None else self.local(ms)

    def validate(self, length):
        if not 0 <= self.start < self.end <= length or self.end-self.start < 500:
            raise ValueError("切点越界或片段不足半秒")
        if self.provisional or self.match in ("匹配中","请选择版本","未找到歌词","查询失败","待换版"):
            raise ValueError("请先解决歌词匹配，或导入本地歌词")
        if not self.title.strip() or not self.rows:
            raise ValueError("请填写歌名并载入歌词")
        prev = None
        for n, row in enumerate(self.rows, 1):
            if row.ms is None or not row.text.strip():
                raise ValueError(f"第 {n} 行未定时或缺少文字")
            if prev is not None and row.ms <= prev:
                raise ValueError(f"第 {n} 行时间重复或逆序，请修正")
            prev = row.ms
        if not self.visible():
            raise ValueError("片段内没有歌词，请核对伴奏零点")

    def visible(self):
        return [(self.at(i), r) for i,r in enumerate(self.rows)
                if r.ms is not None and 0 <= self.at(i) < self.end-self.start]

    def lrc(self, translated=False):
        out = []
        for t,r in self.visible():
            body = r.trans if translated else r.text
            if not translated and r.words and "".join(w for _,w in r.words).strip()==body:
                body = "".join("<"+stamp(max(0,self.local(r.ms+off)))+">"+w for off,w in r.words)
            if body:
                out.append("["+stamp(t)+"]"+body)
        return "\n".join(out)

    def data(self):
        return asdict(self)
