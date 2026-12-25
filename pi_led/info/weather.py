"""Open-Meteo(키 없음) 현재 날씨와 시간별 비·눈 예보. 렌더 루프와 분리된 스레드에서 수집한다."""
import json
import math
import time
from datetime import datetime, timedelta
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pi_led.info import outlook
from pi_led.info.polling import Poller
from pi_led.timeutil import KST

URL = 'https://api.open-meteo.com/v1/forecast?'
REFRESH_S, EXPIRE_S = 300, 3600
FORECAST_DAYS = 3               # 오늘 0시부터 모레까지
WET_MM = 0.1                     # 한 시간 강수량이 이 이상이면 비·눈으로 본다
_SNOW_CODES = (71, 73, 75, 77, 85, 86)

_CODES = ((0, 0, '맑음'), (1, 2, '구름'), (3, 3, '흐림'), (45, 48, '안개'), (51, 57, '이슬비'),
          (61, 67, '비'), (71, 77, '눈'), (80, 82, '소나기'), (85, 86, '눈'), (95, 99, '뇌우'))


def describe(code):
    return next((name for low, high, name in _CODES if low <= code <= high), '날씨')


def parse(payload):
    cur = payload['current']
    temp = float(cur['temperature_2m'])
    daily = payload.get('daily') or {}
    sun = {}                              # {'YYYY-MM-DD': (일출 'HH:MM', 일몰 'HH:MM')}
    for day, rise, down in zip(daily.get('time') or [], daily.get('sunrise') or [],
                               daily.get('sunset') or []):
        sun[str(day)] = (str(rise)[-5:], str(down)[-5:])
    return {'temp': temp, 'feels': float(cur.get('apparent_temperature', temp)),
            'humidity': int(cur['relative_humidity_2m']), 'code': int(cur['weather_code']),
            'hours': parse_hours(payload.get('hourly')),
            'temps': parse_temps(payload.get('hourly')), 'sun': sun}


def parse_temps(hourly):
    """[(시각, 기온, 체감)]. 형식이 틀리면 []."""
    try:
        return [(datetime.strptime(when, '%Y-%m-%dT%H:%M').replace(tzinfo=KST),
                 float(temp), float(feels))
                for when, temp, feels in zip(hourly['time'], hourly['temperature_2m'],
                                             hourly['apparent_temperature'])
                if temp is not None and feels is not None]
    except (KeyError, TypeError, ValueError):
        return []


def parse_hours(hourly):
    """[(끝 시각, '눈'|'비'|None)]. 각 값은 그 시각까지 한 시간의 강수다. 형식이 틀리면 []."""
    try:
        out = []
        for when, rain, snow, code in zip(hourly['time'], hourly['precipitation'],
                                          hourly['snowfall'], hourly['weather_code']):
            end = datetime.strptime(when, '%Y-%m-%dT%H:%M').replace(tzinfo=KST)
            kind = None
            if (rain or 0) >= WET_MM:
                kind = '눈' if (snow or 0) > 0 or code in _SNOW_CODES else '비'
            out.append((end, kind))
        return out
    except (KeyError, TypeError, ValueError):
        return []


def _hour(when):
    h = when.hour
    if h == 0:
        return '자정'
    if h == 12:
        return '낮 12시'
    return '%s %d시' % ('오전' if h < 12 else '오후', h % 12)


def forecast_info(hours, now):
    """처음 오는 비·눈 한 번을 화면용 {'kind', 'title', 'lines'} 로.

    비·눈이 없으면 없다고 알리는 내용(kind '없음'). 예보 자료가 없으면 None(안심시키지 않는다)."""
    ahead = [(end, kind) for end, kind in hours if now < end <= now + timedelta(hours=24.99)]
    first = next((n for n, (_, kind) in enumerate(ahead) if kind), None)
    if not ahead:
        return None
    if first is None:
        span = min(24, int(math.ceil((ahead[-1][0] - now).total_seconds() / 3600.0)))
        return {'kind': '없음', 'title': '눈비 없음',
                'lines': ['%d시간 동안' % span, '걱정 마세요']}
    end, kind = ahead[first]
    start = end - timedelta(hours=1)
    stop = next((e - timedelta(hours=1) for e, k in ahead[first:] if not k), None)
    title = kind + ' 소식'
    if start <= now:                                  # 지금 오는 중
        begin = '지금 %s 와요' % ('눈' if kind == '눈' else '비')
        since = now
    else:
        since = start
        if start.date() != now.date():
            title = '내일 ' + kind
        begin = _hour(start) + '부터'
    if stop is None:
        finish = '한동안 계속'
    elif stop.date() != since.date():
        finish = '내일 %d시 갬' % stop.hour
    else:
        finish = _hour(stop) + ' 갬'
    return {'kind': kind, 'title': title, 'lines': [begin, finish]}


def fetch(latitude, longitude, timeout=8):
    query = urlencode({'latitude': latitude, 'longitude': longitude,
                       'current': 'temperature_2m,apparent_temperature,relative_humidity_2m,'
                                  'weather_code',
                       'hourly': 'temperature_2m,apparent_temperature,precipitation,snowfall,'
                                 'weather_code',
                       'daily': 'sunrise,sunset',
                       'forecast_days': FORECAST_DAYS, 'timezone': 'Asia/Seoul'})
    request = Request(URL + query, headers={'User-Agent': 'pi-led'})
    with urlopen(request, timeout=timeout) as response:
        return parse(json.loads(response.read(262144).decode('utf-8')))


class Provider(Poller):
    name = 'weather'
    refresh_s, expire_s = REFRESH_S, EXPIRE_S

    def __init__(self, settings, fetcher=fetch, clock=time.monotonic,
                 now=lambda: datetime.now(KST)):
        super().__init__(clock)
        self.place = settings['name']
        self.position = (settings['latitude'], settings['longitude'])
        self.fetcher, self.now = fetcher, now

    def fetch_value(self):
        return self.fetcher(*self.position)

    def get(self):
        value = self.value()
        if value is None:
            return None
        return dict(value, name=self.place, stale=self.age() > 3 * self.refresh_s)

    def forecast(self):
        value = self.value()
        return forecast_info(value.get('hours', []), self.now()) if value else None

    def extra_pages(self):
        """덧붙임 화면 [(종류, 내용)]: 습도, 전망, 알릴 것이 있으면 안내 최대 두 장."""
        value = self.value()
        if not value:
            return []
        pages = [('humidity', {'humidity': value['humidity']})]
        view = outlook.outlook(value.get('temps', []), value.get('hours', []), self.now())
        if view:
            pages.append(('outlook', view))
            pages += [('advice', a) for a in outlook.advice(view, value['humidity'])]
        return pages
