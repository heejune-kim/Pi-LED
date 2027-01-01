"""API 로 등록한 문구 화면: 큰 글자 가로 스크롤(scroll) 또는 뉴스 크기 세로 스크롤(news).

글자는 생성할 때 줄마다 '이어진 점 묶음'으로 바꿔 두고, render 에서는 보이는 묶음만 옮겨 붙인다.
검은 테두리는 줄을 정수의 비트로 나타내 한 번에 만든다(Pi 에서 멈칫하지 않게).
"""
import re
from bisect import bisect_right

from pi_led.gfx import kfont, text
from .base import Scene

_BIG = 2                           # scroll: 11px 글꼴을 2배(22줄)
_RUN = re.compile('1+')
MAX_SECONDS = 120.0


def _runs(mask):
    """비트 마스크(비트 n = x n-1) → 이어진 구간 [(x, 길이)]. 테두리 때문에 x=-1 부터다."""
    return [(m.start() - 1, m.end() - m.start()) for m in _RUN.finditer(bin(mask)[:1:-1])]


def _layer(segments):
    """[(x, bytes)] (x 순) → (끝 좌표 목록, 묶음 목록). 끝 좌표로 보이는 첫 묶음을 찾는다."""
    segments.sort()
    return [x + len(data) // 3 for x, data in segments], segments


def _sprite(glyphs):
    """glyphs: [(x, y, 점 목록, rgb, 배율)] → {y: (검은 테두리 층, 글자 층)}."""
    lit, colored = {}, {}
    for left, top, pixels, rgb, scale in glyphs:
        rows = {}
        for px, py in pixels:
            for dy in range(scale):
                y = top + py * scale + dy
                rows[y] = rows.get(y, 0) | ((1 << scale) - 1) << (px * scale)
        for y, bits in rows.items():
            shift = left + 1
            lit[y] = lit.get(y, 0) | (bits << shift if shift >= 0 else bits >> -shift)
            for m in _RUN.finditer(bin(bits)[:1:-1]):
                colored.setdefault(y, []).append((left + m.start(), bytes(rgb) * (m.end() - m.start())))
    out = {}
    for y in {row + d for row in lit for d in (-1, 0, 1)}:
        mask = lit.get(y - 1, 0) | lit.get(y, 0) | lit.get(y + 1, 0)
        mask |= mask << 1 | mask >> 1
        out[y] = (_layer([(x, bytes(3 * n)) for x, n in _runs(mask)]), _layer(colored.get(y, [])))
    return out


def _paste(frame, y, layer, shift):
    ends, segments = layer
    width, buf, base = frame.width, frame.buf, y * frame.width * 3
    for x, data in segments[bisect_right(ends, -shift):]:
        left = x + shift
        if left >= width:
            break
        skip = -left if left < 0 else 0
        keep = min(len(data) // 3, width - left)
        buf[base + (left + skip) * 3:base + (left + keep) * 3] = data[skip * 3:keep * 3]


def _wrap_colored(chars, font, width):
    """[(글자, 색)] 을 줄로 나눈다(줄바꿈 규칙은 text.wrap 과 같다)."""
    plain = ''.join(c for c, _ in chars)
    lines, at = [], 0
    for line in text.wrap(plain, font, width):
        row = []
        for char in line:
            if char == ' ':
                row.append((' ', (0, 0, 0)))
                continue
            while chars[at][0] != char:
                at += 1
            row.append(chars[at])
            at += 1
        lines.append(row)
    return lines


class BoardMessage(Scene):
    name = 'board'
    title = 'Board'

    def __init__(self, width, height, seed=0, chars=(('?', (255, 255, 255)),), mode='scroll',
                 direction='right', speed=24, seconds=None, background=None, brightness=35):
        self.mode, self.direction, self.speed = mode, direction, float(speed)
        self.background = background
        self.dim = bytes(v * int(brightness) // 100 for v in range(256))
        glyphs = self._news(chars, width, height) if mode == 'news' else self._scroll(chars, height)
        self.sprite = _sprite(glyphs)
        if mode == 'news':
            needed = text.scroll_duration(self.travel) if self.travel else 2.0 + 0.15 * len(chars)
            least = 8.0
        else:
            self.span = self.length + width            # 한 번 지나가는 거리
            needed = self.span / self.speed
            least = 3.0
        super().__init__(width, height, seed)
        # 지정한 시간이 짧아도 한 번은 끝까지 보여준다.
        self.seconds = min(MAX_SECONDS, max(needed, seconds if seconds else least))

    def _scroll(self, chars, height):
        font = kfont.load(11)
        glyphs, x = [], 0
        top = (height - 11 * _BIG) // 2
        for char, rgb in chars:
            advance, pixels = font.glyph(' ' if char == '\n' else char)
            glyphs.append((x, top, pixels, rgb, _BIG))
            x += advance * _BIG
        self.length = x
        return glyphs

    def _news(self, chars, width, height):
        font = kfont.load(9)
        lines = _wrap_colored(chars, font, width)
        total = len(lines) * 10 - 1
        self.travel = max(0, total - height)
        top = max(0, (height - total) // 2)
        glyphs = []
        for n, line in enumerate(lines):
            x = (width - sum(font.glyph(c)[0] for c, _ in line)) // 2
            for char, rgb in line:
                advance, pixels = font.glyph(char)
                glyphs.append((x, top + n * 10, pixels, rgb, 1))
                x += advance
        return glyphs

    def render(self, frame, elapsed_ms, snapshot):
        if self.background is None:
            frame.clear()
        else:
            self.background.render(frame, elapsed_ms, snapshot)
            frame.buf[:] = frame.buf.translate(self.dim)      # 글자가 묻히지 않게 어둡게
        t = elapsed_ms / 1000.0
        if self.mode == 'news':
            shift_x = 0
            shift_y = text.scroll_offset(t, self.travel)
        else:
            moved = int(t * self.speed) % self.span
            # right: 왼쪽에서 들어와 오른쪽으로. left: 오른쪽에서 들어와 왼쪽으로.
            shift_x = moved - self.length if self.direction == 'right' else frame.width - moved
            shift_y = 0
        for y in range(frame.height):
            row = self.sprite.get(y + shift_y)
            if row:
                _paste(frame, y, row[0], shift_x)
                _paste(frame, y, row[1], shift_x)
