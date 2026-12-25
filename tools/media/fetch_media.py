"""움직이는 그림을 받아 64x32 .anim 클립으로 만든다(ffmpeg 또는 Pillow 8+ 필요).

기본 자료: Google Noto Animated Emoji (CC BY 4.0). 두 개를 좌우에 배치한다.
  python3 tools/media/fetch_media.py --add 4
  python3 tools/media/fetch_media.py --gif some.gif      # 가진 GIF 변환
"""
import argparse
import io
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools' / 'media'))
import record  # noqa: E402
from pi_led.scenes.media import save  # noqa: E402

API = 'https://googlefonts.github.io/noto-emoji-animation/data/api.json'
SOURCE = 'https://fonts.gstatic.com/s/e/notoemoji/latest/%s/512.gif'
CATEGORIES = ('Animals and nature', 'Food and drink', 'Activities and events',
              'Travel and places', 'Objects', 'Smileys and emotions')
FRAME_MS, MAX_MS = 40, 4000
# 아이도 보는 화면이라 받지 않는 그림: 손가락 욕, 욕설 얼굴, 입술 깨물기, 피, 담배.
BLOCKED = ('1f595', '1f92c', '1fae6', '1fa78', '1f6ac')


def get(url):
    with urlopen(Request(url, headers={'User-Agent': 'pi-led-media'}), timeout=30) as r:
        data = r.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        raise ValueError('too large')
    return data


def frames_of(data, box):
    """GIF 를 box 크기 RGB(검은 배경) 프레임 [(시작 ms, bytes)] 로.

    ffmpeg 가 있으면 사용한다. 파이의 Pillow 5.4 는 GIF 투명·덧그리기를 잘못 처리한다."""
    if shutil.which('ffmpeg'):
        return _ffmpeg_frames(data, box)
    return _pillow_frames(data, box)


def _ffmpeg_frames(data, box, kind='gif', start=0.0, max_ms=MAX_MS, cover=False):
    """4배 크기 RGBA 로 받아 alpha 를 곱한 뒤 4x4 평균으로 줄인다(배경은 정확히 0).

    ffmpeg 4.1 의 premultiply 필터는 검정을 16 으로 만들어 쓰지 않는다."""
    import numpy as np
    big = (box[0] * 4, box[1] * 4)
    # 투명 GIF 는 neighbor(투명 픽셀 색이 번지지 않음), 영상은 area 로 줄인다.
    flags = 'neighbor' if kind == 'gif' else 'area'
    if cover:           # 화면을 꽉 채우고 넘치는 부분은 자른다
        size_filter = ('scale=%d:%d:force_original_aspect_ratio=increase:flags=%s,crop=%d:%d'
                       % (big + (flags,) + big))
    else:               # 전체를 보여 주고 남는 곳은 검정
        size_filter = ('scale=%d:%d:force_original_aspect_ratio=decrease:flags=%s,'
                       'pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black@0' % (big + (flags,) + big))
    filters = 'fps=%d,format=rgba,%s,format=rgba' % (1000 // FRAME_MS, size_filter)
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp, 'in.' + kind)
        source.write_bytes(data)
        result = subprocess.run(
            ['ffmpeg', '-v', 'error', '-nostdin', '-threads', '1', '-protocol_whitelist', 'file,pipe',
             '-f', {'mp4': 'mov', 'webm': 'matroska'}.get(kind, kind)]
            + (['-ignore_loop', '1'] if kind == 'gif' else [])
            + ['-ss', str(start), '-i', str(source), '-t', str(max_ms / 1000.0), '-an', '-vf', filters,
             '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'], stdout=subprocess.PIPE, timeout=600)
    size = big[0] * big[1] * 4
    count = len(result.stdout) // size
    if result.returncode or not count:
        raise ValueError('ffmpeg failed')
    frames = []
    for n in range(count):
        rgba = np.frombuffer(result.stdout, np.uint8, size, n * size).reshape(big[1], big[0], 4)
        rgb = rgba[:, :, :3].astype(np.uint32) * rgba[:, :, 3:4] // 255
        small = rgb.reshape(box[1], 4, box[0], 4, 3).sum(axis=(1, 3)) // 16
        frames.append((n * FRAME_MS, small.astype(np.uint8).tobytes()))
    return frames, count * FRAME_MS


