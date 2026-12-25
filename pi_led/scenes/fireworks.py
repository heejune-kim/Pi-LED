import math

from pi_led.gfx.color import hsv, scale
from pi_led.gfx.frame import splat_many
from .base import SteppedScene

_FADE = bytes(v * 205 // 256 for v in range(256))
_MAX_PARTICLES = 320


class Fireworks(SteppedScene):
    """발사 → 폭발 → 중력·감속 → 밝기 감쇠. 잔상은 별도 버퍼를 감쇠해 만든다."""

    name = 'fireworks'
    title = 'Fireworks'

    def reset(self):
        super().reset()
        self.trail = bytearray(self.width * self.height * 3)
        self.rockets = []      # [x, y, vx, vy, hue]
        self.particles = []    # [x, y, vx, vy, life, max_life, rgb]
        self.next_launch = 5
        self.flashes = []

    def _launch(self):
        r = self.rng.random
        x = self.width * (0.15 + r() * 0.7)
        apex = self.height * (0.15 + r() * 0.3)
        vy = -math.sqrt(2 * self._gravity() * (self.height - apex))
        self.rockets.append([x, float(self.height - 1), (r() - 0.5) * 6, vy, r()])

    def _gravity(self):
        return self.height * 0.75

    def _explode(self, x, y, hue):
        r = self.rng.random
        count = 40 + int(r() * 35)
        second = hue + 0.33 if r() < 0.35 else hue
        power = self.height * (0.45 + r() * 0.35)
        for i in range(count):
            a = 2 * math.pi * (i + r()) / count
            v = power * (0.45 + r() * 0.55)
            life = 0.8 + r() * 0.9
            rgb = hsv(hue if i % 2 else second, 0.55 + r() * 0.45, 1.0)
            self.particles.append([x, y, math.cos(a) * v, math.sin(a) * v, life, life, rgb])
        del self.particles[:-_MAX_PARTICLES]
        self.flashes.append((x, y))

    def _plot(self, x, y, rgb):
        # 모아 두었다가 step 끝에 한 번에 찍는다(최댓값 혼합이라 순서 무관).
        self.points.append((x, y, rgb[0], rgb[1], rgb[2]))

    def step(self):
        dt = 1.0 / self.STEP_HZ
        g = self._gravity()
        self.points = []
        self.trail[:] = self.trail.translate(_FADE)
        self.flashes = []
        self.next_launch -= 1
        if self.next_launch <= 0:
            self._launch()
            self.next_launch = 20 + int(self.rng.random() * 55)
        flying = []
        for rk in self.rockets:
            rk[0] += rk[2] * dt
            rk[1] += rk[3] * dt
            rk[3] += g * dt
            if rk[3] >= -2.0:
                self._explode(rk[0], rk[1], rk[4])
            else:
                flying.append(rk)
                self._plot(rk[0], rk[1], (255, 190, 110))
        self.rockets = flying
        alive = []
        for p in self.particles:
            p[4] -= dt
            if p[4] <= 0:
                continue
            p[2] *= 0.97
            p[3] = p[3] * 0.97 + g * 0.6 * dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            alive.append(p)
            k = p[4] / p[5]
            if k > 0.25 or self.rng.random() < 0.6:    # 사라지기 직전 반짝임
                self._plot(p[0], p[1], scale(p[6], math.sqrt(k)))
        self.particles = alive
        for x, y in self.flashes:
            self._plot(x, y, (255, 255, 255))
        splat_many(self.trail, self.width, self.height, self.points)

    def render(self, frame, elapsed_ms, snapshot):
        self.advance(elapsed_ms)
        frame.buf[:] = self.trail
