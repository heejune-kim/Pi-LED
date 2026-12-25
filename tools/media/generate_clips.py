"""직접 그리는 클립(무늬·파티클)과 이모지 합성 클립을 만든다(개발 PC 전용, NumPy 필요).

  python3 tools/media/generate_clips.py --count 900
같은 --seed 와 번호는 같은 결과를 낸다. 모든 움직임은 한 바퀴가 이어지게 만든다.
"""
import argparse
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools' / 'media'))
import record  # noqa: E402
from pi_led.scenes.media import HEADER, save  # noqa: E402

W, H, N, FRAME_MS = 64, 32, 100, 50
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
CX, CY = X - 31.5, Y - 15.5
TAU = 2 * np.pi


def palette(rng, stops=3, dark=False):
    """색상환에서 고른 색들을 잇는 256단계 순환 팔레트."""
    base = rng.random()
    hues = [(base + i * rng.uniform(0.08, 0.3)) % 1 for i in range(stops)]
    colors = [np.array([_hue(h, c) for c in (0, 1, 2)]) * 255 for h in hues]
    if dark:
        colors[0] = colors[0] * 0.05
    colors.append(colors[0])
    t = np.linspace(0, stops, 256, endpoint=False)
    i = t.astype(int)
    f = (t - i)[:, None]
    table = np.array(colors)
    return (table[i] * (1 - f) + table[i + 1] * f).astype(np.uint8)


def _hue(h, channel):
    return float(np.clip(abs((h * 6 + (0, 4, 2)[channel]) % 6 - 3) - 1, 0, 1))


def shade(pal, value):
    return pal[(np.asarray(value) * 256).astype(int) % 256]


# ── 무늬 ────────────────────────────────────────────────
def plasma(rng, p):
    pal = palette(rng)
    a, b, c = (rng.uniform(0.08, 0.3) for _ in range(3))
    for t in p:
        v = np.sin(X * a + t) + np.sin(Y * b - t) + np.sin((X + Y) * c + 2 * t)
        yield shade(pal, v / 6 + t / TAU)


def rings(rng, p):
    pal = palette(rng, dark=True)
    centers = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(4, 12)) for _ in range(rng.randint(2, 3))]
    for t in p:
        v = sum(np.sin(np.hypot(X - x, Y - y) / s * TAU - t * 2) for x, y, s in centers)
        yield shade(pal, v / (2 * len(centers)) + 0.5)


def tunnel(rng, p):
    pal = palette(rng)
    arms, twist, depth = rng.randint(3, 8), rng.uniform(-1.5, 1.5), rng.uniform(30, 90)
    r = np.hypot(CX, CY * 1.6) + 1
    a = np.arctan2(CY * 1.6, CX)
    light = np.clip(r / 24, 0, 1)[..., None]
    for t in p:
        z = depth / r
        v = np.floor((z + t / TAU * 6) % 2) * 0.35 + (a * arms / TAU + z * twist / 6 + t / TAU)
        yield (shade(pal, v) * light).astype(np.uint8)


def kaleido(rng, p):
    pal = palette(rng)
    folds, k = rng.randint(3, 9), rng.uniform(0.2, 0.6)
    r = np.hypot(CX, CY)
    a = np.abs((np.arctan2(CY, CX) * folds / TAU) % 1 - 0.5) * 2
    for t in p:
        v = np.sin(r * k - t * 2) + np.sin(a * 4 + t) + np.sin((r * a) * 0.3 + t)
        yield shade(pal, v / 6 + t / TAU)


def checker(rng, p):
    pal = palette(rng)
    size, zoom = rng.uniform(4, 10), rng.uniform(0.2, 0.6)
    way = rng.choice((-1, 1))
    for t in p:
        ang = t * way
        s = 1 + zoom * np.sin(t)
        u = (CX * np.cos(ang) - CY * np.sin(ang)) * s / size
        v = (CX * np.sin(ang) + CY * np.cos(ang)) * s / size
        cell = (np.floor(u) + np.floor(v)) % 2
        yield shade(pal, cell * 0.33 + np.hypot(CX, CY) / 90 + t / TAU)


