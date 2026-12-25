from pi_led.gfx import accel
from pi_led.gfx.color import hsv
from .base import Scene

_LUT = [bytes(hsv(i / 1024.0)) for i in range(1024)]


class Rainbow(Scene):
    """수평 ↔ 대각선 그라데이션을 6초마다 부드럽게 전환하며 순환."""

    name = 'rainbow'
    title = 'Rainbow'

    def render(self, frame, elapsed_ms, snapshot):
        t = int(elapsed_ms)
        cycle = t % 12000
        # 0 = 수평, 256 = 대각선
        if cycle < 5000:
            mix = 0
        elif cycle < 6000:
            mix = (cycle - 5000) * 256 // 1000
        elif cycle < 11000:
            mix = 256
        else:
            mix = (12000 - cycle) * 256 // 1000
        shift = t // 4                  # 1024 단계 = 한 바퀴
        w, h = self.width, self.height
        # 행 기울기는 1/256 정밀도를 유지해 전환이 계단지지 않게 한다.
        rows = [(y * mix * 1024 // (2 * h)) >> 8 for y in range(h)]
        np = accel.np
        if np is not None:
            ys, xs = np.indices((h, w))
            table = np.frombuffer(b''.join(_LUT), np.uint8).reshape(1024, 3)
            index = shift + np.array(rows)[ys] + xs * 1024 // w
            frame.buf[:] = table[index & 1023].tobytes()
            return
        parts = []
        for y in range(h):
            base = shift + rows[y]
            parts.extend(_LUT[(base + x * 1024 // w) & 1023] for x in range(w))
        frame.buf[:] = b''.join(parts)
