"""화면 없이 고정 시각·시드로 프레임을 만든다."""
from datetime import timedelta

from pi_led import scenes
from pi_led.gfx.frame import Frame
from pi_led.scenes.base import Snapshot

DEFAULT_TIME = '2026-12-25T05:08:30'


def render_at(name, seconds, width=64, height=32, seed=1, start=None):
    """장면을 처음부터 seconds 시점까지 진행한 프레임 하나."""
    return next(render_sequence(name, seconds, 1, 30, width, height, seed, start))


def render_sequence(name, seconds, count, fps, width=64, height=32, seed=1, start=None):
    from pi_led.timeutil import parse_time
    start = start or parse_time(DEFAULT_TIME)
    scene = scenes.create(name, width, height, seed)
    for n in range(count):
        t = seconds + n / float(fps)
        frame = Frame(width, height)
        scene.render(frame, t * 1000.0, Snapshot(start + timedelta(seconds=t)))
        yield frame
