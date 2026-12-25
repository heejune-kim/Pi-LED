import os
import struct
import threading
import unittest
import zlib
from datetime import datetime
from http.client import HTTPConnection
from pathlib import Path

from pi_led import config, scenes
from pi_led.gfx import image
from pi_led.output import offline
from pi_led.system import remote
from pi_led.gfx.frame import Frame, splat
from pi_led.scenes.base import Scene, Snapshot
from pi_led.playback.scheduler import Scheduler
from pi_led.sim.server import Engine, make_server

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).resolve().parent / 'golden'
NOW = datetime(2026, 12, 25, 5, 8, 30)
GOLDEN_CASES = [('calibration', 0.0), ('rainbow', 2.0), ('starfield', 8.0),
                ('plasma', 3.0), ('fireworks', 3.0), ('clock', 0.0), ('meteor', 4.0),
                ('fire', 3.0), ('matrix', 3.0), ('snow', 3.0), ('aquarium', 3.0), ('balls', 3.0),
                ('chomp', 2.0)]


class FrameTest(unittest.TestCase):
    def test_size_and_layout(self):
        f = Frame(64, 32)
        self.assertEqual(len(f.buf), 6144)
        f.set(1, 2, (10, 20, 30))
        self.assertEqual(f.buf[(2 * 64 + 1) * 3:(2 * 64 + 1) * 3 + 3], bytearray((10, 20, 30)))

    def test_out_of_bounds_is_clipped(self):
        f = Frame(16, 16)
        for x, y in ((-1, 0), (0, -1), (16, 0), (0, 16)):
            f.set(x, y, (255, 255, 255))
            f.add(x, y, (255, 255, 255))
        f.rect(-5, -5, 3, 3, (1, 1, 1))
        self.assertEqual(f.buf, bytearray(16 * 16 * 3))
        f.rect(-1, -1, 100, 100, (1, 2, 3))
        self.assertEqual(len(f.buf), 16 * 16 * 3)
        self.assertEqual(f.get(15, 15), (1, 2, 3))

    def test_add_saturates(self):
        f = Frame(16, 16)
        f.add(0, 0, (200, 0, 0))
        f.add(0, 0, (200, 0, 0))
        self.assertEqual(f.get(0, 0), (255, 0, 0))


class SceneTest(unittest.TestCase):
    def test_all_scenes_sizes_keep_length_and_draw(self):
        for w, h in ((64, 32), (16, 16), (128, 64), (64, 64)):
            for name in scenes.REGISTRY:
                with self.subTest(name=name, size=(w, h)):
                    frame = offline.render_at(name, 4.0 if name != 'calibration' else 0, w, h)
                    self.assertEqual(len(frame.buf), w * h * 3)
                    self.assertTrue(any(frame.buf))

    def test_same_seed_same_output_regardless_of_frame_rate(self):
        for name in scenes.REGISTRY:
            with self.subTest(name=name):
                direct = offline.render_at(name, 2.0, seed=7)
                stepped = list(offline.render_sequence(name, 0, 61, 30, seed=7))[-1]
                if name != 'clock':
                    self.assertEqual(direct.buf, stepped.buf)

    def test_time_going_backwards_resets(self):
        scene = scenes.create('fireworks', 64, 32, 3)
        a, b = Frame(), Frame()
        scene.render(a, 1000, Snapshot(NOW))
        scene.render(b, 3000, Snapshot(NOW))
        scene.render(b, 1000, Snapshot(NOW))
        self.assertEqual(a.buf, b.buf)

    def test_calibration_corners(self):
        f = offline.render_at('calibration', 0)
        self.assertEqual(f.get(0, 0), (255, 0, 0))
        self.assertEqual(f.get(63, 0), (0, 255, 0))
        self.assertEqual(f.get(0, 31), (0, 0, 255))
        self.assertEqual(f.get(63, 31), (255, 255, 255))

    def test_golden(self):
        update = os.environ.get('PI_LED_UPDATE_GOLDEN') == '1'
        for name, at in GOLDEN_CASES:
            with self.subTest(name=name):
                data = image.ppm_bytes(offline.render_at(name, at, seed=1, start=NOW))
                path = GOLDEN / (name + '.ppm')
                if update:
                    path.write_bytes(data)
                self.assertTrue(path.is_file(), 'missing golden: run test --update-golden')
                self.assertEqual(path.read_bytes(), data)


class Broken(Scene):
    name = title = 'broken'

    def render(self, frame, elapsed_ms, snapshot):
        raise RuntimeError('boom')


class Solid(Scene):
    name = title = 'solid'

    def render(self, frame, elapsed_ms, snapshot):
        frame.rect(0, 0, self.width, self.height, (9, 9, 9))


def fake(name, w, h, seed):
    return {'broken': Broken, 'solid': Solid}[name](w, h, seed)


