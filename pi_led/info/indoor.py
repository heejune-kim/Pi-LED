"""실내 온습도: 블루투스 SPP 로 DUE 센서 보드가 보내는 줄을 받는다(docs/PROTOCOL.md). Python 3.7.

받기만 한다. 연결이 안 되면 간격을 늘려 가며 다시 시도한다(블루투스를 스피커와 함께 쓰므로).
"""
import logging
import re
import socket
import threading
import time

log = logging.getLogger('pi_led.info.indoor')

_REPORT = re.compile(r'^T=(-?\d+\.\d) C  RH=(\d+\.\d) %  PIR=([01])$')
FRESH_S = 30                  # 이보다 오래된 값은 보여주지 않는다(보드는 2초마다 보낸다)
RETRY_S, RETRY_MAX_S = 15, 300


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


class Provider:
    def __init__(self, settings, connector=connect, clock=time.monotonic):
        self.address, self.channel = settings['address'], settings.get('channel', 1)
        self.connector, self.clock = connector, clock
        self.latest = None            # (받은 시각, 값). 튜플 교체는 원자적이다

    def feed(self, line):
        value = parse(line)
        if value is False:
            self.latest = None
        elif value:
            self.latest = (self.clock(), value)

    def get(self):
        latest = self.latest
        if latest is None or self.clock() - latest[0] > FRESH_S:
            return None
        return latest[1]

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

    def start(self, stop):
        def loop():
            delay = RETRY_S
            while not stop.is_set():
                try:
                    if self.listen(stop):
                        delay = RETRY_S
                except Exception as exc:          # 수신 오류가 스레드를 죽이면 안 된다
                    log.warning('indoor connect failed: %s', type(exc).__name__)
                stop.wait(delay)
                delay = min(delay * 2, RETRY_MAX_S)
        threading.Thread(target=loop, daemon=True, name='indoor').start()
