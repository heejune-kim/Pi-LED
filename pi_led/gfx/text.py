"""한글 문자열 출력 API (docs/KOREAN_TEXT.md). Python 3.7."""
import json
import time
from pathlib import Path

from pi_led.gfx import fit, kfont
from pi_led.gfx.frame import Frame
from pi_led.fsutil import write_atomic

COLORS = {
    'white': (255, 255, 255), '흰색': (255, 255, 255), 'red': (255, 50, 40), '빨강': (255, 50, 40),
    'orange': (255, 140, 0), '주황': (255, 140, 0), 'yellow': (255, 220, 0), '노랑': (255, 220, 0),
    'green': (40, 220, 80), '초록': (40, 220, 80), 'blue': (40, 120, 255), '파랑': (40, 120, 255),
    'sky': (80, 200, 255), '하늘': (80, 200, 255), 'purple': (190, 90, 255), '보라': (190, 90, 255),
    'pink': (255, 110, 180), '분홍': (255, 110, 180),
}
SCROLL_PX_S = 9.0          # 위로 올리는 속도
HOLD_TOP_S, HOLD_END_S = 1.5, 2.0


def scroll_offset(seconds, travel):
    """세로 스크롤: 위에서 잠시 멈췄다가 travel 점까지 올린다."""
    return int(max(0.0, min(travel, (seconds - HOLD_TOP_S) * SCROLL_PX_S)))


def scroll_duration(travel):
    return HOLD_TOP_S + travel / SCROLL_PX_S + HOLD_END_S


def parse_color(value):
    """(r, g, b), '#RRGGBB', 색 이름을 (r, g, b)로."""
    if isinstance(value, str):
        if value.lower() in COLORS:
            return COLORS[value.lower()]
        digits = value.lstrip('#')
        if len(digits) != 6:
            raise ValueError('unknown color: %r' % value)
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))
    rgb = tuple(int(c) for c in value)
    if len(rgb) != 3 or not all(0 <= c <= 255 for c in rgb):
        raise ValueError('color must be three values 0..255')
    return rgb


def wrap(text, font, width):
    """단어 단위로, 단어가 화면보다 길면 글자 단위로 줄을 나눈다."""
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for word in paragraph.split():
            candidate = (line + ' ' + word).strip()
            if font.width(candidate) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
            line = ''
            for char in word:
                if line and font.width(line + char) > width:
                    lines.append(line)
                    line = ''
                line += char
        lines.append(line)
    return lines


def draw_text(frame, text, color='white', x=None, y=None, size=11):
    """frame 위에 그린다. x 가 None 이면 가운데, y 가 None 이면 세로 가운데. size 는 9 또는 11."""
    font, rgb = kfont.load(size), parse_color(color)
    lines = text.split('\n')
    height = size + 1
    top = (frame.height - height * len(lines)) // 2 if y is None else y
    for n, line in enumerate(lines):
        left = (frame.width - font.width(line)) // 2 if x is None else x
        font.draw(frame, left, top + n * height, line, rgb)


class Layout:
    """글의 길이에 맞춰 표시 방법을 고른다. 9px 보다 작게 줄이지 않는다.

    static: 11px 로 들어가면 11px, 아니면 9px.  scroll: 11px 줄바꿈 후 위로 올린다."""

    def __init__(self, text, width=64, height=32):
        self.width, self.height = width, height
        for size in (11, 9):
            self.size, self.lines = size, wrap(text, kfont.load(size), width)
            if len(self.lines) * (size + 1) <= height + 1:
                self.mode = 'static'
                self.duration = max(4.0, 2.0 + 0.15 * len(text))
                return
        self.mode, self.size = 'scroll', 11
        self.lines = wrap(text, kfont.load(11), width)
        self.travel = len(self.lines) * 12 - height
        self.duration = scroll_duration(self.travel)

    def draw(self, frame, elapsed_ms, color, top=0):
        """frame 의 top 행부터 height 만큼의 영역에 그린다(영역 밖은 잘린다)."""
        if self.mode == 'static':
            canvas = Frame(self.width, self.height + 16)
            draw_text(canvas, '\n'.join(self.lines), color, y=4, size=self.size)
            fit.place(frame, canvas, top, self.height)
            return
        area = Frame(self.width, self.height)
        t = elapsed_ms / 1000.0 % self.duration
        offset = scroll_offset(t, self.travel)
        draw_text(area, '\n'.join(self.lines), color, y=-offset)
        # 검은 점은 비워 두어 배경이 있으면 그대로 보이게 한다.
        for i in range(0, len(area.buf), 3):
            if area.buf[i] or area.buf[i + 1] or area.buf[i + 2]:
                p = i // 3
                frame.set(p % self.width, top + p // self.width, area.buf[i:i + 3])


def render_text(text, color='white', width=64, height=32, elapsed_ms=0):
    """길이에 맞는 Layout 으로 화면 하나를 만든다."""
    frame = Frame(width, height)
    Layout(text, width, height).draw(frame, elapsed_ms, color)
    return frame


def scroll_seconds(text, width=64):
    """한 번 다 읽는 데 필요한 시간."""
    return Layout(text, width).duration


def post(path, text, color='white', seconds=10, clock=time.time):
    """실행 중인 렌더러에 문구를 요청한다(파일을 원자적으로 교체)."""
    text = text.strip()[:500]
    if not text or not 0 < seconds <= 3600:
        raise ValueError('text is required and seconds must be 0..3600')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {'text': text, 'color': parse_color(color), 'until': clock() + seconds,
               'id': clock()}
    write_atomic(path, json.dumps(payload, ensure_ascii=False))


def read_posted(path, clock=time.time):
    """유효한 요청이 있으면 dict, 없거나 만료·손상이면 None."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8')[:4000])
        if data['until'] <= clock():
            return None
        return {'text': str(data['text']), 'color': parse_color(data['color']), 'id': data['id']}
    except (OSError, ValueError, KeyError, TypeError):
        return None
