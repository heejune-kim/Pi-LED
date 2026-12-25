import math

from pi_led.gfx import font
from pi_led.gfx.color import hsv
from pi_led.gfx.frame import splat
from .base import SteppedScene


class Snow(SteppedScene):
    """눈 내리는 밤의 트리. 전구가 색을 바꾸며 반짝인다."""

    name = 'snow'
    title = 'Snowy Tree'

    def reset(self):
        super().reset()
        r = self.rng.random
        w, h = self.width, self.height
        self.flakes = [[r() * w, r() * h, 2.5 + r() * 6, r() * 6.3]
                       for _ in range(max(12, w * h // 45))]
        self.lights = [(dx, dy, r()) for dy in range(3, self._tree_height() - 1, 3)
                       for dx in range(-dy // 2 + 1, dy // 2, 3)]

    def _tree_height(self):
        return max(8, self.height * 3 // 4)

    def step(self):
        dt = 1.0 / self.STEP_HZ
        for f in self.flakes:
            f[1] += f[2] * dt
            f[3] += dt * 1.7
            f[0] = (f[0] + math.sin(f[3]) * 2.5 * dt) % self.width
            if f[1] >= self.height - 1:
                f[0], f[1] = self.rng.random() * self.width, -1.0

    def render(self, frame, elapsed_ms, snapshot):
        self.advance(elapsed_ms)
        frame.clear()
        t = self.steps / float(self.STEP_HZ)
        w, h = self.width, self.height
        frame.rect(0, h - 2, w, 2, (110, 120, 150))
        cx, tall = w // 4, self._tree_height()
        top = h - 4 - tall
        for dy in range(tall):
            half = (dy % 6 + dy // 6 * 4) // 2 + (1 if dy else 0)
            frame.rect(cx - half, top + dy, half * 2 + 1, 1, (0, 70 + (dy % 6) * 12, 25))
        frame.rect(cx - 1, h - 4, 3, 2, (100, 55, 20))
        for dx, dy, phase in self.lights:
            if frame_has_tree(frame, cx + dx, top + dy):
                v = 0.35 + 0.65 * abs(math.sin(t * 2.0 + phase * 6.3))
                frame.set(cx + dx, top + dy, hsv(phase + int(t / 2) * 0.17, 1.0, v))
        star = int(180 + 75 * math.sin(t * 5))
        for dx, dy in ((0, 0), (-1, 1), (1, 1), (0, 1), (0, -1)):
            frame.set(cx + dx, top - 1 + dy, (star, star, 40))
        if w >= 48:
            x = w // 2 + (w // 2 - font.text_width('MERRY')) // 2
            font.draw_text(frame, x, h // 4 - 2, 'MERRY', (255, 60, 50))
            x = w // 2 + (w // 2 - font.text_width('XMAS')) // 2
            font.draw_text(frame, x, h // 4 + 5, 'XMAS', (60, 220, 90))
        for f in self.flakes:
            v = 90 + f[2] * 18
            splat(frame.buf, w, h, f[0], f[1], (v, v, min(255, v + 30)))


def frame_has_tree(frame, x, y):
    return 0 <= x < frame.width and 0 <= y < frame.height and frame.get(x, y)[1] >= 70
