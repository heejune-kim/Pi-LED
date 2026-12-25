"""인터넷 주소나 파일의 GIF·영상(mp4, webm)을 재생 목록에 추가한다(docs/CONTENT.md).

  python3 tools/media/add_anim.py https://example.com/cat.gif --name cat
  python3 tools/media/add_anim.py movie.mp4 --name ski --start 12 --duration 8 --fill
  python3 tools/media/add_anim.py URL --name tree --event christmas --until 2026-12-31
  python3 tools/media/add_anim.py --list
  python3 tools/media/add_anim.py --remove cat

영상은 ffmpeg 가 필요하다(파이에는 있음). 실행 중인 렌더러는 10초 안에 새 파일을 읽는다.
"""
import argparse
import math
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools' / 'media'))
import fetch_media  # noqa: E402
import record  # noqa: E402

MAX_BYTES = 50 * 1024 * 1024
MAX_SECONDS = 20               # 클립 길이 상한(파일 크기와 읽는 시간)
PREFIX = 'user-'               # 자동 정리(auto-*)에 지워지지 않는다


def kind_of(data):
    """내용으로 형식을 정한다. 목록 파일(m3u8 등)처럼 다른 것을 끌어오는 형식은 받지 않는다."""
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    if data[4:8] == b'ftyp':
        return 'mp4'
    if data[:4] == b'\x1a\x45\xdf\xa3':
        return 'webm'
    raise SystemExit('GIF, mp4, webm 파일이 아닙니다. 웹페이지가 아니라 파일 주소를 주세요.')


def read(source):
    request = None
    if urlsplit(source).scheme in ('http', 'https'):
        request = Request(source, headers={'User-Agent': 'pi-led-media'})
    try:
        if urlsplit(source).scheme in ('http', 'https'):
            with urlopen(request, timeout=30) as r:
                data = r.read(MAX_BYTES + 1)
        else:
            with open(source, 'rb') as f:
                data = f.read(MAX_BYTES + 1)
    except OSError as exc:          # HTTP 404, 없는 파일 등
        raise SystemExit('읽을 수 없습니다: %s' % exc)
    if len(data) > MAX_BYTES:
        raise SystemExit('50MB 를 넘습니다')
    return data


def clip_name(name):
    if not re.match(r'[0-9A-Za-z가-힣_-]{1,40}\Z', name):
        raise SystemExit('이름은 글자, 숫자, _, - 로 40자까지입니다')
    return PREFIX + name


def day(text):
    from datetime import datetime
    datetime.strptime(text, '%Y-%m-%d')
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('source', nargs='?', help='http(s) 주소 또는 파일 경로')
    ap.add_argument('--name')
    ap.add_argument('--start', type=float, default=0, help='영상 시작 위치(초)')
    ap.add_argument('--duration', type=float, default=8, help='잘라 쓸 길이(초, 최대 20)')
    ap.add_argument('--fill', action='store_true', help='화면을 꽉 채우고 가장자리를 자른다')
    ap.add_argument('--seconds', type=float, help='한 번 나올 때 재생 시간')
    ap.add_argument('--event', help='events.json 의 행사 ID. 그 기간에만 재생')
    ap.add_argument('--until', type=day, help='YYYY-MM-DD 까지만 재생')
    ap.add_argument('--out', default=str(ROOT / 'content' / 'clips' / 'user'))
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--remove', metavar='NAME')
    args = ap.parse_args(argv)
    out = Path(args.out)
    if args.list:
        for path in sorted(out.glob(PREFIX + '*.anim')):
            print(path.stem[len(PREFIX):])
        return
    if args.remove:
        path = out / (clip_name(args.remove) + '.anim')
        if not path.is_file():
            raise SystemExit('없는 이름입니다: %s' % args.remove)
        path.unlink()
        if path.with_suffix('.json').is_file():
            path.with_suffix('.json').unlink()
        print('removed', args.remove)
        return
    if not args.source or not args.name:
        ap.error('주소(또는 파일)와 --name 이 필요합니다')
    if not 0 < args.duration <= MAX_SECONDS or args.start < 0:
        ap.error('--duration 은 0 초과 %d 이하, --start 는 0 이상' % MAX_SECONDS)
    name = clip_name(args.name)
    data = read(args.source)
    kind = kind_of(data)
    max_ms = int(args.duration * 1000)
    if shutil.which('ffmpeg'):
        frames, length = fetch_media._ffmpeg_frames(data, (64, 32), kind, args.start, max_ms,
                                                    args.fill)
    elif kind == 'gif' and not args.fill and not args.start:
        frames, length = fetch_media._pillow_frames(data, (64, 32))
    else:
        raise SystemExit('이 변환에는 ffmpeg 가 필요합니다. 파이에서 실행하세요.')
    out.mkdir(parents=True, exist_ok=True)
    # 짧은 것은 10초쯤 되도록 온전한 횟수만 반복한다.
    loop = length / 1000.0
    settings = {'seconds': args.seconds or round(loop * max(1, math.ceil(10 / loop)), 2)}
    if args.event:
        settings['event'] = args.event
    if args.until:
        settings['valid_until'] = args.until
    path = out / (name + '.anim')
    record.write(path, source='user', **settings)
    fetch_media.compose(path, [(frames, length)], max_ms)
    print('added %s: %.1f초 영상, 한 번에 %.1f초 재생' % (args.name, loop, settings['seconds']))


if __name__ == '__main__':
    main()
