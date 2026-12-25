from pi_led.gfx.color import hsv
from pi_led.gfx.frame import splat_many
from .base import SteppedScene

_FADE = bytes(v * 190 // 256 for v in range(256))


class Balls(SteppedScene):
    """중력으로 튀는 색 공과 잔상."""

    name = 'balls'
    title = 'Bouncing Balls'

    def reset(self):
        super().reset()
        r = self.rng.random
        self.trail = bytearray(self.width * self.height * 3)
        self.balls = [[r() * (self.width - 3), r() * self.height * 0.5,
                       (8 + r() * 18) * (1 if i % 2 else -1), 0.0, hsv(i / 7.0)]
                      for i in range(7)]

    def step(self):
        dt = 1.0 / self.STEP_HZ
        gravity = self.height * 2.2
        floor, right = self.height - 3, self.width - 3
        self.trail[:] = self.trail.translate(_FADE)
        points = []
        for b in self.balls:
            b[3] += gravity * dt
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if b[0] < 0 or b[0] > right:
                b[0] = min(max(b[0], 0.0), float(right))
                b[2] = -b[2]
            if b[1] > floor:
                b[1] = float(floor)
                b[3] = -abs(b[3]) * 0.92
                if abs(b[3]) < self.height * 0.8:      # 다시 힘차게
                    b[3] = -self.height * (1.5 + self.rng.random() * 0.5)
            c = b[4]
            for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1), (2, 0.5), (0.5, 2), (-0.0, 0.5)):
                points.append((b[0] + dx * 0.9, b[1] + dy * 0.9, c[0], c[1], c[2]))
        splat_many(self.trail, self.width, self.height, points)

    def render(self, frame, elapsed_ms, snapshot):
        self.advance(elapsed_ms)
        frame.buf[:] = self.trail
