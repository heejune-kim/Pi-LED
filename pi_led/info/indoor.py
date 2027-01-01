"""실내 온습도: 블루투스 SPP 로 DUE 센서 보드가 보내는 줄을 받는다(docs/PROTOCOL.md). Python 3.7.

받기만 한다. 연결이 안 되면 간격을 늘려 가며 다시 시도한다(블루투스를 스피커와 함께 쓰므로).
"""
import json
import logging
import re
import socket
import threading
import time
from datetime import datetime
from pathlib import Path

from pi_led.fsutil import write_atomic
from pi_led.info.polling import Feed
from pi_led.timeutil import now_kst

log = logging.getLogger('pi_led.info.indoor')

_REPORT = re.compile(r'^T=(-?\d+\.\d) C  RH=(\d+\.\d) %  PIR=([01])$')
FRESH_S = 30                  # 이보다 오래된 값은 보여주지 않는다(보드는 2초마다 보낸다)
RETRY_S, RETRY_MAX_S = 15, 300
SAVE_EVERY_S = 60              # 감지 중일 때 파일을 다시 쓰는 간격(SD 카드 아끼기)
TIME_FORMAT = '%Y-%m-%dT%H:%M:%S+09:00'
ON_DEMAND_WAIT_S = 12          # API 요청이 새 값을 기다리는 최대 시간
_MOTION = re.compile(r'(?:  PIR=([01])|^PIR (MOTION|idle) @\d+\.\d+s)$')


def parse_motion(line):
    """움직임 상태가 담긴 줄이면 True(감지 중)/False, 아니면 None."""
    match = _MOTION.search(line) if line.startswith(('T=', 'SENSOR ERROR', 'PIR ')) else None
    if not match:
        return None
    return match.group(1) == '1' if match.group(1) else match.group(2) == 'MOTION'


def parse(line):
    """주기 보고면 {'temp', 'humidity'}, 센서 오류면 False, 그 밖의 줄은 None."""
    if line.startswith('SENSOR ERROR'):
        return False
    match = _REPORT.match(line)
    if not match:
        return None
    return {'temp': float(match.group(1)), 'humidity': float(match.group(2))}


def connect(address, channel):
    sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
    try:
        sock.settimeout(FRESH_S)
        sock.connect((address, channel))
    except OSError:
        sock.close()
        raise
    return sock


class Provider(Feed):
    name = 'indoor'

    def __init__(self, settings, connector=connect, clock=time.monotonic, wall=now_kst,
                 store_file=None):
        self.address, self.channel = settings['address'], settings.get('channel', 1)
        self.connector, self.clock = connector, clock
        self.latest = None            # (받은 시각, 값). 튜플 교체는 원자적이다
        self.wall = wall
        self.pir = None               # (받은 시각, 감지 중인지)
        # 마지막으로 감지 중이던 KST 시각. 이력은 남기지 않고 이 값 하나만 파일에 둔다.
        self.motion, self.saved = None, None
        self.store_file = Path(store_file) if store_file else None
        if self.store_file:
            try:
                text = json.loads(self.store_file.read_text(encoding='utf-8'))['last_motion_at']
                self.motion = datetime.strptime(text, TIME_FORMAT)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        self.wake = threading.Event()         # 다시 연결을 기다리는 수신 스레드를 깨운다
        self.changed = threading.Condition()  # 새 값이 왔거나 연결에 실패했다
        self.failures = 0
        self.asked = None                     # 마지막으로 깨운 시각

    def feed(self, line):
        moving = parse_motion(line)
        if moving is not None:
            # 'idle' 로 바뀐 순간까지는 감지 중이었다.
            ended = not moving and bool(self.pir and self.pir[1])
            if moving or ended:
                self.motion = self.wall()
                self._save(ended)
            self.pir = (self.clock(), moving)
        value = parse(line)
        if value is False:
            self.latest = None
        elif value:
            self.latest = (self.clock(), value)
            self._notify()

    def _save(self, now):
        """수신 스레드에서만 부른다."""
        if not self.store_file or not (now or self.saved is None
                                       or self.clock() - self.saved >= SAVE_EVERY_S):
            return
        try:
            write_atomic(self.store_file,
                         json.dumps({'last_motion_at': self.motion.strftime(TIME_FORMAT)}))
            self.saved = self.clock()
        except OSError:
            log.warning('cannot save last motion time')

    def _notify(self):
        with self.changed:
            self.changed.notify_all()

    def fetch(self, timeout=ON_DEMAND_WAIT_S):
        """값이 없으면 바로 다시 연결하게 하고 기다린다. 렌더 스레드에서 부르지 않는다.

        연속 요청이 블루투스를 계속 흔들지 않게, 깨우기는 RETRY_S 에 한 번만 한다."""
        if self.get() is not None:
            return
        with self.changed:
            if self.asked is None or self.clock() - self.asked >= RETRY_S:
                self.asked = self.clock()
                failures = self.failures
                self.wake.set()
                self.changed.wait_for(
                    lambda: self.get() is not None or self.failures != failures, timeout)

    def get(self):
        latest = self.latest
        if latest is None or self.clock() - latest[0] > FRESH_S:
            return None
        return latest[1]

    def presence(self):
        """화면용 (지금 감지 중인지, 마지막 감지 KST 시각). 모르는 값은 None. 읽기만 한다."""
        pir, motion = self.pir, self.motion
        live = pir is not None and self.clock() - pir[0] <= FRESH_S
        return pir[1] if live else None, motion

    def status(self, wait=ON_DEMAND_WAIT_S):
        """API 용. 값이 없으면 센서에서 읽어 본다(최대 wait 초). 그래도 없으면 null."""
        self.fetch(wait)
        values, (moving, when) = self.get(), self.presence()
        return {'connected': moving is not None,
                'temperature_c': values['temp'] if values else None,
                'humidity_percent': values['humidity'] if values else None,
                'motion': moving,
                'last_motion_at': when.strftime(TIME_FORMAT) if when else None,
                'seconds_since_motion': (max(0, int((self.wall() - when).total_seconds()))
                                         if when else None)}

    def listen(self, stop):
        """한 번 연결해서 끊길 때까지 읽는다. 읽은 줄 수를 돌려준다."""
        count, buffer = 0, b''
        sock = self.connector(self.address, self.channel)
        try:
            while not stop.is_set():
                data = sock.recv(256)
                if not data:
                    break
                buffer += data
                lines = buffer.split(b'\n')
                buffer = lines.pop()[-256:]
                for line in lines:
                    self.feed(line.decode('ascii', 'replace').rstrip('\r'))
                    count += 1
        except OSError as exc:
            log.warning('indoor link lost: %s', type(exc).__name__)
        finally:
            sock.close()
        return count

    def run(self, stop):
        delay = RETRY_S
        while not stop.is_set():
            try:
                if self.listen(stop):
                    delay = RETRY_S
            except Exception as exc:          # 수신 오류가 스레드를 죽이면 안 된다
                log.warning('indoor connect failed: %s', type(exc).__name__)
            with self.changed:
                self.failures += 1
                self.changed.notify_all()
            if self.wake.wait(delay):          # API 요청이 깨우면 바로 다시 연결
                self.wake.clear()
                delay = RETRY_S
            else:
                delay = min(delay * 2, RETRY_MAX_S)
