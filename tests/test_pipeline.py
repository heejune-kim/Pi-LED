"""프로토콜과 C++ 데몬(mock 출력) 통합 테스트. GPIO 를 열지 않는다."""
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from pi_led.gfx import accel
from pi_led import config
from pi_led.output import offline, protocol
from pi_led.output.runner import run

ROOT = Path(__file__).resolve().parents[1]


class ProtocolTest(unittest.TestCase):
    def test_header(self):
        data = protocol.pack(64, 32, 5, bytes(6144))
        self.assertEqual(protocol.HEADER.size, 20)
        self.assertEqual(protocol.HEADER.unpack(data[:20]),
                         (b'PLED', 1, 0, 0, 64, 32, 5, 6144))
        with self.assertRaises(ValueError):
            protocol.pack(64, 32, 1, b'x')


@unittest.skipIf(accel.np is None, 'numpy not installed')
class AccelTest(unittest.TestCase):
    def test_numpy_matches_pure_python(self):
        for name, at in (('plasma', 7.3), ('rainbow', 5.5), ('starfield', 8.2),
                         ('fireworks', 4.1), ('meteor', 3.7),
                         ('fire', 3.0), ('balls', 2.5)):
            fast = offline.render_at(name, at).buf
            saved, accel.np = accel.np, None
            try:
                self.assertEqual(offline.render_at(name, at).buf, fast, name)
            finally:
                accel.np = saved


@unittest.skipUnless(os.name == 'posix' and shutil.which('g++'), 'needs POSIX and g++')
class DaemonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = tempfile.mkdtemp()
        cls.binary = os.path.join(cls.build, 'daemon')
        subprocess.run(['g++', '-std=c++11', '-Wall', '-Wextra', '-Werror', '-O1',
                        str(ROOT / 'native' / 'led_daemon.cc'), '-o', cls.binary], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.build)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.sock = os.path.join(self.tmp, 's')
        self.out = Path(self.tmp, 'out.rgb')
        self.proc = self.start()
        self.wait(lambda: os.path.exists(self.sock))

    def start(self):
        return subprocess.Popen([self.binary, '--socket', self.sock, '--mock', str(self.out),
                                 '--timeout-ms', '500'], stderr=subprocess.DEVNULL)

    def tearDown(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        shutil.rmtree(self.tmp)

    def wait(self, condition):
        end = time.monotonic() + 5
        while not condition():
            self.assertLess(time.monotonic(), end, 'timed out')
            time.sleep(0.01)

    def shows(self, value):
        return self.out.is_file() and self.out.read_bytes() == bytes([value]) * 6144

    def client(self):
        c = protocol.FrameClient(self.sock, 64, 32, retry_s=0)
        self.addCleanup(c.close)
        return c

    def test_present_latest_timeout_and_shutdown(self):
        c = self.client()
        for value in (1, 2, 3):
            c.send(bytes([value]) * 6144)
        self.wait(lambda: self.shows(3))
        self.wait(lambda: self.shows(0))          # 입력 두절 → 소등
        c.send(bytes([4]) * 6144)
        self.wait(lambda: self.shows(4))
        self.proc.send_signal(signal.SIGTERM)
        self.assertEqual(self.proc.wait(timeout=5), 0)
        self.assertTrue(self.shows(0))

    def test_partial_writes_bad_header_and_reconnect(self):
        data = protocol.pack(64, 32, 1, bytes([7]) * 6144)
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.sock)
        for i in range(0, len(data), 1000):
            s.sendall(data[i:i + 1000])
            time.sleep(0.005)
        self.wait(lambda: self.shows(7))
        s.sendall(b'junk' * 10)
        s.settimeout(5)
        self.assertEqual(s.recv(1), b'')          # 규약 위반 → 연결 종료
        s.close()
        self.client().send(bytes([8]) * 6144)
        self.wait(lambda: self.shows(8))

    def test_single_instance(self):
        second = self.start()
        self.assertEqual(second.wait(timeout=5), 1)
        self.assertIsNone(self.proc.poll())

    def test_renderer_end_to_end(self):
        cfg = config.load(ROOT / 'config' / 'example.json')
        run(dict(cfg, transition_ms=0, interlude=None, content=None, weather=None, news=None,
                 playlist=[{'scene': 'calibration', 'seconds': 60}]),
            self.sock, max_frames=5)
        expected = bytes(offline.render_at('calibration', 0).buf)
        self.wait(lambda: self.out.is_file() and self.out.read_bytes() in (expected, bytes(6144)))


class ClientOfflineTest(unittest.TestCase):
    @unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'no AF_UNIX')
    def test_missing_daemon_never_blocks_or_grows(self):
        c = protocol.FrameClient('/nonexistent/pi-led.sock', 16, 16)
        for _ in range(100):
            c.send(bytes(768))
        self.assertEqual((c.dropped, c.connected, c.waiting), (100, False, None))
