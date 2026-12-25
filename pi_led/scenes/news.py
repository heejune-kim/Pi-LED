from pi_led.gfx import kfont, text
from .base import Scene

_TOP = 12            # 머리줄 11줄 + 여백 1줄


class News(Scene):
    """출처와 제목 한 건. 제목 길이에 따라 고정 또는 세로 스크롤."""

    name = 'news'
    title = 'News'

    def __init__(self, width, height, seed=0, source='뉴스', headline=''):
        self.source, self.headline = source, headline
        self.small = kfont.load(9)
        self.layout = text.Layout(headline, width, max(12, height - _TOP))
        super().__init__(width, height, seed)
        self.seconds = min(40.0, max(8.0, self.layout.duration))

    def render(self, frame, elapsed_ms, snapshot):
        frame.clear()
        frame.rect(0, 0, frame.width, 11, (90, 0, 0))
        self.small.center(frame, 1, self.source, (255, 255, 255))
        self.layout.draw(frame, elapsed_ms, (255, 235, 180), _TOP)
