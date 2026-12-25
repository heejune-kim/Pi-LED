from pi_led.gfx.frame import splat_many
from .base import SteppedScene

_NEAR = 0.08


class Starfield(SteppedScene):
    """원근 별빛. 12초 주기로 순항 → 가속 → 워프 → 감속."""

    name = 'starfield'
    title = 'Starfield'

    def reset(self):
        super().reset()
        count = max(20, self.width * self.height // 20)
        self.stars = [self._spawn(_NEAR + self.rng.random() * (1 - _NEAR)) for _ in range(count)]
        self.speed = 0.15

    def _spawn(self, z):
        r = self.rng.random
        # [x, y, z, 이전 z, 색]
        tint = r()
        color = (150, 190, 255) if tint < 0.25 else (255, 215, 170) if tint > 0.85 else (255, 255, 255)
        return [r() * 2 - 1, r() * 2 - 1, z, z, color]

    def _target_speed(self):
        t = (self.steps / float(self.STEP_HZ)) % 12.0
        if t < 5:
            return 0.15
        if t < 7:
            return 0.15 + (t - 5) / 2 * 1.25
        if t < 9.5:
            return 1.4
        return max(0.15, 1.4 - (t - 9.5) / 1.5 * 1.25)

    def step(self):
        self.speed = self._target_speed()
        dz = self.speed / self.STEP_HZ
        for i, s in enumerate(self.stars):
            s[3] = s[2]
            s[2] -= dz
            if s[2] <= _NEAR or abs(s[0] / s[2]) > 1.2 or abs(s[1] / s[2]) > 1.2:
                self.stars[i] = self._spawn(1.0)

    def _project(self, x, y, z):
        cx, cy = (self.width - 1) / 2.0, (self.height - 1) / 2.0
        return cx + x / z * cx, cy + y / z * cy

    def render(self, frame, elapsed_ms, snapshot):
        self.advance(elapsed_ms)
        frame.clear()
        warp = max(0.0, (self.speed - 0.15) / 1.25)
        points = []
        for x, y, z, prev, color in self.stars:
            b = min(1.0, 0.3 + (1 - z) * 1.2)
            x1, y1 = self._project(x, y, z)
            # 워프 때는 지나온 궤적을 길게 그린다.
            tail_z = min(1.0, z + (prev - z) * (1 + warp * 5))
            x0, y0 = self._project(x, y, tail_z)
            n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1 if warp > 0.05 else 1
            for k in range(1, n + 1):
                f = k / float(n)
                level = b * f
                points.append((x0 + (x1 - x0) * f, y0 + (y1 - y0) * f,
                               color[0] * level, color[1] * level, color[2] * level))
        splat_many(frame.buf, self.width, self.height, points)
