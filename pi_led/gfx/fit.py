"""켜진 픽셀의 위아래 검은 줄을 보고 가운데로 옮긴다. 영역보다 크면 줄여 맞춘다."""


def ink_rows(buf, width, threshold=1):
    """(첫 줄, 끝 줄+1). 켜진 픽셀이 없으면 None. threshold 미만 밝기는 검정으로 본다."""
    stride = width * 3
    rows = [y for y in range(len(buf) // stride) if max(buf[y * stride:(y + 1) * stride]) >= threshold]
    return (rows[0], rows[-1] + 1) if rows else None


def place(frame, canvas, top=0, height=None):
    """canvas 의 켜진 줄을 frame 의 [top, top+height) 가운데에 옮긴다. 검은 점은 복사하지 않는다."""
    height = frame.height - top if height is None else height
    rows = ink_rows(canvas.buf, canvas.width)
    if rows is None:
        return
    first, last = rows
    used = last - first
    if used <= height:
        pairs = [(first + n, top + (height - used) // 2 + n) for n in range(used)]
    else:                                   # 넘치면 줄 단위로 줄인다
        pairs = [(first + n * used // height, top + n) for n in range(height)]
    stride = canvas.width * 3
    columns = [x for x in range(canvas.width)
               if any(any(canvas.buf[(y * canvas.width + x) * 3:(y * canvas.width + x) * 3 + 3])
                      for y in range(first, last))]
    shift = (canvas.width - 1 - columns[-1] - columns[0]) // 2      # 좌우도 가운데
    for source, target in pairs:
        row = canvas.buf[source * stride:(source + 1) * stride]
        for x in range(canvas.width):
            rgb = row[x * 3:x * 3 + 3]
            if any(rgb):
                frame.set(x + shift, target, rgb)


def center_clip(data, width, height, halves, threshold=24):
    """영상 전체(모든 프레임 RGB 이어 붙임)를 한 번 정렬한다. 움직임이 흔들리지 않게
    모든 프레임의 합집합으로 이동량을 정하며, halves=True 면 좌우를 따로 맞춘다."""
    stride = width * 3
    size = stride * height
    out = bytearray(data)
    spans = [(0, stride // 2), (stride // 2, stride)] if halves else [(0, stride)]
    frames = range(0, len(data), size)
    for left, right in spans:
        lit = [y for y in range(height)
               if any(max(data[f + y * stride + left:f + y * stride + right]) >= threshold
                      for f in frames)]
        if not lit:
            continue
        shift = (height - 1 - lit[-1] - lit[0]) // 2 if lit[0] + 1 < height - lit[-1] else \
            -((lit[0] - (height - 1 - lit[-1])) // 2)
        if not shift:
            continue
        blank = bytes(right - left)
        for f in frames:
            for y in range(height):
                source = y - shift
                out[f + y * stride + left:f + y * stride + right] = (
                    data[f + source * stride + left:f + source * stride + right]
                    if 0 <= source < height else blank)
    return bytes(out)
