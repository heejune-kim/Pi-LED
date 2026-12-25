import math

from pi_led.gfx import text
from pi_led.gfx.frame import Frame, splat
from .base import Scene
from .fireworks import Fireworks


class Greeting(Scene):
    """행사 인사말. background: fireworks, moon, snow."""

    name = 'greeting'
    title = 'Greeting'

    def __init__(self, width, height, seed=0, message='', color='yellow', background='fireworks'):
        self.message, self.color, self.background = message, text.parse_color(color), background
        self.layout = text.Layout(message, width, height)
        self.lines = self.layout.lines
        self.fireworks = Fireworks(width, height, seed) if background == 'fireworks' else None
        super().__init__(width, height, seed)

    def reset(self):
        super().reset()
        if self.fireworks:
            self.fireworks.reset()
        r = self.rng.random
        self.dots = [(r() * self.width, r() * self.height, 3 + r() * 6) for _ in range(40)]

    def render(self, frame, elapsed_ms, snapshot):
        t = elapsed_ms / 1000.0
        w, h = self.width, self.height
        frame.clear()
        if self.fireworks:
            self.fireworks.render(frame, elapsed_ms, snapshot)
            frame.buf[:] = frame.buf.translate(bytes(v * 6 // 10 for v in range(256)))
        elif self.background == 'moon':
            cx, cy, radius = w - 11, 8, 7
            for y in range(cy - radius - 1, cy + radius + 2):
                for x in range(cx - radius - 1, cx + radius + 2):
                    k = max(0.0, min(1.0, radius + 0.5 - math.hypot(x - cx, y - cy)))
                    if k:
                        shade = k * (0.75 if (x * 7 + y * 3) % 11 == 0 else 1.0)
                        frame.set(x, y, (int(230 * shade), int(200 * shade), int(90 * shade)))
        else:
            for x, y, speed in self.dots:
                splat(frame.buf, w, h, (x + math.sin(t + y)) % w, (y + t * speed) % h,
                      (120, 130, 170))
        # 배경 위에서 읽히도록 글자 주위를 먼저 어둡게 한다.
        glyphs = Frame(w, h)
        self.layout.draw(glyphs, elapsed_ms, self.color)
        lit = [i for i in range(0, len(glyphs.buf), 3) if any(glyphs.buf[i:i + 3])]
        for i in lit:
            x, y = i // 3 % w, i // 3 // w
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                frame.set(x + dx, y + dy, (0, 0, 0))
        for i in lit:
            frame.set(i // 3 % w, i // 3 // w, glyphs.buf[i:i + 3])
