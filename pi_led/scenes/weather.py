from pi_led.gfx import fit, kfont
from pi_led.gfx.frame import Frame
from .base import Scene


def _temp_color(t):
    if t <= 0:
        return (90, 170, 255)
    if t < 18:
        return (120, 230, 200)
    if t < 27:
        return (255, 200, 80)
    return (255, 90, 60)


class Weather(Scene):
    """지역·날씨, 온도, 습도. 값은 snapshot.data['weather']."""

    name = 'weather'
    title = 'Weather'

    def reset(self):
        super().reset()
        self.small = kfont.load(9)

    def render(self, frame, elapsed_ms, snapshot):
        from pi_led.info.weather import describe
        frame.clear()
        info = snapshot.data.get('weather')
        if not info:
            self.small.center(frame, 6, '날씨 정보', (150, 150, 170))
            self.small.center(frame, 17, '연결 대기', (150, 150, 170))
            return
        # 넉넉한 캔버스에 그린 뒤 실제 켜진 줄을 화면 가운데에 놓는다.
        canvas = Frame(frame.width, frame.height + 16)
        self.small.center(canvas, 1, '%s %s' % (info['name'], describe(info['code'])),
                          (150, 150, 150) if info.get('stale') else (255, 255, 255))
        self.small.center(canvas, 12, '%.1f℃' % info['temp'], _temp_color(info['temp']))
        self.small.center(canvas, 22, '습도 %d%%' % info['humidity'], (80, 180, 255))
        fit.place(frame, canvas)
