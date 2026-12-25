"""클립마다 옆의 <이름>.json 에 언제·어디서 추가됐는지 남긴다(재생 설정과 같은 파일)."""
import json
import os
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def read(clip):
    try:
        data = json.loads(clip.with_suffix('.json').read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write(clip, **values):
    """기존 값에 더해 저장한다. added 는 처음 한 번만 기록한다."""
    data = read(clip)
    data.setdefault('added', datetime.now(KST).strftime('%Y-%m-%d'))
    data.update(values)
    target = clip.with_suffix('.json')
    tmp = str(target) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, str(target))
