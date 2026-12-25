"""프레임 전송 규약(docs/PROTOCOL.md)과 비차단 클라이언트. Python 3.7 호환."""
import socket
import struct
import time

MAGIC = b'PLED'
VERSION = 1
RGB888 = 0
HEADER = struct.Struct('!4sBBHHHII')   # magic ver format flags width height seq length


def pack(width, height, seq, payload):
    if len(payload) != width * height * 3:
        raise ValueError('payload length does not match size')
    return HEADER.pack(MAGIC, VERSION, RGB888, 0, width, height,
                       seq & 0xffffffff, len(payload)) + bytes(payload)


class FrameClient:
    """렌더 루프를 막지 않는다. 전송 중 1개 + 대기 1개만 두고 오래된 대기 프레임은 버린다."""

    def __init__(self, path, width, height, retry_s=1.0, clock=time.monotonic):
        self.path, self.width, self.height = path, width, height
        self.retry_s, self.clock = retry_s, clock
        self.sock = None
        self.next_try = 0.0
        self.seq = 0
        self.dropped = 0
        self.sending = b''
        self.waiting = None

    @property
    def connected(self):
        return self.sock is not None

    def close(self):
        if self.sock is not None:
            self.sock.close()
        self.sock, self.sending, self.waiting = None, b'', None

    def _connect(self):
        if self.clock() < self.next_try:
            return False
        self.next_try = self.clock() + self.retry_s
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(0.2)
            sock.connect(self.path)
            sock.setblocking(False)
        except OSError:
            sock.close()
            return False
        self.sock = sock
        return True

    def send(self, payload):
        self.seq += 1
        data = pack(self.width, self.height, self.seq, payload)
        if self.sock is None and not self._connect():
            self.dropped += 1
            return
        if self.waiting is not None:
            self.dropped += 1
        self.waiting = data
        self.flush()

    def flush(self):
        try:
            while self.sock is not None:
                if not self.sending:
                    if self.waiting is None:
                        return
                    self.sending, self.waiting = memoryview(self.waiting), None
                sent = self.sock.send(self.sending)
                self.sending = self.sending[sent:]
        except BlockingIOError:
            pass
        except OSError:
            self.close()
