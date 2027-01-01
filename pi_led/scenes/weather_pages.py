"""날씨 덧붙임 화면: 습도, 오늘·내일 전망, 생활 안내. 내용은 info.outlook 이 만든다."""
import math

from pi_led.gfx import kfont
from pi_led.gfx.frame import Frame
from pi_led.info.outlook import comfort
from .page import InfoPage, draw_bitmap
from .weather import outlined

_ICONS = {
    'drop': ('....#....', '...###...', '..#####..', '.#######.', '.#######.', '.#######.',
             '..#####..'),
    'rain': ('...###...', '.#######.', '#########', '....#....', '....#....', '..#.#....',
             '..###....'),
    'snow': ('....#....', '.#..#..#.', '..#.#.#..', '#########', '..#.#.#..', '.#..#..#.',
             '....#....'),
    'cold': ('....#....', '.#..#..#.', '..#.#.#..', '#########', '..#.#.#..', '.#..#..#.',
             '....#....'),
    'hot': ('#...#...#', '.#.###.#.', '..#####..', '#########', '..#####..', '.#.###.#.',
            '#...#...#'),
    'swing': ('..#...#..', '.###..#..', '#.#.#.#..', '..#...#..', '..#.#.#.#', '..#..###.',
              '..#...#..'),
}
_COLORS = {'drop': (60, 150, 255), 'rain': (80, 160, 255), 'snow': (220, 235, 255),
           'cold': (110, 190, 255), 'hot': (255, 120, 40), 'swing': (255, 190, 60)}

# 그래프: 최고 숫자 1~5, 선 7~17, 최저 숫자 19~23, 비·눈 25, 시각 27~31. 날짜는 빈 쪽 위 모서리.
_TOP, _BOTTOM = 7, 17
MIN_SPAN = 10.0               # 세로축 최소 폭(℃). 작은 변화가 급변처럼 보이지 않게.
DRAW_S = 1.2
_SCALE = ((-10, (70, 110, 255)), (0, (90, 200, 255)), (10, (80, 230, 170)),
          (20, (210, 230, 60)), (27, (255, 160, 30)))
_DIGITS = {'0': '111101101101111', '1': '010110010010111', '2': '111001111100111',
           '3': '111001111001111', '4': '101101111001001', '5': '111100111001111',
           '6': '111100111101111', '7': '111001001001001', '8': '111101111101111',
           '9': '111101111001111', '-': '000000111000000'}


def draw_icon(frame, x, y, name):
    draw_bitmap(frame, x, y, _ICONS[name], _COLORS[name])


def line_color(t):
    for limit, rgb in _SCALE:
        if t <= limit:
            return rgb
    return (255, 60, 40)


def hour_x(hour):
    return int(round(min(23.0, hour) * 63 / 23.0))


def value_at(curve, hour):
    """[(시, 값)] 에서 hour 의 값(사이는 직선, 바깥은 끝 값)."""
    previous = curve[0]
    for point in curve:
        if point[0] >= hour:
            if point[0] == previous[0]:
                return point[1]
            k = (hour - previous[0]) / float(point[0] - previous[0])
            return previous[1] + (point[1] - previous[1]) * k
        previous = point
    return previous[1]


