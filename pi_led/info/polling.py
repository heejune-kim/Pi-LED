"""주기 수집 공통 틀(Template Method). 하위 클래스는 fetch_value() 만 구현한다.
렌더 루프와 분리된 스레드에서 돌며, 실패하면 마지막 성공값을 유지하고 백오프한다."""
import logging
import threading
import time

log = logging.getLogger('pi_led.info.polling')


class Feed:
    """렌더 루프 밖의 데몬 스레드에서 도는 수집원. 하위 클래스는 run(stop) 을 구현한다."""

    name = 'feed'

    def run(self, stop):
        raise NotImplementedError

    def start(self, stop):
        threading.Thread(target=self.run, args=(stop,), daemon=True, name=self.name).start()


class Poller(Feed):
    name = 'poller'
    refresh_s = 600
    expire_s = 3600
    retry_s = 30

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.cache = None          # (수집 시각, 값). 튜플 교체는 원자적이다
        self.delay = self.retry_s

    def fetch_value(self):
        raise NotImplementedError

    def refresh(self):
        """수집하고 다음 시도까지의 초를 돌려준다."""
        try:
            self.cache = (self.clock(), self.fetch_value())
        except Exception as exc:          # 수집 오류가 스레드를 죽이면 안 된다
            log.warning('%s fetch failed: %s', self.name, type(exc).__name__)
            delay, self.delay = self.delay, min(self.delay * 2, self.refresh_s)
            return delay
        self.delay = self.retry_s
        return self.refresh_s

    def age(self):
        return None if self.cache is None else self.clock() - self.cache[0]

    def value(self):
        """만료 전의 마지막 성공값, 없으면 None."""
        cache = self.cache
        if cache is None or self.clock() - cache[0] > self.expire_s:
            return None
        return cache[1]

    def run(self, stop):
        while not stop.is_set():
            stop.wait(self.refresh())
