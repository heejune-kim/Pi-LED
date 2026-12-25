import math

from pi_led.gfx.frame import splat
from pi_led.gfx.sprite import blit
from .base import Scene

_OPEN = ['..yyyyy..', '.yyyyyyy.', 'yyyyyyy..', 'yyyyy....', 'yyy......',
         'yyyyy....', 'yyyyyyy..', '.yyyyyyy.', '..yyyyy..']
_SHUT = ['..yyyyy..', '.yyyyyyy.', 'yyyyyyyyy', 'yyyyyyyyy', 'yyyyyyyyy',
         'yyyyyyyyy', 'yyyyyyyyy', '.yyyyyyy.', '..yyyyy..']
_GHOST = ['..ggggg..', '.ggggggg.', 'gwwgggwwg', 'gwbgggwbg', 'ggggggggg',
          'ggggggggg', 'ggggggggg', 'ggggggggg', 'g.gg.gg.g']
_COLORS = [(255, 40, 40), (255, 130, 200), (0, 220, 255)]
_SPEED = 22.0


class Chomp(Scene):
    """점을 먹는 친구와 쫓아오는 유령. 지나갈 때마다 방향이 바뀌고 역할이 뒤집힌다."""

    name = 'chomp'
    title = 'Chomp Chase'

    def render(self, frame, elapsed_ms, snapshot):
        frame.clear()
        w, h = self.width, self.height
        t = elapsed_ms / 1000.0
        span = w + 50.0
        lap, pos = divmod(t * _SPEED, span)
        back = int(lap) % 2 == 1          # 돌아올 때는 유령이 파랗게 질려 도망간다
        y = h // 2 - 5
        hero = (w + 40 - pos) if back else (pos - 10)   # 유령까지 화면 밖에서 등장
        frame.rect(0, y - 3, w, 1, (20, 30, 160))
        frame.rect(0, y + 11, w, 1, (20, 30, 160))
        for x in range(3, w, 6):
            if (x < hero) if back else (x > hero + 8):
                splat(frame.buf, w, h, x, y + 4, (255, 200, 150))
        mouth = _OPEN if int(t * 9) % 2 else _SHUT
        blit(frame, mouth, {'y': (255, 220, 0)}, hero, y, flip=back)
        for i, color in enumerate(_COLORS):
            gx = hero - 14 - i * 11          # 갈 때는 뒤에서 쫓고, 올 때는 앞에서 달아난다
            if back:
                color = (30, 40, 255) if int(t * 4) % 2 or pos < span * 0.7 else (220, 220, 255)
            bob = int(math.sin(t * 8 + i * 2) > 0)
            blit(frame, _GHOST, {'g': color, 'w': (255, 255, 255), 'b': (0, 0, 200)},
                 gx, y + bob, flip=back)