def _mini(frame, x, y, text, rgb=(120, 120, 130)):
    """3x5 숫자(시각 눈금과 최고·최저)."""
    for char in text:
        for i, bit in enumerate(_DIGITS[char]):
            if bit == '1':
                frame.set(x + i % 3, y + i // 3, rgb)
        x += 4


class WeatherPage(InfoPage):
    """날씨 덧붙임 화면의 공통 부분. 내용(info)은 info.outlook 이 만든다."""

    def __init__(self, width, height, seed=0, info=None):
        self.info = info or self.sample()
        super().__init__(width, height, seed)

    def sample(self):
        """info 없이 만들 때(미리보기·시험) 쓰는 예."""
        raise NotImplementedError


class HumidityPage(WeatherPage):
    name = 'humidity'
    title = 'Humidity'

    def sample(self):
        return {'humidity': 45}

    def draw(self, frame, t, snapshot):
        value = self.info['humidity']
        # 아래에서 습도만큼 차오르는 옅은 물결.
        level = frame.height - int(frame.height * value / 100.0 * min(1.0, t / 1.2))
        for x in range(frame.width):
            top = level + int(round(math.sin(x / 5.0 + t * 3)))
            for y in range(max(0, top), frame.height):
                frame.set(x, y, (0, 18, 55) if y > top else (20, 80, 160))
        text = Frame(frame.width, frame.height)      # 물결 위에서도 읽히게 따로 그려 얹는다
        draw_icon(text, self.header(text, '습도', 12), 1, 'drop')
        kfont.load(11).center(text, 11, '%d%%' % value, (120, 220, 255))
        self.font.center(text, 22, comfort(value), (255, 255, 255))
        outlined(frame, text)


class OutlookPage(WeatherPage):
    name = 'outlook'
    title = 'Outlook'

    def sample(self):
        return {'day': '오늘', 'curve': [(h, float(h % 12)) for h in range(24)], 'wet': [], 'now': None}

    def draw(self, frame, t, snapshot):
        """24시간 기온 그래프. 세로축은 그날 범위에 맞추고(최소 10℃ 폭), 색이 절대 온도를 알린다."""
        info = self.info
        curve = info['curve']
        temps = [v for _, v in curve]
        low, high = min(temps), max(temps)
        pad = max(0.0, MIN_SPAN - (high - low)) / 2
        floor, span = low - pad, high - low + 2 * pad

        def row(value):
            return int(round(_BOTTOM - (value - floor) / span * (_BOTTOM - _TOP)))

        for hour in (6, 12, 18):
            x = hour_x(hour)
            for y in range(_TOP, _BOTTOM + 1, 3):
                frame.set(x, y, (45, 45, 55))
            _mini(frame, x - (3 if hour > 9 else 1), 27, str(hour))
        if floor <= 0 <= floor + span:                       # 영하·영상이 갈리는 선
            for x in range(0, frame.width, 2):
                frame.set(x, row(0), (110, 110, 130))
        now, previous = info.get('now'), None
        for x in range(int(63 * min(1.0, t / DRAW_S)) + 1):  # 왼쪽부터 그려진다
            hour = x * 23 / 63.0
            value = value_at(curve, hour)
            y, rgb = row(value), line_color(value)
            if now is not None and hour < now:               # 지난 시간은 어둡게
                rgb = tuple(c // 2 for c in rgb)
            ys = [y] if previous is None else range(min(y, previous), max(y, previous) + 1)
            for yy in ys:
                frame.set(x, yy, rgb)
            previous = y
        width = self.font.width(info['day'])
        # 날짜는 선이 더 낮은(비어 있는) 쪽 모서리에 둔다.
        left_peak = max(value_at(curve, h * 23 / 63.0) for h in range(width + 1))
        right_peak = max(value_at(curve, h * 23 / 63.0) for h in range(63 - width, 64))
        title = Frame(frame.width, frame.height)
        self.font.draw(title, 0 if left_peak <= right_peak else frame.width - width, 0,
                       info['day'], (255, 255, 255))
        outlined(frame, title)
        if t >= DRAW_S:
            # 최고 숫자는 선 위, 최저 숫자는 선 아래라 선과 겹치지 않는다.
            for pick, offset in ((max, -6), (min, 2)):
                hour, value = pick(curve, key=lambda p: p[1])
                text = '%d' % round(value)
                size = 4 * len(text) - 1
                x = min(max(0, hour_x(hour) - size // 2), frame.width - size)
                y = row(value) + offset
                frame.rect(x - 1, y, size + 2, 5, (0, 0, 0))      # 눈금 점 지우기
                _mini(frame, x, y, text, line_color(value))
        for hour, kind in info.get('wet', ()):               # 비·눈이 오는 시간
            for dx in range(3):
                frame.set(hour_x(hour) + dx, 25, (60, 140, 255) if kind == '비' else (230, 240, 255))
        if now is not None and int(t * 2) % 4 != 3:          # 지금 위치(깜빡임)
            x, y = hour_x(now), row(value_at(curve, now))
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                frame.set(x + dx, y + dy, (255, 255, 255))


class AdvicePage(WeatherPage):
    name = 'advice'
    title = 'Advice'

    def sample(self):
        return {'icon': 'cold', 'lines': ['많이 추워요', '장갑 챙기세요']}

    def draw(self, frame, t, snapshot):
        icon = self.info['icon']
        _particles(frame, t, icon)
        text = Frame(frame.width, frame.height)
        draw_icon(text, (frame.width - 9) // 2, 1 + int(t * 2) % 2, icon)
        first, second = self.info['lines']
        self.font.center(text, 12, first, (255, 225, 120))
        self.font.center(text, 22, second, (255, 255, 255))
        outlined(frame, text)


def _particles(frame, t, kind):
    """안내 내용에 맞는 어두운 배경 움직임: 눈, 비, 아지랑이, 물방울, 낙엽."""
    w, h = frame.width, frame.height
    for n in range(20):
        x = (n * 29 + 5) % w
        if kind in ('snow', 'cold'):
            y = int(t * 6 + n * 13) % h
            frame.set((x + int(round(math.sin(t * 2 + n)))) % w, y, (90, 100, 130))
        elif kind == 'rain':
            y = int(t * 26 + n * 13) % h
            frame.set(x, y, (20, 55, 120))
            frame.set(x, y + 1, (30, 80, 170))
        elif kind in ('hot', 'drop'):                       # 아래에서 올라간다
            y = h - 1 - int(t * (9 if kind == 'hot' else 5) + n * 13) % h
            frame.set((x + int(round(math.sin(t * 3 + n)))) % w, y,
                      (120, 45, 0) if kind == 'hot' else (20, 60, 130))
        elif kind == 'swing':
            y = int(t * 5 + n * 13) % h
            frame.set((x + int(t * 7)) % w, y, (110, 60, 10))
