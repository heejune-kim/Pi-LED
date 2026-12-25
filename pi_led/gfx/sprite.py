"""작은 스프라이트. x 는 실수를 받아 좌우 두 열을 섞어 부드럽게 움직인다."""


def blit(frame, rows, palette, x, y, flip=False):
    """rows: 문자열 목록. palette 에 없는 문자는 투명."""
    buf, width = frame.buf, frame.width
    x0 = int(x // 1)
    f = x - x0
    y = int(y)
    for dy, row in enumerate(rows):
        py = y + dy
        if not 0 <= py < frame.height:
            continue
        if flip:
            row = row[::-1]
        n = len(row)
        for col in range(n + 1):
            px = x0 + col
            if not 0 <= px < width:
                continue
            here = palette.get(row[col]) if col < n else None
            left = palette.get(row[col - 1]) if col > 0 else None
            a = (1 - f) if here else 0.0
            b = f if left else 0.0
            if a + b <= 0:
                continue
            i = (py * width + px) * 3
            keep = 1.0 - a - b
            for c in range(3):
                v = buf[i + c] * keep + (here[c] * a if here else 0) + (left[c] * b if left else 0)
                buf[i + c] = min(255, int(v + 0.5))