class SchedulerTest(unittest.TestCase):
    def make(self, *names):
        return Scheduler([{'scene': n, 'seconds': 2} for n in names], 16, 16, factory=fake)

    def test_time_transition_pause_and_navigation(self):
        s = self.make('solid', 'solid', 'solid')
        for _ in range(3):
            s.tick(700)
        self.assertEqual((s.index, s.elapsed_ms), (1, 0.0))
        s.paused = True
        s.tick(10000)
        self.assertEqual((s.index, s.elapsed_ms), (1, 0.0))
        s.previous()
        self.assertEqual(s.index, 0)
        s.previous()
        self.assertEqual(s.index, 2)

    def test_error_isolation(self):
        s = self.make('broken', 'solid')
        f = Frame(16, 16)
        with self.assertLogs('pi_led.playback.scheduler'):
            s.render(f, Snapshot(NOW))
        self.assertEqual((s.index, s.errors, f.get(0, 0)), (1, 1, (9, 9, 9)))

    def test_all_broken_clears(self):
        s = self.make('broken')
        f = Frame(16, 16)
        f.set(0, 0, (1, 1, 1))
        with self.assertLogs('pi_led.playback.scheduler'):
            s.render(f, Snapshot(NOW))
        self.assertFalse(any(f.buf))


class SmoothTest(unittest.TestCase):
    def test_jittery_timer_still_advances_one_step_per_frame(self):
        cfg = dict(config.load(ROOT / 'config' / 'example.json'), transition_ms=0, interlude=None,
                   playlist=[{'scene': 'starfield', 'seconds': 60}])
        engine = Engine(cfg, seed=1, clock=lambda: NOW)
        engine.step(0)
        counts = []
        for n in range(120):
            engine.step(1000 / 60.0 + (3 if n % 2 else -3))
            counts.append(engine.scheduler.scene.steps)
        self.assertEqual(counts, list(range(1, 121)))

    def test_subpixel_motion_changes_brightness_gradually(self):
        levels = []
        for n in range(11):
            buf = bytearray(4 * 4 * 3)
            splat(buf, 4, 4, 1 + n / 10.0, 1, (255, 255, 255))
            levels.append(buf[(4 + 2) * 3])
        self.assertEqual(levels, sorted(levels))
        self.assertEqual((levels[0], levels[-1]), (0, 255))


class ImageConfigRemoteTest(unittest.TestCase):
    def test_png_roundtrip(self):
        f = offline.render_at('rainbow', 1.0)
        data = image.png_bytes(f, 2)
        self.assertEqual(struct.unpack('>II', data[16:24]), (128, 64))
        pos = data.index(b'IDAT')
        size = struct.unpack('>I', data[pos - 4:pos])[0]
        raw = zlib.decompress(data[pos + 4:pos + 4 + size])
        self.assertEqual(len(raw), 64 * (128 * 3 + 1))
        self.assertEqual(raw[1:4], bytes(f.buf[0:3]))

    def test_example_config_and_validation(self):
        cfg = config.load(ROOT / 'config' / 'example.json')
        self.assertEqual([i['scene'] for i in cfg['interlude']], ['clock', 'weather'])
        for key, value in (('fps', 0), ('width', True), ('content', {}),
                           ('news', {'every': 3, 'feeds': [{'name': 'x', 'url': 'http://x'}]})):
            with self.assertRaises(ValueError):
                config.validate(dict(cfg, **{key: value}))
        items = config.playlist(dict(cfg, playlist=[{'scene': 'fire', 'seconds': 1}]))
        self.assertEqual([i['scene'] for i in items], ['clock', 'weather', 'fire'])

    def test_ssh_command(self):
        args = remote.ssh_command({'host': '192.0.2.1', 'user': 'pi', 'port': 2222,
                                   'host_key_alias': '[pi.example]:2222'})
        self.assertEqual(args[-1], '192.0.2.1')
        self.assertIn('StrictHostKeyChecking=yes', args)
        self.assertIn('HostKeyAlias=[pi.example]:2222', args)
        for bad in ({}, {'host': '-oProxyCommand=x'}, {'host': 'a', 'user': '-x'}):
            with self.assertRaises(ValueError):
                remote.ssh_command(bad)


class SimulatorServerTest(unittest.TestCase):
    def setUp(self):
        cfg = dict(config.load(ROOT / 'config' / 'example.json'),
                   playlist=[{'scene': 'fire', 'seconds': 10}, {'scene': 'balls', 'seconds': 10}])
        self.engine = Engine(cfg, seed=1, clock=lambda: NOW)
        self.engine.step(100)
        self.server = make_server(self.engine, port=0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def request(self, method, path, headers=None):
        c = HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=5)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r, body

    def test_frame_is_raw_framebuffer(self):
        r, body = self.request('GET', '/frame')
        self.assertEqual(body, bytes(self.engine.frame.buf))
        self.assertEqual(len(body), 6144)
        self.assertEqual(self.request('GET', '/')[0].status, 200)

    def test_control_requires_header_and_local_host(self):
        self.assertEqual(self.request('POST', '/control?cmd=next')[0].status, 403)
        self.assertEqual(self.engine.scheduler.index, 0)
        ok = {'X-Pi-Led': '1'}
        self.assertEqual(self.request('POST', '/control?cmd=next', ok)[0].status, 204)
        self.assertEqual(self.engine.scheduler.index, 1)
        self.assertEqual(self.request('POST', '/control?cmd=bad', ok)[0].status, 400)
        self.assertEqual(self.request('GET', '/frame', {'Host': 'evil.example'})[0].status, 403)


if __name__ == '__main__':
    unittest.main()