def waves(rng, p):
    pal = palette(rng, 4)
    layers = [(rng.uniform(0.08, 0.3), rng.uniform(2, 5), rng.choice((-2, -1, 1, 2)), rng.uniform(0, TAU))
              for _ in range(4)]
    sky = (pal[0] * 0.12).astype(np.uint8)
    for t in p:
        img = np.empty((H, W, 3), np.uint8)
        img[:] = sky
        for n, (k, amp, speed, phase) in enumerate(layers):
            top = 10 + n * 5 + amp * np.sin(X[0] * k + t * speed + phase)
            img[Y >= top[None, :]] = pal[(n * 60) % 256]
        yield img


def metaballs(rng, p):
    pal = palette(rng, dark=True)
    balls = [(rng.uniform(8, 24), rng.uniform(4, 12), rng.choice((-2, -1, 1, 2)),
              rng.choice((-2, -1, 1, 2)), rng.uniform(0, TAU)) for _ in range(rng.randint(3, 6))]
    for t in p:
        v = sum(18 / ((CX - ax * np.cos(t * fx + ph)) ** 2 + (CY - ay * np.sin(t * fy + ph)) ** 2 + 4)
                for ax, ay, fx, fy, ph in balls)
        yield pal[(np.clip(v / 2.2, 0, 0.66) * 255).astype(int)]


# ── 파티클 ──────────────────────────────────────────────
def plot(img, x, y, color, size=1):
    """실수 좌표의 점들을 더해 그린다."""
    for dx in range(size):
        for dy in range(size):
            xi = (np.round(x).astype(int) + dx)
            yi = (np.round(y).astype(int) + dy)
            ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
            np.maximum.at(img, (yi[ok], xi[ok]), color[ok] if color.ndim > 1 else color)


def lissajous(rng, p):
    pal = palette(rng)
    fx, fy = rng.sample(range(1, 7), 2)
    phase, count = rng.uniform(0, TAU), rng.randint(1, 3)
    s = np.linspace(0, 1.6, 60)
    for t in p:
        img = np.zeros((H, W, 3), np.uint8)
        for c in range(count):
            a = t - s + c * TAU / count
            color = (shade(pal, s / 1.6 + c / count) * (1 - s / 1.7)[:, None]).astype(np.uint8)
            plot(img, 31.5 + 29 * np.sin(a * fx + phase), 15.5 + 14 * np.sin(a * fy), color)
        yield img


def spiral(rng, p):
    pal = palette(rng)
    arms, curl, way = rng.randint(2, 6), rng.uniform(2, 7), rng.choice((-1, 1))
    r = np.random.RandomState(rng.getrandbits(31))
    rad = r.random_sample(260) ** 0.7
    ang = r.randint(arms, size=260) * TAU / arms + rad * curl + r.normal(0, 0.15, 260)
    color = (shade(pal, rad) * (1.1 - rad * 0.5)[:, None]).clip(0, 255).astype(np.uint8)
    for t in p:
        a = ang + way * t
        img = np.zeros((H, W, 3), np.uint8)
        plot(img, 31.5 + 31 * rad * np.cos(a), 15.5 + 15 * rad * np.sin(a), color)
        yield img


def bars(rng, p):
    pal = palette(rng)
    width = rng.choice((2, 3, 4, 5))
    n = W // width
    f = [(rng.choice((1, 2, 3, 4)), rng.uniform(0, TAU), rng.uniform(0.3, 0.6)) for _ in range(n)]
    mirror = rng.random() < 0.5
    for t in p:
        img = np.zeros((H, W, 3), np.uint8)
        for i, (speed, phase, amp) in enumerate(f):
            level = 0.55 + amp * np.sin(t * speed + phase) * np.cos(t + phase * 2)
            h = max(1, int(level * (15 if mirror else 30)))
            color = shade(pal, i / n)
            x = slice(i * width, i * width + width - 1)
            if mirror:
                img[16 - h:16 + h, x] = color
            else:
                img[H - h:, x] = color
        yield img


def rain(rng, p):
    pal = palette(rng)
    r = np.random.RandomState(rng.getrandbits(31))
    count, length = rng.randint(30, 70), rng.randint(3, 9)
    x, y0 = r.randint(0, W, count).astype(float), r.random_sample(count)
    speed, slant = r.randint(1, 4, count), rng.choice((-8, 0, 0, 8))
    color = shade(pal, r.random_sample(count))
    up = rng.random() < 0.3
    for t in p:
        img = np.zeros((H, W, 3), np.uint8)
        for k in range(length):
            pos = (y0 + speed * t / TAU - k / 48.0 * (speed > 0)) % 1
            y = pos * (H + 8) - 4
            plot(img, (x + slant * pos) % W, H - 1 - y if up else y,
                 (color * (1 - k / length)).astype(np.uint8))
        yield img


