"""사용자가 고치는 설정 파일 local/.env (KEY=값). 설정 파일(config)의 값을 덮어쓴다.

잘못 적은 줄은 건너뛰고 경고만 남긴다(오타로 화면이 꺼지지 않게).
"""
import logging
import os

log = logging.getLogger('pi_led.userenv')

# 이름: (최소, 최대, 바꾼 뒤 다시 켤 것, 설명)
KEYS = {
    'BRIGHTNESS': (1, 100, 'daemon', 'LED 밝기(%)'),
    'CLOCK_EVERY': (1, 1000, 'renderer', '애니 몇 개마다 시계·날씨·눈비를 보여줄지'),
    'CLOCK_SECONDS': (1, 60, 'renderer', '시계 표시 시간(초)'),
    'WEATHER_SECONDS': (1, 60, 'renderer', '날씨 화면 한 장의 표시 시간(초)'),
    'NEWS_EVERY': (1, 100, 'renderer', '애니 몇 개마다 뉴스를 보여줄지'),
    'NEWS_FONT': (7, 11, 'renderer', '뉴스 본문 글자 크기(7, 9, 11)'),
}


def parse_value(key, text):
    """범위 안의 정수로. 아니면 ValueError."""
    if key not in KEYS:
        raise ValueError('모르는 이름입니다: %s' % key)
    low, high = KEYS[key][:2]
    try:
        value = int(text)
    except ValueError:
        value = None
    if value is None or not low <= value <= high:
        raise ValueError('%s 는 %d~%d 사이의 정수여야 합니다' % (key, low, high))
    if key == 'NEWS_FONT' and value not in (7, 9, 11):
        raise ValueError('NEWS_FONT 는 7, 9, 11 중 하나여야 합니다')
    return value


def read(path):
    """{이름: 정수}. 파일이 없으면 {}."""
    try:
        with open(str(path), encoding='utf-8') as f:
            lines = f.read(10000).splitlines()
    except (OSError, UnicodeError):
        return {}
    out = {}
    for line in lines:
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        key, _, text = line.partition('=')
        try:
            out[key.strip()] = parse_value(key.strip(), text.strip())
        except ValueError as exc:
            log.warning('%s: %s', path, exc)
    return out


def write(path, values):
    """설명이 달린 파일로 저장한다. 적지 않은 항목은 주석으로 안내한다."""
    lines = ['# Pi LED 설정. 고친 뒤 `pi-led apply` (또는 `pi-led set 이름 값`).']
    for key, (low, high, _, text) in KEYS.items():
        lines.append('# %s (%d~%d)' % (text, low, high))
        lines.append('%s=%d' % (key, values[key]) if key in values else '#%s=' % key)
    tmp = str(path) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    os.replace(tmp, str(path))


def apply(cfg, values):
    """설정 dict 에 덮어쓴다."""
    if 'BRIGHTNESS' in values:
        cfg.setdefault('hub75', {})['brightness_percent'] = values['BRIGHTNESS']
    if 'CLOCK_EVERY' in values:
        cfg['interlude_every'] = values['CLOCK_EVERY']
    for key, scene in (('CLOCK_SECONDS', 'clock'), ('WEATHER_SECONDS', 'weather')):
        if key in values:
            for item in cfg.get('interlude') or []:
                if item.get('scene') == scene:
                    item['seconds'] = values[key]
    if 'NEWS_EVERY' in values and cfg.get('news'):
        cfg['news']['every'] = values['NEWS_EVERY']
    if 'NEWS_FONT' in values and cfg.get('news'):
        cfg['news']['font'] = values['NEWS_FONT']
    return cfg
