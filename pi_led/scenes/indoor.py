"""실내 온습도 화면. 값은 info.indoor 가 만든다."""
from pi_led.gfx import kfont
from .base import Scene
from .weather import temp_color

_HOUSE = ('....#....', '...###...', '..#####..', '.#######.', '#########', '.##...##.',
          '.##...##.')


class Indoor(Scene):
    name = 'indoor'
    title = 'Indoor'

    def __init__(self, width, height, seed=0, info=None):
        self.info = info or {'temp': 23.0, 'humidity': 45.0}
        self.small, self.big = kfont.load(9), kfont.load(11)
        super().__init__(width, height, seed)

    def render(self, frame, elapsed_ms, snapshot):
        frame.clear()
        left = (frame.width - 12 - self.small.width('실내')) // 2
        for y, row in enumerate(_HOUSE):
            for x, c in enumerate(row):
                if c == '#':
                    frame.set(left + x, 1 + y, (255, 150, 60))
        if int(elapsed_ms / 600) % 2:                 # 창문 불빛이 깜빡인다
            frame.rect(left + 3, 6, 3, 2, (255, 220, 0))
        self.small.draw(frame, left + 12, 0, '실내', (255, 255, 255))
        temp, humidity = self.info['temp'], self.info['humidity']
        self.big.center(frame, 11, '%.1f℃' % temp, temp_color(temp))
        color = (255, 170, 60) if humidity <= 30 else (90, 150, 255) if humidity >= 70 else (120, 220, 255)
        self.small.center(frame, 23, '습도 %.0f%%' % humidity, color)