def warp(rng, p):
    pal = palette(rng)
    r = np.random.RandomState(rng.getrandbits(31))
    count = rng.randint(60, 140)
    a, z0 = r.random_sample(count) * TAU, r.random_sample(count)
    color = (shade(pal, r.random_sample(count)) // 2 + 120).astype(np.uint8)
    laps, way, spin = rng.randint(1, 3), rng.choice((1, 1, -1)), rng.choice((0, 0, 1, -1))
    for t in p:
        img = np.zeros((H, W, 3), np.uint8)
        for trail in range(3):
            z = (z0 + way * laps * (t / TAU - trail * 0.012)) % 1
            d = z ** 2 * 40
            plot(img, 31.5 + d * np.cos(a + spin * t), 15.5 + d * np.sin(a + spin * t),
                 (color * (z * (1 - trail / 3))[:, None]).astype(np.uint8))
        yield img


def burst(rng, p):
    r = np.random.RandomState(rng.getrandbits(31))
    pal = palette(rng)
    shots = [(rng.uniform(10, 54), rng.uniform(6, 18), n / 5 + rng.uniform(0, 0.1),
              shade(pal, rng.random()), r.random_sample(70) * TAU, r.random_sample(70) ** 0.5)
             for n in range(5)]
    for t in p:
        img = np.zeros((H, W, 3), np.uint8)
        for x, y, start, color, a, sp in shots:
            age = (t / TAU - start) % 1
            if age < 0.4:
                k = age / 0.4
                d = sp * 18 * (1 - (1 - k) ** 2)
                plot(img, x + d * np.cos(a), y + d * np.sin(a) + 7 * k * k,
                     (color * np.ones((70, 1)) * (1 - k)).astype(np.uint8))
        yield img


# ── 이모지 합성 ─────────────────────────────────────────
def load_sprites(clip_dir):
    """이모지 클립의 좌우 32x32 를 잘라 움직이는 그림으로 쓴다."""
    sprites = []
    for path in sorted(clip_dir.glob('*.anim')):
        data = path.read_bytes()
        _, w, h, _, count = HEADER.unpack_from(data)
        frames = np.frombuffer(data, np.uint8, count * w * h * 3, HEADER.size).reshape(count, h, w, 3)
        for half in (frames[:, :, :32], frames[:, :, 32:]):
            if (half.max(axis=(0, 3)) > 40).mean() > 0.2:
                sprites.append(half)
    return sprites


def shrink(sprite, size):
    index = (np.arange(size) * 32 / size).astype(int)
    if size == 16:
        s = sprite.astype(np.uint16)
        return ((s[:, ::2, ::2] + s[:, 1::2, ::2] + s[:, ::2, 1::2] + s[:, 1::2, 1::2]) // 4).astype(np.uint8)
    return sprite[:, index][:, :, index]


def paste(img, sprite, x, y):
    h, w = sprite.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 < x1 and y0 < y1:
        part = sprite[y0 - y:y1 - y, x0 - x:x1 - x]
        mask = part.max(axis=2) > 24
        img[y0:y1, x0:x1][mask] = part[mask]


def backdrop(rng, p):
    """그림이 묻히지 않는 어두운 배경."""
    kind = rng.choice((plasma, rings, tunnel, waves, warp, rain, spiral, checker))
    for img in kind(rng, p):
        yield img // (2 if kind in (warp, rain, spiral) else 4)


def parade(rng, p, sprites):
    picks = rng.sample(sprites, 4)
    way, size = rng.choice((-1, 1)), rng.choice((16, 16, 24))
    step = size + 8
    small = [shrink(s, size) for s in picks]
    for n, (t, img) in enumerate(zip(p, backdrop(rng, p))):
        for i, s in enumerate(small):
            x = (i * step + way * t / TAU * step * 4) % (step * 4) - size
            paste(img, s[n % len(s)], x, (H - size) / 2 + 3 * np.sin(t * 4 + i * 2) * (size == 16))
        yield img


def bounce(rng, p, sprites):
    small = [shrink(s, 16) for s in rng.sample(sprites, rng.randint(2, 4))]
    moves = [(rng.uniform(0, 1), rng.uniform(0, 1), rng.choice((1, 2)), rng.choice((2, 3, 4)))
             for _ in small]
    for n, (t, img) in enumerate(zip(p, backdrop(rng, p))):
        for s, (px, py, vx, vy) in zip(small, moves):
            x = abs((px + vx * t / TAU) % 1 * 2 - 1) * (W - 16)
            y = abs((py + vy * t / TAU) % 1 * 2 - 1) * (H - 16)
            paste(img, s[n % len(s)], x, y)
        yield img


def shower(rng, p, sprites):
    s = shrink(rng.choice(sprites), 12)
    drops = [(rng.uniform(-4, 56), rng.random(), rng.choice((1, 1, 2))) for _ in range(9)]
    for n, (t, img) in enumerate(zip(p, backdrop(rng, p))):
        for x, y, v in drops:
            paste(img, s[n % len(s)], x + 3 * np.sin(t + y * 9), (y + v * t / TAU) % 1 * (H + 12) - 12)
        yield img


def orbit(rng, p, sprites):
    big, moon = rng.sample(sprites, 2)
    big, moon = shrink(big, 24), shrink(moon, 12)
    count, way = rng.randint(1, 3), rng.choice((-1, 1))
    for n, (t, img) in enumerate(zip(p, backdrop(rng, p))):
        spots = [(way * t + i * TAU / count) for i in range(count)]
        for a in [a for a in spots if np.sin(a) < 0]:
            paste(img, moon[n % len(moon)], 26 + 26 * np.cos(a), 10 + 9 * np.sin(a))
        paste(img, big[n % len(big)], 20, 4)
        for a in [a for a in spots if np.sin(a) >= 0]:
            paste(img, moon[n % len(moon)], 26 + 26 * np.cos(a), 10 + 9 * np.sin(a))
        yield img


def stage(rng, p, sprites):
    """큰 그림 하나가 배경 위에서 흔들리거나 지나간다."""
    s = rng.choice(sprites)
    mode = rng.choice(('sway', 'cross', 'hop'))
    for n, (t, img) in enumerate(zip(p, backdrop(rng, p))):
        x, y = 16.0, 0.0
        if mode == 'sway':
            x += 16 * np.sin(t)
        elif mode == 'cross':
            x = t / TAU * (W + 32) - 32
        else:
            y = -abs(np.sin(t * 3)) * 6 + 3
        paste(img, s[n % len(s)], x, y)
        yield img


PATTERNS = (plasma, rings, tunnel, kaleido, checker, waves, metaballs,
            lissajous, spiral, bars, rain, warp, burst)
COMPOSITES = (parade, bounce, shower, orbit, stage)


def make(number, seed, sprites):
    """번호에 따라 종류를 고르게 돌려 가며 만든다(무늬 5.5 : 합성 4.5)."""
    rng = random.Random(seed * 100003 + number)
    p = np.arange(N) * TAU / N
    if sprites and number % 20 >= 11:
        kind = COMPOSITES[(number // 20 * 9 + number % 20 - 11) % len(COMPOSITES)]
        frames = kind(rng, p, sprites)
    else:
        kind = PATTERNS[(number // 20 * 11 + number % 20) % len(PATTERNS)]
        frames = kind(rng, p)
    return kind.__name__, [np.ascontiguousarray(f, np.uint8).tobytes() for f in frames]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=100)
    ap.add_argument('--start', type=int, default=0, help='첫 번호(이어 만들 때)')
    ap.add_argument('--seed', type=int, default=1225)
    ap.add_argument('--sprites', default=str(ROOT / 'content' / 'clips' / 'emoji'))
    ap.add_argument('--out', default=str(ROOT / 'content' / 'clips' / 'generated'))
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sprites = load_sprites(Path(args.sprites))
    for number in range(args.start, args.start + args.count):
        kind, frames = make(number, args.seed, sprites)
        path = out / ('gen-%04d-%s.anim' % (number, kind))
        record.write(path, source='generated', kind=kind, seconds=12)
        save(path, W, H, FRAME_MS, frames)
    print('made', args.count, 'clips in', out)


if __name__ == '__main__':
    main()
