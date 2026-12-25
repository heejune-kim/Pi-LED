"""RGB888 framebuffer: 왼쪽 위 원점, 행 우선, width*height*3 바이트."""
from pi_led.gfx import accel


class Frame:
    def __init__(self, width=64, height=32):
        if width <= 0 or height <= 0:
            raise ValueError('width and height must be positive')
        self.width = width
        self.height = height
        self.buf = bytearray(width * height * 3)

    def clear(self):
        self.buf[:] = bytes(len(self.buf))

    def set(self, x, y, rgb):
        """경계 밖 좌표는 무시한다(음수 인덱스 래핑 방지)."""
        if 0 <= x < self.width and 0 <= y < self.height:
            i = (y * self.width + x) * 3
            self.buf[i] = rgb[0]
            self.buf[i + 1] = rgb[1]
            self.buf[i + 2] = rgb[2]

    def add(self, x, y, rgb):
        """가산 혼합(255에서 포화)."""
        if 0 <= x < self.width and 0 <= y < self.height:
            i = (y * self.width + x) * 3
            buf = self.buf
            for k in range(3):
                v = buf[i + k] + rgb[k]
                buf[i + k] = v if v < 255 else 255

    def get(self, x, y):
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError((x, y))
        i = (y * self.width + x) * 3
        return tuple(self.buf[i:i + 3])

    def rect(self, x, y, w, h, rgb):
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + w, self.width), min(y + h, self.height)
        if x0 >= x1 or y0 >= y1:
            return
        row = bytes(rgb) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.width + x0) * 3
            self.buf[i:i + len(row)] = row


# 가중치의 0.6 제곱표. 순수 Python 과 NumPy 가 같은 값을 쓰게 한다.
_WEIGHT = [(i / 256.0) ** 0.6 for i in range(257)]


def splat(buf, width, height, x, y, rgb):
    """실수 좌표의 점을 이웃 4픽셀에 나눠 찍는다(최댓값 혼합).

    출력단의 휘도 보정 때문에 중간값이 어둡게 보이므로 가중치를 0.6 제곱해
    이동 중 밝기가 출렁이지 않게 한다."""
    x0, y0 = int(x // 1), int(y // 1)
    fx, fy = x - x0, y - y0
    for px, py, w in ((x0, y0, (1 - fx) * (1 - fy)), (x0 + 1, y0, fx * (1 - fy)),
                      (x0, y0 + 1, (1 - fx) * fy), (x0 + 1, y0 + 1, fx * fy)):
        if w < 0.02 or not (0 <= px < width and 0 <= py < height):
            continue
        k = _WEIGHT[int(w * 256 + 0.5)]
        i = (py * width + px) * 3
        for c in range(3):
            v = int(rgb[c] * k)
            if v > buf[i + c]:
                buf[i + c] = v


def splat_many(buf, width, height, points):
    """points = [(x, y, r, g, b), ...]. splat 을 하나씩 부른 것과 결과가 같다."""
    np = accel.np
    if np is None or len(points) < 8:
        for p in points:
            splat(buf, width, height, p[0], p[1], p[2:])
        return
    data = np.array(points, np.float64)
    x0 = np.floor(data[:, 0])
    y0 = np.floor(data[:, 1])
    fx, fy = data[:, 0] - x0, data[:, 1] - y0
    px = np.concatenate((x0, x0 + 1, x0, x0 + 1)).astype(np.intp)
    py = np.concatenate((y0, y0, y0 + 1, y0 + 1)).astype(np.intp)
    w = np.concatenate(((1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy))
    keep = (w >= 0.02) & (px >= 0) & (px < width) & (py >= 0) & (py < height)
    k = np.array(_WEIGHT)[(w[keep] * 256 + 0.5).astype(np.intp)]
    source = np.tile(np.arange(len(points)), 4)[keep]
    value = (data[source, 2:] * k[:, None]).astype(np.int64).clip(0, 255).astype(np.uint8).ravel()
    index = (((py[keep] * width + px[keep]) * 3)[:, None] + np.arange(3)).ravel()
    # 값 오름차순으로 대입하면 겹친 픽셀에 최댓값이 남는다(ufunc.at 보다 빠르다).
    order = np.argsort(value, kind='mergesort')
    index, value = index[order], value[order]
    target = np.frombuffer(buf, np.uint8)
    target[index] = np.maximum(value, target[index])
