"""한글 비트맵 글꼴(Galmuri, OFL 1.1). 장면 생성 때 load() 하고 render 에서는 그리기만 한다."""
import struct
from pathlib import Path

_CACHE = {}


class Font:
    def __init__(self, data):
        if data[:5] != b'PFNT1':
            raise ValueError('not a PFNT1 font')
        self.data = data
        self.ascent, count = struct.unpack_from('>BI', data, 5)
        self.index = {}
        pos = 10
        for _ in range(count):
            cp = struct.unpack_from('>I', data, pos)[0]
            self.index[cp] = pos + 4
            pos += 9 + 2 * data[pos + 6]
        self.glyphs = {}
        # 글꼴 상자 위의 빈 줄을 없애 y 가 한글의 윗변이 되게 한다.
        self.pad = 0
        self.pad = min(y for _, y in self.glyph('한')[1])
        self.glyphs = {}

    def glyph(self, char):
        g = self.glyphs.get(char)
        if g is None:
            pos = self.index.get(ord(char), self.index[ord('?')])
            advance, w, h, xoff, top = struct.unpack_from('>BBBbb', self.data, pos)
            rows = struct.unpack_from('>%dH' % h, self.data, pos + 5)
            pixels = [(x + xoff, y + top - self.pad) for y, bits in enumerate(rows) for x in range(w)
                      if bits >> (w - 1 - x) & 1]
            g = self.glyphs[char] = (advance, pixels)
        return g

    def width(self, text):
        return sum(self.glyph(c)[0] for c in text)

    def draw(self, frame, x, y, text, rgb):
        """(x, y)는 글자의 왼쪽 위. 한글은 y 부터 size 줄, 영문 내림획은 1~2줄 더 쓴다."""
        for c in text:
            advance, pixels = self.glyph(c)
            if x + advance > 0 and x < frame.width:
                for dx, dy in pixels:
                    frame.set(x + dx, y + dy, rgb)
            x += advance
        return x

    def center(self, frame, y, text, rgb):
        self.draw(frame, (frame.width - self.width(text)) // 2, y, text, rgb)


def load(size):
    if size not in _CACHE:
        path = Path(__file__).with_name('fonts') / ('galmuri%d.pfnt' % size)
        _CACHE[size] = Font(path.read_bytes())
    return _CACHE[size]
