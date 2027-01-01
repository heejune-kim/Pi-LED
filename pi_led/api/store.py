"""등록된 문구의 검사·저장. 파일은 JSON 하나이며 원자적으로 바꾼다. Python 3.7."""
import json
import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path

from pi_led.api import markup
from pi_led.fsutil import write_atomic
from pi_led.timeutil import KST

log = logging.getLogger('pi_led.api')

MAX_MESSAGES = 30
MAX_TEXT = 500
BACKGROUNDS = ('aquarium', 'balls', 'chomp', 'fire', 'fireworks', 'matrix', 'meteor', 'plasma',
               'rainbow', 'snow', 'starfield')
DEFAULTS = {'enabled': True, 'color': 'white', 'mode': 'scroll', 'direction': 'right',
            'speed': 24, 'seconds': None, 'background': None, 'background_brightness': 35,
            'start': None, 'end': None, 'repeat': {'every_scenes': 3}}


def parse_time(value):
    """'2027-01-01T09:00:00'(KST) 또는 시간대가 붙은 ISO 8601 → KST naive datetime."""
    if not isinstance(value, str):
        raise ValueError('time must be a string like 2027-01-01T09:00:00')
    text = value.strip().replace(' ', 'T', 1)
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    if len(text) > 6 and text[-6] in '+-' and text[-3] == ':':
        text = text[:-3] + text[-2:]
        formats = ('%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%dT%H:%M%z')
    else:
        formats = ('%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M')
    for form in formats:
        try:
            when = datetime.strptime(text, form)
        except ValueError:
            continue
        return when.astimezone(KST).replace(tzinfo=None) if when.tzinfo else when
    raise ValueError('time must be a string like 2027-01-01T09:00:00')


def _number(data, key, low, high):
    value = data[key]
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError('%s must be %s..%s' % (key, low, high))


def validate(data, media=None):
    """기본값을 채운 새 dict. 잘못되면 ValueError(이유). media: 클립 id → 경로 또는 None."""
    if not isinstance(data, dict):
        raise ValueError('body must be a JSON object')
    unknown = set(data) - set(DEFAULTS) - {'text'}
    if unknown:
        raise ValueError('unknown field: %s' % ', '.join(sorted(unknown))[:80])
    out = dict(DEFAULTS, **data)
    text = out.get('text')
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError('text is required (up to %d characters)' % MAX_TEXT)
    chars = markup.parse(text, markup.color_of(out['color']))
    if not ''.join(c for c, _ in chars).strip():
        raise ValueError('text has nothing to show')
    if type(out['enabled']) is not bool:
        raise ValueError('enabled must be true or false')
    if out['mode'] not in ('scroll', 'news'):
        raise ValueError('mode must be "scroll" or "news"')
    if out['direction'] not in ('right', 'left'):
        raise ValueError('direction must be "right" or "left"')
    _number(out, 'speed', 8, 80)
    _number(out, 'background_brightness', 5, 100)
    if out['seconds'] is not None:
        _number(out, 'seconds', 3, 120)
    background = out['background']
    if background is not None and background not in BACKGROUNDS:
        if not (isinstance(background, str) and background.startswith('clip.')
                and media is not None and media(background)):
            raise ValueError('unknown background (see GET /v1/backgrounds)')
    times = [parse_time(out[k]) if out[k] is not None else None for k in ('start', 'end')]
    if all(times) and times[1] <= times[0]:
        raise ValueError('end must be after start')
    repeat = out['repeat']
    if not isinstance(repeat, dict) or len(repeat) != 1 \
            or set(repeat) - {'every_scenes', 'every_minutes'}:
        raise ValueError('repeat must be {"every_scenes": N} or {"every_minutes": M}')
    key, value = next(iter(repeat.items()))
    if type(value) is not int or not 1 <= value <= (1000 if key == 'every_scenes' else 10080):
        raise ValueError('%s must be a whole number (scenes 1..1000, minutes 1..10080)' % key)
    return out


class Store:
    def __init__(self, path, media=None):
        self.path, self.media = Path(path), media
        self.lock = threading.Lock()
        self.items = {}                    # id → 설정. 넣은 순서를 지킨다
        self.revisions = {}                # id → 바뀐 횟수(표시 상태를 다시 시작한다)
        try:
            saved = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            saved = []
        except (OSError, ValueError):
            log.warning('cannot read %s', self.path.name)
            saved = []
        for item in saved if isinstance(saved, list) else []:
            try:
                body = dict(item)
                key = str(body.pop('id'))
                self.items[key] = validate(body, media)
                self.revisions[key] = 0
            except (ValueError, KeyError, TypeError):
                log.warning('bad saved message ignored')
        self._publish()

    def _publish(self):
        """렌더 스레드가 잠금 없이 읽을 목록. 만든 뒤에는 바꾸지 않고 통째로 갈아 끼운다."""
        self.view = tuple((key, self.revisions[key], body) for key, body in self.items.items())

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rows = [dict(body, id=key) for key, body in self.items.items()]
        write_atomic(self.path, json.dumps(rows, ensure_ascii=False, indent=1))

    def list(self):
        with self.lock:
            return [dict(body, id=key) for key, body in self.items.items()]

    def get(self, key):
        with self.lock:
            return dict(self.items[key], id=key) if key in self.items else None

    def add(self, data):
        body = validate(data, self.media)
        with self.lock:
            if len(self.items) >= MAX_MESSAGES:
                raise ValueError('too many messages (max %d); delete one first' % MAX_MESSAGES)
            key = uuid.uuid4().hex[:8]
            self.items[key], self.revisions[key] = body, 0
            self._save()
            self._publish()
        return dict(body, id=key)

    def update(self, key, data, partial):
        """partial 이면 보낸 항목만 바꾼다. 없는 id 면 None."""
        with self.lock:
            if key not in self.items:
                return None
            if partial:
                if not isinstance(data, dict):
                    raise ValueError('body must be a JSON object')
                data = dict(self.items[key], **data)
            data = dict(data)
            data.pop('id', None)
            body = validate(data, self.media)
            self.items[key] = body
            self.revisions[key] += 1
            self._save()
            self._publish()
        return dict(body, id=key)

    def delete(self, key):
        with self.lock:
            if self.items.pop(key, None) is None:
                return False
            del self.revisions[key]
            self._save()
            self._publish()
        return True

    def snapshot(self):
        return self.view                   # 저장 중(느린 SD 카드)에도 기다리지 않는다
