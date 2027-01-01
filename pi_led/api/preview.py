"""등록한 문구가 패널에 어떻게 나오는지 프레임으로 만든다(docs/API.md). Python 3.7.

렌더 스레드와 GIL 을 나누지 않도록 낮은 우선순위의 별도 프로세스(python -m pi_led.api.preview)에서
그린다. 표시에 쓰는 장면(board.build_scene)을 그대로 불러 패널과 같은 점이 나온다.
"""
import base64
import json
import math
import os
import struct
import subprocess
import sys
import threading
import zlib
from pathlib import Path

from pi_led.api.board import build_scene
from pi_led.gfx.frame import Frame
from pi_led.scenes.base import Snapshot
from pi_led.timeutil import now_kst

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FPS, MAX_FPS = 10, 30
MAX_FRAMES = 600                 # 넘으면 fps 를 낮춘다
TIMEOUT_S = 60
FORMATS = ('json', 'apng')


def display_info(brightness):
    """패널이 RGB 값을 어떻게 켜는지(docs/API.md 2.2절). 뒤 세 값은 LED 라이브러리 기본값이다."""
    return {'panel': 'HUB75', 'scan': '1/16', 'pixel_order': 'row-major, top-left origin, R,G,B',
            'bytes_per_pixel': 3, 'brightness_percent': brightness,
            'luminance_correction': 'CIE1931', 'pwm_bits': 11}


class Busy(Exception):
    pass


def sample(scene, display_fps, fps):
    """(메타 정보, [프레임 bytes]). 시각 t = n / 미리보기 fps 의 화면."""
    seconds = scene.seconds
    count = max(1, int(math.ceil(seconds * fps - 1e-9)))
    if count > MAX_FRAMES:
        count, fps = MAX_FRAMES, MAX_FRAMES / seconds
    frame, snapshot = Frame(scene.width, scene.height), Snapshot(now_kst())
    frames = []
    for n in range(count):
        scene.render(frame, n * 1000.0 / fps, snapshot)
        frames.append(bytes(frame.buf))
    return {'width': scene.width, 'height': scene.height, 'duration_seconds': round(seconds, 3),
            'display_fps': display_fps, 'display_frames': int(round(seconds * display_fps)),
            'preview_fps': round(fps, 3), 'frame_count': count}, frames


def to_json(meta, frames, scale):
    step = 1000.0 / meta['preview_fps']
    return json.dumps(dict(meta, pixel_format='rgb888', encoding='zlib+base64', frames=[
        {'t_ms': int(round(n * step)),
         'data': base64.b64encode(zlib.compress(data, 6)).decode('ascii')}
        for n, data in enumerate(frames)])).encode('ascii')


def to_apng(meta, frames, scale):
    """움직이는 PNG. 브라우저·앱에서 그대로 보인다."""
    width, height = meta['width'] * scale, meta['height'] * scale

    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body))

    def pixels(data):
        stride, rows = meta['width'] * 3, []
        for y in range(meta['height']):
            row = data[y * stride:(y + 1) * stride]
            wide = b''.join(row[i:i + 3] * scale for i in range(0, stride, 3))
            rows += [b'\x00' + wide] * scale
        return zlib.compress(b''.join(rows), 6)

    delay = (max(1, int(round(1000.0 / meta['preview_fps']))), 1000)
    out = [b'\x89PNG\r\n\x1a\n', chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)),
           chunk(b'acTL', struct.pack('>II', len(frames), 0))]
    sequence = 0
    for n, data in enumerate(frames):
        out.append(chunk(b'fcTL', struct.pack('>IIIIIHHBB', sequence, width, height, 0, 0,
                                               delay[0], delay[1], 0, 0)))
        sequence += 1
        if n == 0:
            out.append(chunk(b'IDAT', pixels(data)))
        else:
            out.append(chunk(b'fdAT', struct.pack('>I', sequence) + pixels(data)))
            sequence += 1
    return b''.join(out + [chunk(b'IEND', b'')])


def render(job):
    """job: {'id', 'body', 'media', 'width', 'height', 'display_fps', 'brightness', 'fps', 'format',
    'scale'}."""
    # id 가 없으면(저장하지 않은 문구) 배경 무늬의 씨앗은 0 이다.
    scene = build_scene(job['id'] or '0', job['body'], lambda _: job['media'], job['width'],
                        job['height'])
    meta, frames = sample(scene, job['display_fps'], job['fps'])
    meta = dict({'id': job['id']}, display=display_info(job['brightness']), **meta)
    return (to_apng if job['format'] == 'apng' else to_json)(meta, frames, job['scale'])


class Previewer:
    """한 번에 하나만 만든다. 렌더러보다 낮은 우선순위의 자식 프로세스를 쓴다."""

    def __init__(self, media, width, height, display_fps, brightness):
        self.media, self.width, self.height = media, width, height
        self.display_fps, self.brightness = display_fps, brightness
        self.slot = threading.Semaphore(1)

    def __call__(self, item, fps=DEFAULT_FPS, form='json', scale=1):
        """item: 검사한 문구(id 포함, 저장 안 했으면 None) → bytes. 만드는 중이면 Busy."""
        body = dict(item)
        key = body.pop('id')
        background = body.get('background') or ''
        job = {'id': key, 'body': body, 'width': self.width, 'height': self.height,
               'media': self.media(background) if background.startswith('clip.') else None,
               'display_fps': self.display_fps, 'brightness': self.brightness, 'fps': fps, 'format': form, 'scale': scale}
        if not self.slot.acquire(blocking=False):
            raise Busy()
        try:
            done = subprocess.run(
                [sys.executable, '-B', '-m', 'pi_led.api.preview'], cwd=str(ROOT),
                input=json.dumps(job).encode('utf-8'), stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise OSError('preview timed out')
        finally:
            self.slot.release()
        if done.returncode:
            raise OSError('preview failed: %s' % done.stderr.decode('utf-8', 'replace')[-300:])
        return done.stdout


def main():
    # 전광판 렌더링이 먼저다: 가장 낮은 우선순위로, 코어 하나만 쓴다.
    if hasattr(os, 'nice'):
        os.nice(19)
    if hasattr(os, 'sched_getaffinity'):
        os.sched_setaffinity(0, {max(os.sched_getaffinity(0))})
    sys.stdout.buffer.write(render(json.loads(sys.stdin.buffer.read().decode('utf-8'))))


if __name__ == '__main__':
    main()
