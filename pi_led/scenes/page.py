"""정보 화면의 공통 틀(Template Method). 하위 클래스는 draw() 만 구현한다."""
from pi_led.gfx import kfont
from .base import Scene


def draw_bitmap(frame, x, y, rows, rgb):
    """'#' 으로 그린 작은 그림."""
    for dy, row in enumerate(rows):
        for dx, c in enumerate(row):
            if c == '#':
                frame.set(x + dx, y + dy, rgb)


class InfoPage(Scene):
    """화면을 지우고 draw(frame, 초, snapshot) 을 부른다. 글꼴 9px 은 self.font."""

    def reset(self):
        super().reset()
        self.font = kfont.load(9)

    def render(self, frame, elapsed_ms, snapshot):
        frame.clear()
        self.draw(frame, elapsed_ms / 1000.0, snapshot)

    def draw(self, frame, t, snapshot):
        raise NotImplementedError

    def header(self, frame, title, step, rgb=(255, 255, 255)):
        """'그림 + 제목' 머리줄을 가운데 놓는다. step: 그림 왼쪽에서 제목까지.
        제목을 그리고 그림을 놓을 x 를 돌려준다."""
        left = (frame.width - step - self.font.width(title)) // 2
        self.font.draw(frame, left + step, 0, title, rgb)
        return left
