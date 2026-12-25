"""날씨 전망과 생활 안내(순수 계산). 기상특보가 아니라 간단한 기준이다. Python 3.7.

오전(0~11시)에는 오늘, 정오부터는 내일을 알려 준다.
"""
from datetime import timedelta

# (기준, 문구 두 줄, 그림). 위에 있는 것이 더 중요하다.
COLD_WAVE, COLD, HEAT_WAVE, HEAT, SWING, DRY = -12, -5, 33, 31, 10, 30


def target(now):
    """(날짜, '오늘'|'내일')."""
    if now.hour < 12:
        return now.date(), '오늘'
    return now.date() + timedelta(days=1), '내일'


def outlook(temps, hours, now):
    """{'day', 'rows', 'curve', 'wet', 'now'}. 자료가 없으면 None.

    curve: [(시, 기온)], wet: [(시, '눈'|'비')], now: 오늘이면 지금 시각(시), 내일이면 None.

    temps: [(시각, 기온, 체감)], hours: [(그 시각까지 한 시간, '눈'|'비'|None)]."""
    date, day = target(now)
    rows = []
    for label, first, last in (('오전', 0, 11), ('오후', 12, 23)):
        picked = [(t, f) for when, t, f in temps if when.date() == date and first <= when.hour <= last]
        if not picked:
            return None
        kinds = [k for end, k in hours
                 if (end - timedelta(hours=1)).date() == date
                 and first <= (end - timedelta(hours=1)).hour <= last and k]
        rows.append({'label': label, 'low': min(t for t, _ in picked),
                     'high': max(t for t, _ in picked), 'feels_low': min(f for _, f in picked),
                     'feels_high': max(f for _, f in picked),
                     'sky': '눈' if '눈' in kinds else '비' if kinds else None})
    curve = [(when.hour, t) for when, t, _ in temps if when.date() == date]
    wet = [((end - timedelta(hours=1)).hour, kind) for end, kind in hours
           if kind and (end - timedelta(hours=1)).date() == date]
    return {'day': day, 'rows': rows, 'curve': curve, 'wet': wet,
            'now': now.hour + now.minute / 60.0 if day == '오늘' else None}


def advice(view, humidity):
    """그날의 안내 최대 두 개 [{'icon', 'lines': [두 줄]}]. 알릴 것이 없으면 []."""
    low = min(r['low'] for r in view['rows'])
    high = max(r['high'] for r in view['rows'])
    feels_high = max(r['feels_high'] for r in view['rows'])
    skies = [r['sky'] for r in view['rows']]
    day = view['day']
    found = []

    def add(icon, first, second):
        found.append({'icon': icon, 'lines': [first, second]})

    if low <= COLD_WAVE:
        add('cold', day + ' 한파', '단단히 입어요')
    if feels_high >= HEAT_WAVE:
        add('hot', day + ' 폭염', '수분 챙겨요')
    if '눈' in skies:
        add('snow', day + ' 눈 소식', '빙판길 조심')
    if '비' in skies:
        add('rain', day + ' 비 소식', '우산 챙기세요')
    if COLD_WAVE < low <= COLD:
        add('cold', '많이 추워요', '장갑 챙기세요')
    if HEAT <= feels_high < HEAT_WAVE:
        add('hot', '무척 더워요', '열사병 주의')
    if high - low >= SWING:
        add('swing', '일교차 커요', '겉옷 챙기세요')
    if humidity <= DRY:
        add('drop', '공기가 건조', '물·보습 챙겨요')
    return found[:2]


def comfort(humidity):
    if humidity <= 30:
        return '건조해요'
    if humidity >= 70:
        return '습해요'
    return '쾌적해요'
