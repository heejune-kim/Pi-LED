from pi_led.gfx import kfont, text
from .base import Scene

_HEAD = 9                  # 출처·시각 글꼴(7px 은 뭉개진다)
_HEAD_PITCH = 11           # 머리줄 9줄 + 여백 2줄
_HEAD_COLOR, _BODY_COLOR = (230, 90, 70), (255, 235, 180)


class News(Scene):
    """출처·시각과 제목 한 건. 화면보다 길면 머리줄까지 통째로 위로 올린다."""

    name = 'news'
    title = 'News'

    def __init__(self, width, height, seed=0, source='뉴스', headline='', size=9):
        self.source, self.headline = source, headline
        self.head, self.body = kfont.load(_HEAD), kfont.load(size)
        self.pitch = size + 1
        self.lines = text.wrap(headline, self.body, width)
        total = _HEAD_PITCH + len(self.lines) * self.pitch - 1
        self.top = max(0, (height - total) // 2)        # 짧으면 가운데
        self.travel = max(0, total - height)
        if self.travel:
            duration = text.HOLD_TOP_S + self.travel / text.SCROLL_PX_S + text.HOLD_END_S
        else:
            duration = 2.0 + 0.15 * len(headline)
        super().__init__(width, height, seed)
        self.seconds = min(40.0, max(8.0, duration))

    def render(self, frame, elapsed_ms, snapshot):
        frame.clear()
        scrolled = (elapsed_ms / 1000.0 - text.HOLD_TOP_S) * text.SCROLL_PX_S
        y = self.top - int(max(0.0, min(self.travel, scrolled)))
        self.head.center(frame, y, self.source, _HEAD_COLOR)
        for n, line in enumerate(self.lines):
            self.body.center(frame, y + _HEAD_PITCH + n * self.pitch, line, _BODY_COLOR)
