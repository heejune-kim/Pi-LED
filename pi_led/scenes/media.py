"""미리 변환한 영상 클립(.anim). 형식: b'ANIM1', width, height, frame ms, 프레임 수, RGB 프레임들."""
import os
import re
import struct
from pathlib import Path

from pi_led.gfx import fit
from .base import Scene

HEADER = struct.Struct('>5sHHHH')


def save(path, width, height, frame_ms, frames):
    tmp = Path(str(path) + '.tmp')
    tmp.write_bytes(HEADER.pack(b'ANIM1', width, height, frame_ms, len(frames)) + b''.join(frames))
    os.replace(str(tmp), str(path))


class Media(Scene):
    name = 'media'
    title = 'Media'

    def __init__(self, width, height, seed, path):
        data = Path(path).read_bytes()
        magic, w, h, self.frame_ms, self.count = HEADER.unpack_from(data)
        if (magic != b'ANIM1' or (w, h) != (width, height) or not self.count or not self.frame_ms
                or len(data) != HEADER.size + w * h * 3 * self.count):
            raise ValueError('bad clip: %s' % path)
        # 그림이 위아래로 치우친 클립은 읽을 때 한 번 정렬한다. 두 그림 묶음은 좌우를 따로.
        pair = re.match(r'(\d{3,}|auto)-', Path(path).name) is not None
        self.data = data[:HEADER.size] + fit.center_clip(data[HEADER.size:], w, h, pair)
        self.title = Path(path).stem
        super().__init__(width, height, seed)

    def render(self, frame, elapsed_ms, snapshot):
        size = len(frame.buf)
        start = HEADER.size + int(elapsed_ms // self.frame_ms) % self.count * size
        frame.buf[:] = self.data[start:start + size]
