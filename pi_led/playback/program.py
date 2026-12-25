"""콘텐츠 항목을 Slot 목록으로 조립한다(Builder). 시계·날씨·뉴스 삽입 규칙은 여기에만 둔다."""
from datetime import datetime

from pi_led import scenes
from pi_led.playback.scheduler import Slot
from pi_led.timeutil import KST


def _content_slot(item, width, height, seed):
    def make():
        if item['type'] == 'clip':
            return scenes.create('media:' + item['path'], width, height, seed)
        cls = scenes.REGISTRY[item['scene']]
        return cls(width, height, seed, **item.get('params', {}))
    return Slot(item['id'], item['seconds'], make)


def build(cfg, items, news=None, weather=None):
    width, height = cfg['width'], cfg['height']
    interludes = cfg.get('interlude') or []
    between = cfg.get('interlude_every', 1)        # 몇 항목마다 시계·날씨를 넣을지
    every = (cfg.get('news') or {}).get('every', 0)
    slots, seen = [], {}
    for n, item in enumerate(items):
        # 행사 항목은 여러 번 나온다. 위치를 id 로 기억하므로 뒤의 것은 번호를 붙인다.
        seen[item['id']] = seen.get(item['id'], 0) + 1
        if seen[item['id']] > 1:
            item = dict(item, id='%s#%d' % (item['id'], seen[item['id']]))
        if every and news is not None and n and n % every == 0:
            slots.append(_news_slot(item['id'], width, height, news))
        for extra in (interludes if n % between == 0 else []):
            slots.append(Slot('%s@%s' % (extra['scene'], item['id']), extra['seconds'],
                              lambda name=extra['scene']: scenes.create(name, width, height),
                              extra['scene']))
            if extra['scene'] == 'weather' and weather is not None:
                slots.append(_forecast_slot(item['id'], width, height, weather))
        slots.append(_content_slot(item, width, height, n + 1))
    return slots


def _forecast_slot(anchor, width, height, weather):
    def make():
        info = weather.forecast()
        if info is None:
            return None              # 비·눈 소식이 없으면 건너뛴다
        return scenes.REGISTRY['forecast'](width, height, info=info)
    return Slot('forecast@' + anchor, 5, make, 'forecast')


def _news_slot(anchor, width, height, news):
    def make():
        entry = news.next_headline()
        if entry is None:
            return None              # 뉴스가 없으면 건너뛴다
        source, when, headline = entry
        label = '%s %s' % (source, datetime.fromtimestamp(when, KST).strftime('%H:%M'))
        return scenes.REGISTRY['news'](width, height, source=label, headline=headline)
    return Slot('news@' + anchor, 15, make, 'news')
