import math

from pi_led.gfx.color import hsv, scale
from pi_led.gfx.frame import splat
from pi_led.gfx.sprite import blit
from .base import SteppedScene

_BIG = ['...oo....', 't..oooo..', 'tt.ooooe.', 'ttooooooo', 'tt.ssssm.', 't..ssss..']
_SMALL = ['t.oo.', 'ttoeo', 't.ss.']


class Aquarium(SteppedScene):
    """물고기, 공기 방울, 흔들리는 수초."""

    name = 'aquarium'
    title = 'Aquarium'

    def reset(self):
        super().reset()
        r = self.rng.random
        w, h = self.width, self.height
        self.fish = []           # [x, 기준 y, 속도, 색상, 모양, 위상]
        for i in range(max(3, w * h // 420)):
            shape = _BIG if i < 2 else _SMALL
            speed = (4 + r() * 8) * (1 if i % 2 else -1)
            y = 1 + r() * max(1, h - 10 - len(shape))
            hue = (0.06, 0.95, 0.14, 0.8, 0.33)[i % 5]
            self.fish.append([r() * w, y, speed, hue, shape, r() * 6.3])
        self.bubbles = [[r() * w, r() * h, 3 + r() * 5] for _ in range(max(5, w // 8))]
        self.weeds = [(int(w * p), int(h * (0.25 + r() * 0.3)), r() * 6.3)
                      for p in (0.08, 0.17, 0.55, 0.83, 0.92)]
        self.water = bytearray()
        for y in range(h):
            k = y / float(h)
            self.water += bytes((0, int(14 - 9 * k), int(40 - 26 * k))) * w

    def step(self):
        dt = 1.0 / self.STEP_HZ
        for f in self.fish:
            f[0] += f[2] * dt
            f[5] += dt * 2.2
            margin = len(f[4][0]) + 6
            if f[0] > self.width + margin:
                f[0] = -margin
            elif f[0] < -margin:
                f[0] = self.width + margin
        for b in self.bubbles:
            b[1] -= b[2] * dt
            if b[1] < -1:
                b[0], b[1] = self.rng.random() * self.width, float(self.height)

    def render(self, frame, elapsed_ms, snapshot):
        self.advance(elapsed_ms)
        frame.buf[:] = self.water
        t = self.steps / float(self.STEP_HZ)
        w, h = self.width, self.height
        frame.rect(0, h - 2, w, 2, (80, 60, 25))
        for x, tall, phase in self.weeds:
            for k in range(tall):
                bend = math.sin(t * 1.6 + phase + k * 0.45) * k * 0.22
                splat(frame.buf, w, h, x + bend, h - 3 - k, (20, 150 + k * 6 % 80, 40))
        for x, y, speed, hue, shape, phase in self.fish:
            body = hsv(hue, 0.95, 1.0)
            palette = {'o': body, 's': scale(body, 0.6), 't': hsv(hue + 0.08, 0.9, 0.75),
                       'e': (255, 255, 255), 'm': (90, 20, 20)}
            blit(frame, shape, palette, x, y + math.sin(phase) * 1.4 + 0.5, flip=speed < 0)
        for x, y, speed in self.bubbles:
            splat(frame.buf, w, h, x + math.sin(y * 0.6) * 0.8, y, (90, 170, 210))
