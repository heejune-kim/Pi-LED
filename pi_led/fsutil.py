"""파일 도우미. Python 3.7."""
import os
from pathlib import Path


def write_atomic(path, text):
    """같은 디렉터리의 임시 파일에 쓰고 바꿔치기한다(읽는 쪽이 반쪽 파일을 보지 않게)."""
    path = Path(path)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(text, encoding='utf-8')
    os.replace(str(tmp), str(path))