def _pillow_frames(data, box):
    try:
        import PIL
        from PIL import Image, ImageSequence
    except ImportError:
        raise SystemExit('ffmpeg 또는 Pillow 8 이상이 필요합니다')
    if int(PIL.__version__.split('.')[0]) < 8:
        raise SystemExit('이 Pillow 는 GIF 를 잘못 읽습니다. ffmpeg 를 사용하세요')
    out, at = [], 0
    for frame in ImageSequence.Iterator(Image.open(io.BytesIO(data))):
        rgba = frame.convert('RGBA')
        rgba.thumbnail(box, Image.LANCZOS)
        canvas = Image.new('RGB', box, (0, 0, 0))
        canvas.paste(rgba, ((box[0] - rgba.width) // 2, (box[1] - rgba.height) // 2), rgba)
        out.append((at, canvas.tobytes()))
        at += max(20, frame.info.get('duration', 40))
        if at >= MAX_MS:
            break
    return out, at


def sample(clip, t):
    frames, length = clip
    t %= length
    return next(img for at, img in reversed(frames) if at <= t)


def compose(path, clips, max_ms=MAX_MS):
    """1개면 64x32 그대로, 2개면 32x32 두 개를 좌우에."""
    length = min(max_ms, max(c[1] for c in clips))
    row = 64 // len(clips) * 3
    out = []
    for t in range(0, length, FRAME_MS):
        images = [sample(clip, t) for clip in clips]
        out.append(b''.join(img[y * row:(y + 1) * row] for y in range(32) for img in images))
    save(path, 64, 32, FRAME_MS, out)


def prune(out, keep):
    """자동 추가분(auto-*)은 최신 keep 개만 남긴다."""
    autos = sorted(out.glob('auto-*.anim'), key=lambda p: p.stat().st_mtime)
    autos = [p for p in autos if not record.read(p).get('keep')]
    for old in autos[:max(0, len(autos) - keep)]:
        old.unlink()
        if old.with_suffix('.json').is_file():
            old.with_suffix('.json').unlink()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'content' / 'clips' / 'emoji'))
    ap.add_argument('--add', type=int, default=4, help='새로 만들 클립 수')
    ap.add_argument('--max-auto', type=int, default=120, help='auto-* 클립 보관 수')
    ap.add_argument('--gif', action='append', default=[])
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for path in args.gif:
        target = out / (Path(path).stem + '.anim')
        record.write(target, source='emoji')
        compose(target, [frames_of(Path(path).read_bytes(), (64, 32))])
    if args.gif:
        return
    have = set()
    # 다른 디렉터리, 휴지통의 그림과도 겹치지 않게. 피부색만 다른 것은 같은 그림으로 본다.
    for folder in (out.parent, out.parent.parent / 'trash'):
        for p in folder.rglob('*.anim'):
            have.update(c.split('_1f3f')[0] for c in p.stem.split('-'))
    icons = json.loads(get(API).decode('utf-8'))['icons']
    rng = random.Random()
    pools = []
    for category in CATEGORIES:
        pool = sorted((i for i in icons if category in i['categories']
                       and i['codepoint'] not in have
                       and '_1f3f' not in i['codepoint']
                       and i['codepoint'].split('_')[0] not in BLOCKED),
                      key=lambda i: i['popularity'], reverse=True)[:80]
        rng.shuffle(pool)
        pools.append(pool)
    rng.shuffle(pools)
    made, k = 0, 0
    while made < args.add and any(pools):
        pool = pools[k % len(pools)]
        k += 1
        clips, names = [], []
        while pool and len(clips) < 2:
            icon = pool.pop()
            try:
                clips.append(frames_of(get(SOURCE % icon['codepoint']), (32, 32)))
                names.append(icon['codepoint'])
            except (OSError, ValueError) as exc:
                print('skip', icon['codepoint'], type(exc).__name__)
        if len(clips) == 2:
            path = out / ('auto-%s.anim' % '-'.join(names))
            record.write(path, source='emoji')
            compose(path, clips)
            made += 1
    prune(out, args.max_auto)
    print('made', made, 'clips in', out)


if __name__ == '__main__':
    main()
