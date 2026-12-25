from pi_led.gfx.frame import splat
from .base import SteppedScene

_FADE = bytes(v * 226 // 256 for v in range(256))


class Matrix(SteppedScene):
    """초록 글자비. 머리는 밝고 꼬리는 서서히 사라진다."""

    name = 'matrix'
    title = 'Digital Rain'

    def reset(self):
        super().reset()
        self.trail = bytearray(self.width * self.height * 3)
        self.drops = [self._drop(x, True) for x in range(0, self.width, 2)]

    def _drop(self, x, start=False):
        r = self.rng.random
        y = -r() * self.height * (1.5 if start else 0.8)
        return [x + (1 if r() < 0.5 else 0), y, self.height * (0.3 + r() * 0.8)]

    def step(self):
        self.trail[:] = self.trail.translate(_FADE)
        for i, d in enumerate(self.drops):
            d[1] += d[2] / self.STEP_HZ
            if d[1] > self.height + 2:
                self.drops[i] = self._drop(i * 2)
                continue
            splat(self.trail, self.width, self.height, d[0], d[1] - 1, (0, 200, 60))
            splat(self.trail, self.width, self.height, d[0], d[1], (170, 255, 190))

    def render(self, frame, elapsed_ms, snapshot):
        self.advance(elapsed_ms)
        frame.buf[:] = self.trail
