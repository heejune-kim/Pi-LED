from pi_led.gfx import font
from .base import Scene

RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
WHITE = (255, 255, 255)


class Calibration(Scene):
    """4초 간격: 방향·좌표 → R → G → B → 회색 계단."""

    name = 'calibration'
    title = 'Color Calibration'
    PHASE_MS = 4000
    PHASES = 5

    def render(self, frame, elapsed_ms, snapshot):
        phase = int(elapsed_ms // self.PHASE_MS) % self.PHASES
        frame.clear()
        if phase == 0:
            self._layout(frame)
        elif phase <= 3:
            rgb, label = ((RED, 'RED'), (GREEN, 'GREEN'), (BLUE, 'BLUE'))[phase - 1]
            frame.rect(0, 0, self.width, self.height, rgb)
            w = font.text_width(label)
            x, y = (self.width - w) // 2, (self.height - 5) // 2
            frame.rect(x - 2, y - 2, w + 4, 9, (0, 0, 0))
            font.draw_text(frame, x, y, label, WHITE)
        else:
            self._gray(frame)

    def _layout(self, frame):
        w, h = self.width, self.height
        # 모서리: 좌상 R, 우상 G, 좌하 B, 우하 W
        for x, y, rgb in ((0, 0, RED), (w - 3, 0, GREEN), (0, h - 3, BLUE), (w - 3, h - 3, WHITE)):
            frame.rect(x, y, 3, 3, rgb)
        font.draw_text(frame, 4, 1, 'TL', WHITE)
        for i, (label, rgb) in enumerate((('R', RED), ('G', GREEN), ('B', BLUE), ('W', WHITE))):
            x = w // 2 - 15 + i * 8
            frame.rect(x, h // 2 - 7, 6, 6, rgb)
            font.draw_text(frame, x + 1, h // 2 + 1, label, rgb)
        for x in range(0, w, 8):          # 8픽셀 눈금
            frame.set(x, h - 5, (90, 90, 90))
        for y in range(0, h, 8):          # 1/16 스캔 확인용 행 눈금
            frame.set(w - 5, y, (90, 90, 90))
        frame.set(w // 2, h // 2 + 8, WHITE)

    def _gray(self, frame):
        steps = 8
        for i in range(steps):
            v = i * 255 // (steps - 1)
            x0, x1 = i * self.width // steps, (i + 1) * self.width // steps
            frame.rect(x0, 0, x1 - x0, self.height // 2, (v, v, v))
        for x in range(self.width):
            v = x * 255 // max(self.width - 1, 1)
            frame.rect(x, self.height // 2 + 1, 1, self.height - self.height // 2 - 1, (v, v, v))
