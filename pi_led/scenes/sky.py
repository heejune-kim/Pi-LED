"""날씨 화면의 배경: 시간(낮·노을·밤)과 날씨에 따른 하늘과 지평선. 글자를 위해 어둡게 그린다."""
import math

_SKY = {  # (위, 아래)
    'day': ((0, 20, 70), (10, 60, 110)), 'dusk': ((30, 10, 60), (130, 50, 10)),
    'night': ((0, 0, 8), (4, 8, 30)), 'grey': ((18, 20, 28), (44, 48, 58)),
}
_STARS = ((3, 2), (11, 6), (19, 1), (27, 9), (38, 3), (45, 8), (60, 17), (2, 15), (55, 24), (8, 22))


def phase(now_hm, sun):
    """'day'|'dusk'|'night'. now_hm 은 'HH:MM', sun 은 (일출, 일몰)."""
    def minutes(text):
        return int(text[:2]) * 60 + int(text[3:5])
    rise, down = (minutes(t) for t in (sun or ('07:00', '18:00')))
    now = minutes(now_hm)
    if abs(now - rise) <= 40 or abs(now - down) <= 40:
        return 'dusk'
    return 'day' if rise < now < down else 'night'


def _disc(frame, cx, cy, radius, rgb, bite=None):
    for y in range(int(cy - radius) - 1, int(cy + radius) + 2):
        for x in range(int(cx - radius) - 1, int(cx + radius) + 2):
            if math.hypot(x - cx, y - cy) <= radius and not (
                    bite and math.hypot(x - bite[0], y - bite[1]) <= radius):
                frame.set(x, y, rgb)


def _cloud(frame, x, y, rgb):
    for dx, dy, r in ((3, 3, 2.3), (7, 2, 3.0), (11, 3, 2.2)):
        _disc(frame, x + dx, y + dy, r, rgb)


def paint(frame, t, when, code):
    """t: 장면 경과 초, when: 'day'|'dusk'|'night', code: WMO 날씨 코드."""
    w, h = frame.width, frame.height
    cloudy = code >= 3
    top, bottom = _SKY['grey' if cloudy and when != 'night' else when]
    for y in range(h):
        k = y / float(h - 1)
        frame.rect(0, y, w, 1, tuple(int(a + (b - a) * k) for a, b in zip(top, bottom)))
    if when == 'night':
        for n, (x, y) in enumerate(_STARS):
            level = 150 if not cloudy and int(t * 2 + n) % 5 else 60
            frame.set(x, y, (level, level, level))
    if code <= 2:                                   # 해 또는 달
        cx, cy = 6, 17
        if when == 'night':
            _disc(frame, cx, cy, 4.2, (170, 160, 90), bite=(cx + 2.6, cy - 1.6))
        else:
            if when == 'dusk':
                cy = 21
            _disc(frame, cx, cy, 3.6, (200, 120, 0) if when == 'dusk' else (210, 160, 0))
            if when == 'day':
                for i in range(8):
                    a = i * math.pi / 4 + t * 0.6
                    frame.set(int(round(cx + 5.6 * math.cos(a))), int(round(cy + 5.6 * math.sin(a))),
                              (170, 120, 0))
    if code >= 2:
        tone = (50, 55, 72) if when == 'night' else (80, 86, 100)
        for n, (base, y) in enumerate(((2, 9), (46, 14))):
            _cloud(frame, int(base + t * (1.5 + n)) % (w + 16) - 14, y, tone)
    snow = 71 <= code <= 77 or code in (85, 86)
    rain = 51 <= code <= 67 or 80 <= code <= 82 or code >= 95
    if snow or rain:
        for n in range(22):
            x = (n * 29) % w
            y = int(t * (7 if snow else 28) + n * 13) % (h - 3)
            if snow:
                frame.set((x + int(t + n) % 2) % w, y, (120, 125, 140))
            else:
                frame.set(x, y, (20, 60, 130))
                frame.set(x, y + 1, (30, 90, 180))
    ground = {'day': (10, 60, 20), 'dusk': (35, 18, 8), 'night': (2, 16, 12)}[when]
    if snow:
        ground = (70, 76, 90)
    for x in range(w):
        ridge = h - 3 + int(round(1.5 * math.sin(x / 9.0) + 0.8 * math.sin(x / 3.7)))
        for y in range(ridge, h):
            frame.set(x, y, ground)
