"""Slot 목록을 차례로 재생한다. 장면은 선택될 때 만들고(lazy), 실패하면 건너뛴다."""
import logging

from pi_led import scenes

log = logging.getLogger('pi_led.playback.scheduler')

MAX_DT_MS = 1000


class Slot:
    """재생 항목. id 로 위치를 기억하며 make() 는 Scene 또는 None(건너뜀)을 돌려준다."""

    def __init__(self, slot_id, seconds, make, title=None):
        self.id, self.seconds, self.make = slot_id, seconds, make
        self.title = title or slot_id


class Scheduler:
    def __init__(self, playlist, width, height, seed=0, factory=None, transition_ms=0):
        factory = factory or scenes.create

        def slot(n, item):
            return Slot('%d:%s' % (n, item['scene']), item['seconds'],
                        lambda: factory(item['scene'], width, height, seed + n), item['scene'])

        self.paused = False
        self.errors = 0
        self.transition_ms = transition_ms
        self.index = 0
        self.elapsed_ms = 0.0
        self.slots = []
        self._scene = None
        self.set_slots([slot(n, item) for n, item in enumerate(playlist)])

    def set_slots(self, slots):
        """목록을 교체한다. 재생 중인 항목이 남아 있으면 끊지 않고 이어 간다."""
        if not slots:
            raise ValueError('empty playlist')
        current = self.slots[self.index].id if self.slots else None
        ids = [s.id for s in slots]
        self.slots = slots
        if current in ids:
            self.index = ids.index(current)
        else:
            self.index %= len(slots)
            self._scene, self.elapsed_ms = None, 0.0

    @property
    def slot(self):
        return self.slots[self.index]

    @property
    def scene(self):
        """현재 장면. 만들 수 없으면 None."""
        if self._scene is None:
            try:
                self._scene = self.slot.make()
            except Exception:
                self.errors += 1
                log.exception('cannot create %s', self.slot.id)
        return self._scene

    def duration_ms(self):
        seconds = getattr(self._scene, 'seconds', None) or self.slot.seconds
        return seconds * 1000.0

    def select(self, index):
        self.index = index % len(self.slots)
        self.elapsed_ms, self._scene = 0.0, None

    def select_id(self, slot_id):
        for n, s in enumerate(self.slots):
            if s.id == slot_id:
                self.select(n)
                return True
        return False

    def next(self):
        self.select(self.index + 1)

    def previous(self):
        self.select(self.index - 1)

    def restart(self):
        self.elapsed_ms = 0.0
        if self._scene is not None:
            self._scene.reset()

    def tick(self, dt_ms):
        if self.paused:
            return
        # 일시 정지·절전 뒤의 큰 간격을 따라잡지 않는다.
        self.elapsed_ms += max(0.0, min(dt_ms, MAX_DT_MS))
        if self.elapsed_ms >= self.duration_ms() and len(self.slots) > 1:
            self.next()

    def render(self, frame, snapshot):
        for _ in range(len(self.slots)):
            scene = self.scene
            if scene is not None:
                try:
                    scene.render(frame, self.elapsed_ms, snapshot)
                    self._fade(frame)
                    return
                except Exception:
                    self.errors += 1
                    log.exception('scene %s failed', self.slot.id)
            self.next()
        frame.clear()

    def _fade(self, frame):
        """장면 시작은 밝아지고, 다음 장면이 있으면 끝에서 어두워진다."""
        if self.transition_ms <= 0:
            return
        level = self.elapsed_ms / self.transition_ms
        if len(self.slots) > 1:
            level = min(level, (self.duration_ms() - self.elapsed_ms) / self.transition_ms)
        if level < 1.0:
            k = max(0, int(level * 256))
            frame.buf[:] = frame.buf.translate(bytes(v * k // 256 for v in range(256)))
