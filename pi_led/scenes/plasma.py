import math

from pi_led.gfx import accel
from pi_led.gfx.color import gradient
from .base import Scene

# 1024 단계 위상으로 프레임당 이동량을 고르게 한다.
_SIN = [int(round(127 * math.sin(2 * math.pi * i / 1024))) for i in range(1024)]

_PALETTES = [
    gradient([(10, 0, 60), (0, 90, 200), (0, 220, 180), (240, 250, 255), (90, 30, 180)]),
    gradient([(40, 0, 0), (200, 20, 0), (255, 140, 0), (255, 230, 80), (150, 0, 60)]),
    gradient([(0, 20, 10), (0, 120, 40), (160, 230, 0), (0, 180, 140), (0, 40, 90)]),
    gradient([(60, 0, 80), (255, 0, 140), (255, 110, 90), (60, 0, 200), (0, 200, 255)]),
]


class Plasma(Scene):
    """네 개의 파동을 합성하고 8초마다 팔레트를 교차 전환한다."""

    name = 'plasma'
    title = 'Plasma'
    PALETTE_MS = 8000
    FADE_MS = 2000

    def reset(self):
        super().reset()
        w, h = self.width, self.height
        self.offsets = [int(self.rng.random() * 256) for _ in range(4)]
        self.r1 = [int(math.hypot(x - w * 0.3, y - h * 0.4) * 36)
                   for y in range(h) for x in range(w)]
        self.r2 = [int(math.hypot(x - w * 0.75, y - h * 0.65) * 24)
                   for y in range(h) for x in range(w)]
        np = accel.np
        if np is not None:
            self.ys, self.xs = np.indices((h, w))
            self.a1 = np.array(self.r1).reshape(h, w)
            self.a2 = np.array(self.r2).reshape(h, w)
            self.sin = np.array(_SIN, np.int32)

    def _palette(self, t):
        k = t // self.PALETTE_MS
        current = _PALETTES[k % len(_PALETTES)]
        left = self.PALETTE_MS - t % self.PALETTE_MS
        if left >= self.FADE_MS:
            return [bytes(c) for c in current]
        following = _PALETTES[(k + 1) % len(_PALETTES)]
        f = (self.FADE_MS - left) * 256 // self.FADE_MS
        return [bytes((a[0] + (b[0] - a[0]) * f // 256,
                       a[1] + (b[1] - a[1]) * f // 256,
                       a[2] + (b[2] - a[2]) * f // 256))
                for a, b in zip(current, following)]

    def render(self, frame, elapsed_ms, snapshot):
        t = int(elapsed_ms)
        lut = self._palette(t)
        o1, o2, o3, o4 = self.offsets
        t1, t2 = o1 * 4 + t * 2 // 7, o2 * 4 - t * 4 // 19
        t3, t4 = o3 * 4 + t * 4 // 23, o4 * 4 - t * 4 // 31
        np = accel.np
        if np is not None:
            sin, xs, ys = self.sin, self.xs, self.ys
            v = (sin[(xs * 28 + t1) & 1023] + sin[(ys * 44 + t2) & 1023]
                 + sin[(xs * 16 + ys * 20 + t3 + self.a2) & 1023] + sin[(self.a1 + t4) & 1023])
            table = np.frombuffer(b''.join(lut), np.uint8).reshape(256, 3)
            frame.buf[:] = table[((v >> 1) + (t >> 6)) & 255].tobytes()
            return
        sin, r1, r2 = _SIN, self.r1, self.r2
        cols = [sin[(x * 28 + t1) & 1023] for x in range(self.width)]
        parts = []
        append = parts.append
        i = 0
        for y in range(self.height):
            row = sin[(y * 44 + t2) & 1023]
            diag = y * 20 + t3
            for x in range(self.width):
                v = cols[x] + row + sin[(x * 16 + diag + r2[i]) & 1023] + sin[(r1[i] + t4) & 1023]
                append(lut[((v >> 1) + (t >> 6)) & 255])
                i += 1
        frame.buf[:] = b''.join(parts)
