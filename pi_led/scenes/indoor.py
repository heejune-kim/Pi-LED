"""실내 온습도 화면. 값은 info.indoor 가 만든다."""
from pi_led.gfx import kfont
from .page import InfoPage, draw_bitmap
from .weather import temp_color

_HOUSE = ('....#....', '...###...', '..#####..', '.#######.', '#########', '.##...##.',
          '.##...##.')
class Indoor(InfoPage):
    name = 'indoor'
    title = 'Indoor'

    def __init__(self, width, height, seed=0, info=None):
        self.info = info or {'temp': 23.0, 'humidity': 45.0}
        self.big = kfont.load(11)
        super().__init__(width, height, seed)

    def draw(self, frame, t, snapshot):
        left = self.header(frame, '실내', 12)
        draw_bitmap(frame, left, 1, _HOUSE, (255, 150, 60))
        if int(t / 0.6) % 2:                          # 창문 불빛이 깜빡인다
            frame.rect(left + 3, 6, 3, 2, (255, 220, 0))
        temp, humidity = self.info['temp'], self.info['humidity']
        self.big.center(frame, 11, '%.1f℃' % temp, temp_color(temp))
        color = (255, 170, 60) if humidity <= 30 else (90, 150, 255) if humidity >= 70 else (120, 220, 255)
        self.font.center(frame, 23, '습도 %.0f%%' % humidity, color)
