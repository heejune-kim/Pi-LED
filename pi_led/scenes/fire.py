from pi_led.gfx import accel
from .base import SteppedScene


def _color(h):
    return (min(255, h * 3), max(0, min(255, h * 3 - 220)), max(0, min(255, h * 4 - 760)))


_PALETTE = [bytes(_color(h)) for h in range(256)]


class Fire(SteppedScene):
    """아래에서 타오르는 불꽃. 열을 위로 퍼뜨리며 식힌다."""

    name = 'fire'
    title = 'Fire'
    STEP_HZ = 30

    def reset(self):
        super().reset()
        w, h = self.width, self.height
        self.cool = max(1, 288 // h)
        self.heat = bytearray(w * (h + 2))       # 아래 두 줄은 불씨
        self.flare = [0.0] * w

    def step(self):
        w, rows = self.width, self.height + 2
        r = self.rng.random
        if r() < 0.3:                            # 가끔 크게 타오르는 지점
            self.flare[int(r() * w)] = 1.0
        base = bytearray(w * 2)
        for x in range(w):
            self.flare[x] *= 0.9
            base[x] = base[w + x] = min(255, int(90 + r() * 120 + self.flare[x] * 160))
        cool = self.cool
        np = accel.np
        if np is not None:
            old = np.frombuffer(bytes(self.heat), np.uint8).reshape(rows, w).astype(np.int32)
            below = old[1:-1]
            total = (np.roll(below, 1, 1) + below + np.roll(below, -1, 1) + old[2:])
            new = np.maximum(total // 4 - cool, 0).astype(np.uint8)
            self.heat[:w * (rows - 2)] = new.tobytes()
        else:
            old = bytes(self.heat)
            for y in range(rows - 2):
                a, b = (y + 1) * w, (y + 2) * w
                for x in range(w):
                    v = (old[a + (x - 1) % w] + old[a + x] + old[a + (x + 1) % w] + old[b + x]) // 4 - cool
                    self.heat[y * w + x] = v if v > 0 else 0
        self.heat[w * (rows - 2):] = base

    def render(self, frame, elapsed_ms, snapshot):
        self.advance(elapsed_ms)
        heat = self.heat[:self.width * self.height]
        frame.buf[:] = b''.join([_PALETTE[h] for h in heat])
