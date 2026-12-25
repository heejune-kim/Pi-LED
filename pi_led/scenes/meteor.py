from pi_led.gfx.color import hsv, scale
from pi_led.gfx.frame import splat_many
from .base import SteppedScene

_FADE = bytes(v * 218 // 256 for v in range(256))
_HUES = (0.58, 0.08, 0.83, 0.40)   # 청백, 주황, 자홍, 청록
_PALETTE_S = 9.0


class Meteor(SteppedScene):
    """대각선 유성. 꼬리 잔상, 불티, 깜빡이는 배경별. 속도는 초당 픽셀 단위."""

    name = 'meteor'
    title = 'Meteor'

    def reset(self):
        super().reset()
        r = self.rng.random
        self.trail = bytearray(self.width * self.height * 3)
        self.meteors = []   # [x, y, vx, vy, hue, size]
        self.sparks = []    # [x, y, vx, vy, life, hue]
        self.wait = 0.1
        count = max(8, self.width * self.height // 90)
        self.stars = [(int(r() * self.width), int(r() * self.height), r() * 6.0, 1.0 + r() * 2.0)
                      for _ in range(count)]

    def _hue(self):
        pos = self.steps / float(self.STEP_HZ) / _PALETTE_S
        k, f = int(pos), pos % 1.0
        a, b = _HUES[k % len(_HUES)], _HUES[(k + 1) % len(_HUES)]
        f = max(0.0, (f - 0.7) / 0.3)
        d = (b - a + 0.5) % 1.0 - 0.5
        return a + d * f

    def _spawn(self):
        r = self.rng.random
        speed = self.width * (0.45 + r() * 0.7)
        big = 1 if r() < 0.25 else 0
        x = r() * self.width * 1.3
        self.meteors.append([x, -2.0, -speed * 0.82, speed * (0.35 + r() * 0.2),
                             self._hue() + (r() - 0.5) * 0.08, big])

    def _plot(self, x, y, rgb):
        # 모아 두었다가 step 끝에 한 번에 찍는다(최댓값 혼합이라 순서 무관).
        self.points.append((x, y, rgb[0], rgb[1], rgb[2]))

    def step(self):
        dt = 1.0 / self.STEP_HZ
        r = self.rng.random
        self.points = []
        self.trail[:] = self.trail.translate(_FADE)
        self.wait -= dt
        if self.wait <= 0:
            self._spawn()
            self.wait = 0.15 + r() * 0.6
        flying = []
        for m in self.meteors:
            x0, y0 = m[0], m[1]
            m[0] += m[2] * dt
            m[1] += m[3] * dt
            body = hsv(m[4], 0.75, 1.0)
            # 한 스텝에 1픽셀 넘게 움직여도 꼬리가 끊기지 않게 중간점을 찍는다.
            for f in (0.0, 0.5):
                self._plot(x0 + (m[0] - x0) * f, y0 + (m[1] - y0) * f, body)
            head = hsv(m[4], 0.15, 1.0)
            self._plot(m[0], m[1], head)
            if m[5]:
                self._plot(m[0] + 1, m[1], scale(head, 0.8))
                self._plot(m[0], m[1] - 1, scale(head, 0.8))
            if r() < 0.12:
                self.sparks.append([m[0], m[1], (r() - 0.3) * 8, (r() - 0.5) * 10, 0.5, m[4]])
            if m[0] > -8 and m[1] < self.height + 8:
                flying.append(m)
        self.meteors = flying
        alive = []
        for s in self.sparks:
            s[4] -= dt
            if s[4] > 0:
                s[0] += s[2] * dt
                s[1] += s[3] * dt
                self._plot(s[0], s[1], hsv(s[5], 0.6, s[4] * 1.6))
                alive.append(s)
        self.sparks = alive[-80:]
        splat_many(self.trail, self.width, self.height, self.points)

    def render(self, frame, elapsed_ms, snapshot):
        self.advance(elapsed_ms)
        frame.buf[:] = self.trail
        t = self.steps / float(self.STEP_HZ)
        for x, y, phase, rate in self.stars:
            wave = abs(((t * rate + phase) % 2.0) - 1.0)
            v = int(12 + 55 * wave)
            frame.add(x, y, (v, v, v + 12))
