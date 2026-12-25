"""파일 이름이 달라도 화면에서 같아 보이는 클립을 찾는다(읽기만 함, NumPy 필요).

  python3 tools/media/find_duplicates.py
완전히 같은 데이터와, 시간 평균 그림이 거의 같은 쌍을 보여 준다. 좌우 두 그림 클립은
반쪽씩 비교한다. 결과는 후보일 뿐이다(표정만 다른 얼굴도 잡힌다). 색만 바꾼 같은 무늬는 못 잡는다. 지우려면 manage_clips.py remove.
"""
import argparse
import hashlib
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HEADER = 13


def picture(frames):
    """(16, 16|32, 3) 로 줄인 시간 평균 그림."""
    mean = frames.mean(axis=0)
    height, width = mean.shape[:2]
    return mean.reshape(height // 2, 2, width // 2, 2, 3).mean(axis=(1, 3))


def scan(directory):
    """(동일 데이터 묶음들, [(이름, 그림)])."""
    whole, pictures = {}, []
    for path in sorted(directory.rglob('*.anim')):
        data = path.read_bytes()[HEADER:]
        if not data or len(data) % 6144:
            continue
        whole.setdefault(hashlib.md5(data).hexdigest(), []).append(path.stem)
        frames = np.frombuffer(data, np.uint8).reshape(-1, 32, 64, 3).astype(np.float32)
        if re.match(r'(\d{3,}|auto)-', path.stem):
            for side, name in ((0, ' (왼쪽)'), (32, ' (오른쪽)')):
                pictures.append((path.stem + name, picture(frames[:, :, side:side + 32])))
        else:
            pictures.append((path.stem, picture(frames)))
    return [names for names in whole.values() if len(names) > 1], pictures


def similar(pictures, limit):
    """[(차이, 이름, 이름)] 차이가 작은 순. 같은 크기끼리만 비교한다."""
    out = []
    for shape in sorted({p.shape for _, p in pictures}):
        names = [n for n, p in pictures if p.shape == shape]
        stack = np.array([p.ravel() for _, p in pictures if p.shape == shape])
        for i in range(len(stack) - 1):
            # 그림 밝기에 견준 상대 차이. 검은 배경이 넓은 그림끼리 같다고 하지 않는다.
            distance = np.sqrt(((stack[i + 1:] - stack[i]) ** 2).mean(axis=1) /
                               (((stack[i + 1:] ** 2).mean(axis=1) + (stack[i] ** 2).mean()) / 2 + 1e-9))
            out += [(float(distance[j]), names[i], names[i + 1 + j])
                    for j in np.nonzero(distance < limit)[0]]
    return sorted(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--limit', type=float, default=0.06, help='상대 차이. 작을수록 엄격')
    ap.add_argument('--clips', default=str(ROOT / 'content' / 'clips'))
    args = ap.parse_args(argv)
    identical, pictures = scan(Path(args.clips))
    print('완전히 같은 데이터: %d묶음' % len(identical))
    for names in identical:
        print(' ', ', '.join(names))
    pairs = similar(pictures, args.limit)
    print('거의 같은 그림: %d쌍' % len(pairs))
    for distance, a, b in pairs:
        print('  %4.2f  %s  ~  %s' % (distance, a, b))


if __name__ == '__main__':
    main()
