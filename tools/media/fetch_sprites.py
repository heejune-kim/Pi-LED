"""움직이는 포켓몬 도트 그림을 받아 content/clips/web 에 클립으로 만든다(ffmpeg, NumPy 필요).

  python3 tools/media/fetch_sprites.py                 # 1~649 중 없는 것만
  python3 tools/media/fetch_sprites.py --first 1 --last 151

자료: https://github.com/PokeAPI/sprites (5세대 black-white animated).
그림의 저작권은 닌텐도 등 원 권리자에게 있다. 개인 화면에만 쓰고 클립은 배포하지 않는다.
"""
import argparse
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools' / 'media'))
import fetch_media  # noqa: E402
import record  # noqa: E402

URL = ('https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/versions/'
       'generation-v/black-white/animated/%d.gif')
LAST = 649                 # 움직이는 그림이 있는 마지막 번호
MAX_MS, SECONDS = 6000, 10


def clip_path(out, number):
    return out / ('web-pkm-%03d.anim' % number)


def make(out, number):
    """성공하면 True. 한 건의 실패가 나머지를 막지 않는다."""
    try:
        data = fetch_media.get(URL % number)
        if data[:3] != b'GIF':
            raise ValueError('not a gif')
        frames, length = fetch_media._ffmpeg_frames(data, (64, 32), 'gif', 0, MAX_MS)
        path = clip_path(out, number)
        record.write(path, source='web', origin=URL % number, seconds=SECONDS)
        fetch_media.compose(path, [(frames, length)], MAX_MS)
        return True
    except (OSError, ValueError) as exc:
        print('skip', number, type(exc).__name__)
        return False


def wanted(out, first, last):
    """아직 없는 번호. 휴지통에 있는(지루해서 뺀) 것은 다시 받지 않는다."""
    trash = out.parent.parent / 'trash' / out.name
    return [n for n in range(first, last + 1)
            if not clip_path(out, n).exists() and not clip_path(trash, n).exists()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--first', type=int, default=1)
    ap.add_argument('--last', type=int, default=LAST)
    ap.add_argument('--jobs', type=int, default=2, help='동시 작업 수(파이는 발열 때문에 작게)')
    ap.add_argument('--out', default=str(ROOT / 'content' / 'clips' / 'web'))
    args = ap.parse_args(argv)
    if not 1 <= args.first <= args.last <= LAST or not 1 <= args.jobs <= 8:
        ap.error('번호는 1~%d, --jobs 는 1~8' % LAST)
    if not shutil.which('ffmpeg'):
        raise SystemExit('ffmpeg 가 필요합니다')
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    numbers = wanted(out, args.first, args.last)
    with ThreadPoolExecutor(args.jobs) as pool:
        made = sum(pool.map(lambda n: make(out, n), numbers))
    print('made %d of %d clips in %s' % (made, len(numbers), out))


if __name__ == '__main__':
    main()
