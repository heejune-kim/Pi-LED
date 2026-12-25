"""PPM(P6), PNG 저장. 표준 라이브러리만 사용한다."""
import struct
import zlib


def _upscale(frame, k):
    if k == 1:
        return frame.width, frame.height, bytes(frame.buf)
    rows = []
    stride = frame.width * 3
    for y in range(frame.height):
        row = frame.buf[y * stride:(y + 1) * stride]
        wide = b''.join(bytes(row[i:i + 3]) * k for i in range(0, stride, 3))
        rows.extend([wide] * k)
    return frame.width * k, frame.height * k, b''.join(rows)


def ppm_bytes(frame, scale=1):
    w, h, data = _upscale(frame, scale)
    return b'P6\n%d %d\n255\n' % (w, h) + data


def png_bytes(frame, scale=1):
    w, h, data = _upscale(frame, scale)

    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body))

    raw = b''.join(b'\x00' + data[y * w * 3:(y + 1) * w * 3] for y in range(h))
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9))
            + chunk(b'IEND', b''))
