from pi_led.gfx import font, kfont
from pi_led.gfx.color import hsv, scale
from .base import Scene

_DAYS = '월화수목금토일'


class DigitalClock(Scene):
    """HH:MM:SS, 날짜, 요일. snapshot.now(표시 시간대)를 그대로 그린다."""

    name = 'clock'
    title = 'Digital Clock'

    def reset(self):
        super().reset()
        self.cache = (None, b'')
        self.korean = kfont.load(9)

    def render(self, frame, elapsed_ms, snapshot):
        # 초가 바뀔 때만 다시 그린다.
        key = (snapshot.now.replace(microsecond=0), frame.width, frame.height)
        if key != self.cache[0]:
            self._draw(frame, snapshot.now)
            self.cache = (key, bytes(frame.buf))
        else:
            frame.buf[:] = self.cache[1]
        self._bar(frame, snapshot.now)

    def _digits_x(self, frame):
        """'오전 ' 과 숫자를 합친 폭을 가운데에 둔다."""
        label = self.korean.width('오전') + 2
        span = font.text_width('00:00:00', font.DIGITS)
        return max(0, (frame.width - span - label) // 2) + label

    def _bar(self, frame, now):
        """1분에 한 번 차오르는 막대. 끝 픽셀의 밝기로 픽셀 사이를 표현한다."""
        span = font.text_width('00:00:00', font.DIGITS)
        x = self._digits_x(frame)
        y = max(0, (frame.height - 29) // 2) + 16
        rgb = hsv((now.minute % 60) / 60.0, 0.8, 1.0)
        length = span * (now.second + now.microsecond / 1e6) / 60.0
        frame.rect(x, y, span, 1, (25, 25, 40))
        frame.rect(x, y, int(length), 1, rgb)
        frame.set(x + int(length), y, scale(rgb, (length % 1.0) ** 0.6))

    def _draw(self, frame, now):
        frame.clear()
        hhmmss = '%02d:%02d:%02d' % (now.hour % 12 or 12, now.minute, now.second)
        ampm = '오전' if now.hour < 12 else '오후'
        w, h = self.width, self.height
        top = max(0, (h - 29) // 2)
        weekend = now.weekday() >= 5
        date = '%d월%d일 %s' % (now.month, now.day, _DAYS[now.weekday()])

        x = self._digits_x(frame)
        self.korean.draw(frame, x - self.korean.width(ampm) - 2, top + 3, ampm, (150, 210, 255))
        font.draw_text(frame, x, top + 1, hhmmss, (255, 245, 220), font.DIGITS, sy=2)

        self.korean.center(frame, top + 20, date, (255, 110, 100) if weekend else (90, 190, 255))
