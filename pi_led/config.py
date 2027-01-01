import json
from pathlib import Path

from . import userenv
from .scenes import REGISTRY

PWM_MODES = ('software', 'hardware', 'managed-hardware')


def validate(cfg):
    def integer(obj, key, low, high):
        v = obj.get(key)
        if type(v) is not int or not low <= v <= high:
            raise ValueError('%s must be an integer in %d..%d' % (key, low, high))

    integer(cfg, 'width', 16, 256)
    integer(cfg, 'height', 16, 128)
    integer(cfg, 'fps', 1, 120)
    content = cfg.get('content')
    if content is not None and not isinstance(content.get('dir'), str):
        raise ValueError('content.dir is required')
    if content is None and not cfg.get('playlist'):
        raise ValueError('playlist is empty')
    for item in cfg.get('playlist') or []:
        if item.get('scene') not in REGISTRY:
            raise ValueError('unknown scene: %r' % item.get('scene'))
        seconds = item.get('seconds')
        if not isinstance(seconds, (int, float)) or seconds <= 0:
            raise ValueError('seconds must be positive')
    news = cfg.get('news')
    if news is not None:
        integer(news, 'every', 1, 100)
        if news.get('font', 9) not in (7, 9, 11):
            raise ValueError('news.font must be 7, 9 or 11')
        if not all(f.get('name') and str(f.get('url', '')).startswith('https://')
                   for f in news.get('feeds', [])) or not news.get('feeds'):
            raise ValueError('news feeds need name and https url')
    for item in _interludes(cfg):
        if item.get('scene') not in REGISTRY:
            raise ValueError('unknown interlude scene')
        seconds = item.get('seconds')
        if not isinstance(seconds, (int, float)) or seconds <= 0:
            raise ValueError('interlude seconds must be positive')
    if 'interlude_every' in cfg:
        integer(cfg, 'interlude_every', 1, 1000)
    indoor = cfg.get('indoor')
    if indoor is not None:
        parts = str(indoor.get('address', '')).split(':')
        if len(parts) != 6 or not all(len(p) == 2 and all(c in '0123456789abcdefABCDEF' for c in p)
                                      for p in parts):
            raise ValueError('indoor.address must be a Bluetooth MAC')
        if not 1 <= indoor.get('channel', 1) <= 30:
            raise ValueError('indoor.channel must be 1..30')
    weather = cfg.get('weather')
    if weather is not None:
        if not (isinstance(weather.get('name'), str)
                and -90 <= weather.get('latitude', 999) <= 90
                and -180 <= weather.get('longitude', 999) <= 180):
            raise ValueError('weather needs name, latitude, longitude')
    if 'hub75' in cfg:
        integer(cfg['hub75'], 'brightness_percent', 1, 100)
        if cfg['hub75'].get('pwm_mode') not in PWM_MODES:
            raise ValueError('pwm_mode must be one of: ' + ', '.join(PWM_MODES))
    if 'transition_ms' in cfg:
        integer(cfg, 'transition_ms', 0, 5000)
    return cfg


def _interludes(cfg):
    value = cfg.get('interlude') or []
    return value if isinstance(value, list) else [value]


def load(path):
    """path 옆 ../local/ 의 weather.json(지역), indoor.json(실내 센서), .env(사용자 설정)로 덮어쓴다(git 제외 파일)."""
    path = Path(path)
    cfg = json.loads(path.read_text(encoding='utf-8'))
    override = path.resolve().parent.parent / 'local' / 'weather.json'
    if override.is_file():
        cfg['weather'] = json.loads(override.read_text(encoding='utf-8'))
    indoor = override.with_name('indoor.json')          # 센서 모듈 주소(git 제외)
    if indoor.is_file():
        cfg['indoor'] = json.loads(indoor.read_text(encoding='utf-8'))
    userenv.apply(cfg, userenv.read(override.with_name('.env')))
    return validate(cfg)


def playlist(cfg):
    """interlude(시계, 날씨)를 interlude_every 개 장면마다 앞에 끼워 넣는다."""
    interludes = _interludes(cfg)
    out = []
    for n, item in enumerate(cfg['playlist']):
        if n % cfg.get('interlude_every', 1) == 0:
            out += interludes
        out.append(item)
    return out
