"""비·눈 예보: 움직이는 그림, 언제부터 오고 언제 개는지. 소식이 없으면 해 그림과 안심 문구."""
from pi_led.gfx import kfont
from .base import Scene

_CLOUD = ('.....####.....', '...########...', '..###########.', '##############', '.############.')


class Forecast(Scene):
    """info: {'kind': '눈'|'비', 'title': str, 'lines': [두 줄]} (info.weather.forecast_info)."""

    name = 'forecast'
    title = 'Forecast'
    seconds = 5

    def __init__(self, width, height, seed=0, info=None):
        self.info = info or {'kind': '눈', 'title': '눈 소식', 'lines': ['오후 3시부터', '오후 7시 갬']}
        self.small = kfont.load(9)
        super().__init__(width, height, seed)

    def sun(self, frame, x, t):
        for y in range(10):
            for dx in range(14):
                d = ((dx - 6.5) ** 2 + (y - 4.5) ** 2) ** 0.5
                if d <= 2.9:
                    frame.set(x + dx, y, (255, 200, 40))
        rays = ((6, 0), (7, 0), (6, 9), (7, 9), (1, 4), (2, 4), (11, 4), (12, 4),
                (3, 1), (10, 1), (3, 8), (10, 8))
        dim = 1.0 if int(t * 2) % 2 == 0 else 0.55          # 햇살이 반짝인다
        for dx, y in rays:
            frame.set(x + dx, y, (int(255 * dim), int(170 * dim), 0))

    def icon(self, frame, x, t):
        if self.info['kind'] == '없음':
            self.sun(frame, x, t)
            return
        snow = self.info['kind'] == '눈'
        for y, row in enumerate(_CLOUD):
            for dx, c in enumerate(row):
                if c == '#':
                    frame.set(x + dx, y, (200, 205, 215) if snow else (130, 140, 165))
        for n, dx in enumerate((2, 5, 8, 11)):
            fall = int(t * (4 if snow else 10) + n * 1.7) % 4          # 구름 아래 4줄
            if snow:
                frame.set(x + dx + (fall % 2), 6 + fall, (255, 255, 255))
            else:
                frame.set(x + dx - fall // 2, 6 + fall, (60, 150, 255))
                frame.set(x + dx - fall // 2, 5 + fall, (30, 80, 160))

    def render(self, frame, elapsed_ms, snapshot):
        frame.clear()
        title = self.info['title']
        left = (frame.width - 14 - 3 - self.small.width(title)) // 2
        self.icon(frame, left, elapsed_ms / 1000.0)
        self.small.draw(frame, left + 17, 0, title, (255, 255, 255))
        first, second = self.info['lines']
        self.small.center(frame, 12, first, (255, 225, 120))
        self.small.center(frame, 22, second, (120, 210, 255))
