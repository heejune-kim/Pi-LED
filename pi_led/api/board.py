"""언제 어떤 문구를 보여줄지 정한다. 애니메이션 하나가 끝날 때마다 animation_done() 을 부른다."""
import logging
import time

from pi_led import scenes
from pi_led.api import markup, store as store_module
from pi_led.scenes.board import BoardMessage

log = logging.getLogger('pi_led.api')


def build_scene(key, body, media, width, height):
    """저장된 문구 → 장면. 패널 표시와 API 미리보기가 같이 쓴다. media: 클립 id → 경로."""
    background = body['background']
    if background is not None:
        name = background
        if background.startswith('clip.'):
            path = media(background)
            name = path and 'media:%s' % path            # 지워진 클립이면 배경 없이
        background = name and scenes.create(name, width, height, int(key, 16) & 0xFFFF)
    return BoardMessage(width, height,
                        chars=markup.parse(body['text'], markup.color_of(body['color'])),
                        mode=body['mode'], direction=body['direction'], speed=body['speed'],
                        seconds=body['seconds'], background=background,
                        brightness=body['background_brightness'])


class Board:
    def __init__(self, store, width, height, clock, monotonic=time.monotonic, media=None):
        self.store, self.width, self.height = store, width, height
        self.clock, self.monotonic = clock, monotonic      # clock: KST naive datetime
        self.media = media or store.media                  # 클립 id → 경로(렌더 스레드에서 부른다)
        self.state = {}                # id → [revision, 마지막 표시 뒤 애니 수, 끝난 시각]
        self.queue = []
        self.current = None            # (id, revision, scene)
        self.elapsed_ms = 0.0

    def _state(self, key, revision):
        state = self.state.get(key)
        if state is None or state[0] != revision:
            state = self.state[key] = [revision, None, None]    # 아직 한 번도 안 보여줌
        return state

    def _active(self, body):
        if not body['enabled']:
            return False
        now = self.clock()
        if body['start'] and now < store_module.parse_time(body['start']):
            return False
        return not (body['end'] and now >= store_module.parse_time(body['end']))

    def _due(self, body, state):
        if state[2] is None:
            return True
        repeat = body['repeat']
        if 'every_scenes' in repeat:
            return state[1] >= repeat['every_scenes']
        return self.monotonic() - state[2] >= repeat['every_minutes'] * 60

    def animation_done(self):
        """이번 경계에서 보여줄 문구를 줄 세운다."""
        items = self.store.snapshot()
        alive = {key for key, _, _ in items}
        self.state = {k: v for k, v in self.state.items() if k in alive}
        for key, revision, body in items:
            state = self._state(key, revision)
            if state[1] is not None:
                state[1] += 1
            if self._active(body) and self._due(body, state):
                self.queue.append(key)
        self._next()

    def _build(self, key, body):
        return build_scene(key, body, self.media, self.width, self.height)

    def _next(self):
        self.current, self.elapsed_ms = None, 0.0
        latest = {key: (revision, body) for key, revision, body in self.store.snapshot()}
        while self.queue and self.current is None:
            key = self.queue.pop(0)
            if key not in latest or not self._active(latest[key][1]):
                continue
            revision, body = latest[key]
            try:
                self.current = (key, revision, self._build(key, body))
                log.info('board show %s', key)
            except Exception:                       # 한 건이 재생을 멈추면 안 된다
                log.exception('cannot show message %s', key)
                self._finished(key, revision)

    def _finished(self, key, revision):
        state = self._state(key, revision)
        state[1], state[2] = 0, self.monotonic()

    def render(self, frame, advance_ms, snapshot):
        """보여줄 문구가 있으면 그리고 True. 그 사이 다른 장면은 멈춰 있는다."""
        if self.current is None:
            return False
        key, revision, scene = self.current
        live = {k: r for k, r, _ in self.store.snapshot()}
        if live.get(key) != revision:              # 지우거나 고치면 바로 멈춘다
            self._next()
            return self.render(frame, 0, snapshot)
        self.elapsed_ms += advance_ms
        if self.elapsed_ms >= scene.seconds * 1000:
            self._finished(key, revision)
            self._next()
            return self.render(frame, 0, snapshot)
        try:
            scene.render(frame, self.elapsed_ms, snapshot)
        except Exception:
            log.exception('message %s failed', key)
            self._finished(key, revision)
            self._next()
            return False
        return True
