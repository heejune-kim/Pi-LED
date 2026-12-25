"""지금 날씨: 하늘 배경 위에 지역·날씨, 기온, 체감온도. 값은 snapshot.data['weather']."""
from pi_led.gfx import kfont
from pi_led.gfx.frame import Frame
from . import sky
from .base import Scene


def temp_color(t):
    if t <= 0:
        return (110, 190, 255)
    if t < 18:
        return (130, 240, 200)
    if t < 27:
        return (255, 210, 90)
    return (255, 100, 70)


def outlined(frame, layer):
    """글자 층을 배경 위에 얹는다. 둘레 1px 은 검게, 그 바깥 1px 은 절반으로 어둡게 해서
    어떤 배경에서도 글자가 묻히지 않게 한다."""
    w, h = layer.width, layer.height
    lit = {(i // 3 % w, i // 3 // w): layer.buf[i:i + 3]
           for i in range(0, len(layer.buf), 3) if any(layer.buf[i:i + 3])}
    near = {(x + dx, y + dy) for x, y in lit for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    far = {(x + dx, y + dy) for x, y in near for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - near
    for x, y in far:
        if 0 <= x < w and 0 <= y < h:
            i = (y * w + x) * 3
            frame.buf[i:i + 3] = bytes(v // 2 for v in frame.buf[i:i + 3])
    for x, y in near:
        frame.set(x, y, (0, 0, 0))
    for (x, y), rgb in lit.items():
        frame.set(x, y, rgb)


class Weather(Scene):
    name = 'weather'
    title = 'Weather'

    def reset(self):
        super().reset()
        self.small, self.big = kfont.load(9), kfont.load(11)

    def text_layer(self, info, width, height):
        from pi_led.info.weather import describe
        layer = Frame(width, height)
        title = '%s %s' % (info['name'], describe(info['code']))
        if self.small.width(title) > width:
            title = describe(info['code'])
        self.small.center(layer, 1, title, (170, 170, 170) if info.get('stale') else (255, 255, 255))
        self.big.center(layer, 11, '%.1f℃' % info['temp'], temp_color(info['temp']))
        feels = info.get('feels', info['temp'])
        self.small.center(layer, 22, '체감 %.0f℃' % round(feels), temp_color(feels))
        return layer

    def render(self, frame, elapsed_ms, snapshot):
        frame.clear()
        info = snapshot.data.get('weather')
        if not info:
            self.small.center(frame, 6, '날씨 정보', (150, 150, 170))
            self.small.center(frame, 17, '연결 대기', (150, 150, 170))
            return
        now = snapshot.now
        when = sky.phase(now.strftime('%H:%M'), info.get('sun', {}).get(now.strftime('%Y-%m-%d')))
        sky.paint(frame, elapsed_ms / 1000.0, when, info['code'])
        outlined(frame, self.text_layer(info, frame.width, frame.height))
