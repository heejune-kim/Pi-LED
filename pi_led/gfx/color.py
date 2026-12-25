def hsv(h, s=1.0, v=1.0):
    """h, s, v 는 0..1. (r, g, b) 0..255 반환."""
    h = (h % 1.0) * 6.0
    i = int(h)
    f = h - i
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r, g, b = ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))[i % 6]
    return int(r * 255 + 0.5), int(g * 255 + 0.5), int(b * 255 + 0.5)


def scale(rgb, k):
    k = 0.0 if k < 0 else 1.0 if k > 1 else k
    return int(rgb[0] * k), int(rgb[1] * k), int(rgb[2] * k)


def gradient(stops, size=256):
    """순환 팔레트. stops 는 RGB 목록이며 마지막은 처음으로 이어진다."""
    n = len(stops)
    out = []
    for i in range(size):
        pos = i * n / size
        k = int(pos)
        f = pos - k
        a, b = stops[k], stops[(k + 1) % n]
        out.append(tuple(int(a[c] + (b[c] - a[c]) * f) for c in range(3)))
    return out
