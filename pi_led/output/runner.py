"""렌더러 → 출력 데몬. 일반 사용자 권한으로 실행한다."""
import logging
import signal
import threading
import time

from pi_led.api import service
from pi_led.output.protocol import FrameClient
from pi_led.sim.server import make_engine


def run(cfg, socket_path, seed=1, max_frames=None):
    logging.basicConfig(level=logging.INFO, format='%(name)s: %(message)s')
    engine = make_engine(cfg, seed)
    service.attach(engine)
    client = FrameClient(socket_path, cfg['width'], cfg['height'])
    stop = engine.stop
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
    period = 1.0 / cfg['fps']
    last = deadline = time.monotonic()
    try:
        while not stop.is_set() and (max_frames is None or engine.seq < max_frames):
            now = time.monotonic()
            engine.step((now - last) * 1000)
            last = now
            client.send(engine.data)
            deadline = max(deadline + period, time.monotonic())
            stop.wait(deadline - time.monotonic())
    finally:
        client.close()
    print('frames=%d dropped=%d' % (engine.seq, client.dropped))
