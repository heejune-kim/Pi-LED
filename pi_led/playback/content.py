"""콘텐츠 저장소(Repository). 코드 수정·재시작 없이 파일로 재생 목록을 바꾼다(docs/CONTENT.md).

content/catalog.json  내장 장면과 행사 항목
content/events.json   행사 기간과 문구
content/clips/**/*.anim  영상 클립(파일 이름이 ID). 같은 이름의 .json 으로 설정을 덮어쓴다.
"""
import hashlib
import json
import logging
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from pi_led import scenes

log = logging.getLogger('pi_led.playback.content')

CLIP_SECONDS = 14
EVENT_EVERY = 12           # 행사 중에는 열두 항목마다 행사 항목 하나(약 6분)


def _day(text):
    return datetime.strptime(text, '%Y-%m-%d').date()


def is_active(event, today):
    """event: {"from": "MM-DD", "until": "MM-DD"} 또는 {"dates": [...], "before": n, "after": n}."""
    if 'dates' in event:
        before = timedelta(days=event.get('before', 0))
        after = timedelta(days=event.get('after', 0))
        return any(_day(d) - before <= today <= _day(d) + after for d in event['dates'])
    start, end, now = event['from'], event['until'], today.strftime('%m-%d')
    return start <= now <= end if start <= end else now >= start or now <= end


def load_events(path):
    """잘못된 항목은 버리고 나머지를 쓴다."""
    events = []
    for event in json.loads(Path(path).read_text(encoding='utf-8'))['events']:
        try:
            str(event['id'])
            is_active(event, date(2000, 1, 1))
            events.append(event)
        except (KeyError, TypeError, ValueError):
            log.warning('invalid event skipped: %r', event)
    return events


def _checked(item):
    seconds = item['seconds']
    if not isinstance(seconds, (int, float)) or not 0 < seconds <= 3600:
        raise ValueError('seconds')
    for key in ('valid_from', 'valid_until'):
        if item.get(key):
            _day(item[key])
    if item['type'] == 'scene' and item['scene'] not in scenes.REGISTRY:
        raise ValueError('unknown scene')
    return item


def load_library(directory, events):
    """catalog.json 과 clips/ 를 읽는다. catalog 자체가 깨졌으면 예외(호출자는 이전 것을 유지)."""
    directory = Path(directory)
    catalog = json.loads((directory / 'catalog.json').read_text(encoding='utf-8'))
    emoji = {code: e['id'] for e in events for code in e.get('emoji', [])}
    items, seen = [], set()

    def add(raw):
        try:
            item = _checked(raw)
            if item['id'] in seen:
                raise ValueError('duplicate id')
        except (KeyError, TypeError, ValueError) as exc:
            log.warning('item skipped (%s): %r', exc, raw.get('id') if isinstance(raw, dict) else raw)
            return
        seen.add(item['id'])
        if item.get('enabled', True):
            items.append(item)

    for raw in catalog['items']:
        if isinstance(raw, dict):
            add(dict({'type': 'scene', 'seconds': 15}, **raw))
    # 출처 디렉터리가 달라도 섞여 나오도록 이름의 해시 순(항상 같은 순서).
    for path in sorted((directory / 'clips').rglob('*.anim'),
                       key=lambda p: hashlib.md5(p.stem.encode('utf-8')).hexdigest()):
        item = {'id': 'clip.' + path.stem, 'type': 'clip', 'path': str(path),
                'seconds': CLIP_SECONDS}
        codes = re.split('[-_]', path.stem)
        event = next((emoji[c] for c in codes if c in emoji), None)
        if event:
            item['event'] = event
        side = path.with_suffix('.json')
        if side.is_file():
            try:
                extra = json.loads(side.read_text(encoding='utf-8'))
                item.update({k: extra[k] for k in
                             ('seconds', 'event', 'valid_from', 'valid_until', 'enabled')
                             if k in extra})
            except (OSError, ValueError, TypeError):
                log.warning('bad sidecar ignored: %s', side.name)
        add(item)
    return items


def is_playable(item, today, active):
    if item.get('event') and item['event'] not in active:
        return False
    if item.get('valid_from') and today < _day(item['valid_from']):
        return False
    if item.get('valid_until') and today > _day(item['valid_until']):
        return False
    return True


def arrange(items, today, events):
    """오늘 재생할 순서. 상시 장면 사이에 클립을 고르게 섞고, 행사 항목은 자주 끼워 넣는다."""
    active = {e['id'] for e in events if is_active(e, today)}
    usable = [i for i in items if is_playable(i, today, active)]
    special = [i for i in usable if i.get('event')]
    regular = [i for i in usable if not i.get('event')]
    built = [i for i in regular if i['type'] == 'scene']
    clips = [i for i in regular if i['type'] == 'clip']
    mixed = []
    if built:
        per = -(-len(clips) // len(built))
        for n, item in enumerate(built):
            mixed.append(item)
            mixed += clips[n::len(built)][:per]
    else:
        mixed = clips
    if not special:
        return mixed
    out, turn = [], 0
    for n, item in enumerate(mixed):
        if n % EVENT_EVERY == 0:
            out.append(special[turn % len(special)])
            turn += 1
        out.append(item)
    return out + special[turn:] if mixed else special


def event_messages(events, today):
    """활성 행사의 문구. {newyear_days} 는 새해까지 남은 일수."""
    days = (date(today.year + 1, 1, 1) - today).days
    return [m.replace('{newyear_days}', str(days))
            for e in events if is_active(e, today) for m in e.get('messages', [])]


class Library:
    """디렉터리를 감시하며 읽는다. 읽기에 실패하면 마지막 정상 상태를 유지한다."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.items, self.events = [], []
        self.signature = None
        self.today = None

    def _signature(self):
        """설정 파일과 클립 디렉터리의 수정 시각. 파일 수와 무관하게 빠르다.

        파일 추가·삭제·이름 바꾸기(도구들의 저장 방식)는 디렉터리 시각을 바꾼다."""
        clips = self.directory / 'clips'
        paths = [self.directory / 'catalog.json', self.directory / 'events.json', clips]
        if clips.is_dir():
            paths += sorted(p for p in clips.iterdir() if p.is_dir())
        out = []
        for p in paths:
            try:
                st = p.stat()
                out.append((p.name, st.st_mtime_ns, st.st_size))
            except OSError:
                out.append((p.name, 0, 0))
        return tuple(out)

    def refresh(self, today):
        """파일이나 날짜가 바뀌었으면 다시 읽고 True."""
        try:
            signature = self._signature()
            if signature == self.signature and today == self.today:
                return False
            self.signature, self.today = signature, today
            events = load_events(self.directory / 'events.json')
            self.items = load_library(self.directory, events)
            self.events = events
            return True
        except Exception:
            log.exception('content reload failed, keeping previous')
            return False

    def playlist(self):
        return arrange(self.items, self.today, self.events)
