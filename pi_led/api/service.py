"""API 와 표시 일정을 렌더러에 붙인다. 설정은 local/api.json(git 제외), 문구는 local/board.json."""
import json
import logging
import os
import secrets
from pathlib import Path

from pi_led.api import server
from pi_led.api.board import Board
from pi_led.api.preview import Previewer
from pi_led.api.store import Store
from pi_led.gfx import kfont

log = logging.getLogger('pi_led.api')
ROOT = Path(__file__).resolve().parents[2]


class Clips:
    """배경으로 쓸 수 있는 클립 id → 파일. 1천 개를 훑는 데 0.4초쯤 걸려 API 스레드에서만 훑는다."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.paths = {}
        self.scan()

    def scan(self):
        self.paths = {'clip.' + p.stem: str(p) for p in self.directory.rglob('*.anim')}

    def __call__(self, key):
        """검사용(API 스레드). 없으면 새로 훑는다."""
        if key not in self.paths:
            self.scan()
        return self.paths.get(key)

    def cached(self, key):
        """표시용(렌더 스레드). 훑지 않는다."""
        return self.paths.get(key)

    def names(self):
        self.scan()
        return sorted(self.paths)


def attach(engine, root=ROOT):
    """api.json 이 있을 때만 켠다. 여기서 실패해도 전광판은 그대로 돈다."""
    try:
        _attach(engine, Path(root))
    except Exception:
        engine.board = None
        log.exception('api disabled')


def _attach(engine, root):
    local = root / 'local'
    try:
        settings = json.loads((local / 'api.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return
    content = (engine.cfg.get('content') or {}).get('dir', 'content')
    clips = Clips(root / content / 'clips')
    store = Store(local / 'board.json', clips)
    for size in (9, 11):                 # 첫 문구에서 글꼴을 읽느라 멈칫하지 않게
        kfont.load(size)
    engine.board = Board(store, engine.frame.width, engine.frame.height, engine.clock,
                         media=clips.cached)
    server.start(store, settings, engine.stop, clips.names,
                 engine.indoor.status if engine.indoor else None,
                 Previewer(clips, engine.frame.width, engine.frame.height, engine.fps,
                           (engine.cfg.get('hub75') or {}).get('brightness_percent', 10)))


def setup(local, bind=None, port=8065):
    """설정 파일을 만든다. 이미 있으면 토큰은 그대로 두고 주소·포트만 바꾼다."""
    path = Path(local) / 'api.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        token = json.loads(path.read_text(encoding='utf-8'))['token']
    except (OSError, ValueError, KeyError):
        token = secrets.token_urlsafe(32)
    handle = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, 'w') as out:
        json.dump({'bind': bind or ['127.0.0.1'], 'port': port, 'token': token}, out)
    return path
