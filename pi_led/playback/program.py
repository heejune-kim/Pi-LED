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


def build(cfg, items, news=None, weather=None, indoor=None):
    width, height = cfg['width'], cfg['height']
    interludes = cfg.get('interlude') or []
    between = cfg.get('interlude_every', 1)        # 몇 항목마다 시계·날씨를 넣을지
    every = (cfg.get('news') or {}).get('every', 0)
    news_size = (cfg.get('news') or {}).get('font', 9)
    slots, seen = [], {}
    for n, item in enumerate(items):
        # 행사 항목은 여러 번 나온다. 위치를 id 로 기억하므로 뒤의 것은 번호를 붙인다.
        seen[item['id']] = seen.get(item['id'], 0) + 1
        if seen[item['id']] > 1:
            item = dict(item, id='%s#%d' % (item['id'], seen[item['id']]))
        if every and news is not None and n and n % every == 0:
            slots.append(_news_slot(item['id'], width, height, news, news_size))
        for extra in (interludes if n % between == 0 else []):
            slots.append(Slot('%s@%s' % (extra['scene'], item['id']), extra['seconds'],
                              lambda name=extra['scene']: scenes.create(name, width, height),
                              extra['scene']))
            if extra['scene'] == 'weather' and weather is not None:
                slots.append(_forecast_slot(item['id'], width, height, weather, extra['seconds']))
                slots += [_extra_slot(item['id'], n, width, height, weather, extra['seconds'])
                          for n in range(_EXTRA_PAGES)]
        if indoor is not None and interludes and n % between == 0:
            slots.append(_indoor_slot(item['id'], width, height, indoor, interludes[-1]['seconds']))
            if (cfg.get('indoor') or {}).get('show_motion'):       # 기본은 API 로만 제공
                slots.append(_motion_slot(item['id'], width, height, indoor,
                                          interludes[-1]['seconds']))
        slots.append(_content_slot(item, width, height, n + 1))
    return slots


def _optional_slot(kind, anchor, seconds, data, build):
    """보여줄 것이 있을 때만 장면을 만드는 Slot. data() 가 None 이면 건너뛴다."""
    def make():
        value = data()
        return None if value is None else build(value)
    return Slot('%s@%s' % (kind, anchor), seconds, make, kind)


def _forecast_slot(anchor, width, height, weather, seconds=7):
    return _optional_slot('forecast', anchor, seconds, weather.forecast,
                          lambda info: scenes.REGISTRY['forecast'](width, height, info=info))


_EXTRA_PAGES = 4                              # 습도, 전망, 안내 두 장


def _extra_slot(anchor, index, width, height, weather, seconds=7):
    def page():
        pages = weather.extra_pages()
        return pages[index] if index < len(pages) else None     # 알릴 것이 없으면 건너뛴다

    slot = _optional_slot('extra', anchor, seconds, page,
                          lambda found: scenes.REGISTRY[found[0]](width, height, info=found[1]))
    slot.id, slot.title = '%s#%d' % (slot.id, index), 'weather_page'
    return slot


def _indoor_slot(anchor, width, height, indoor, seconds):
    return _optional_slot('indoor', anchor, seconds, indoor.get,    # 센서가 꺼지면 건너뛴다
                          lambda info: scenes.REGISTRY['indoor'](width, height, info=info))


def _motion_slot(anchor, width, height, indoor, seconds):
    def known():                              # 센서도 꺼져 있고 기록도 없으면 건너뛴다
        return None if indoor.presence() == (None, None) else True

    return _optional_slot('motion', anchor, seconds, known,
                          lambda _: scenes.REGISTRY['motion'](width, height))


def _news_slot(anchor, width, height, news, size=9):
    def build(entry):
        source, when, headline = entry
        label = '%s %s' % (source, datetime.fromtimestamp(when, KST).strftime('%H:%M'))
        return scenes.REGISTRY['news'](width, height, source=label, headline=headline, size=size)
    return _optional_slot('news', anchor, 15, news.next_headline, build)
