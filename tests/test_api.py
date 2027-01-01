import base64
import json
import struct
import tempfile
import threading
import unittest
import zlib
from datetime import datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path

from pi_led import config
from pi_led.api import markup, preview, server, service
from pi_led.api.board import Board, build_scene
from pi_led.api.store import Store, validate
from pi_led.gfx.frame import Frame
from pi_led.info import indoor
from pi_led.scenes.base import Snapshot
from pi_led.scenes.board import BoardMessage
from pi_led.sim.server import Engine

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 1, 9, 0, 0)
TOKEN = 't' * 32
RED, GREEN, WHITE = (255, 50, 40), (0, 255, 0), (255, 255, 255)


class Temp(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = Path(directory.name)


class MarkupTest(unittest.TestCase):
    def test_color_tags(self):
        chars = markup.parse('<red>AB</red> <rgb red=0 greed=255 blue=0>C<RED>D</RED>E</rgb>&lt;3')
        self.assertEqual(''.join(c for c, _ in chars), 'AB CDE<3')
        self.assertEqual([rgb for _, rgb in chars],
                         [RED, RED, WHITE, GREEN, RED, GREEN, WHITE, WHITE])
        self.assertEqual(markup.parse('a < b > c')[2][0], '<')

    def test_bad_tags_and_colors(self):
        for text in ('<red>x', 'x</red>', '<red><blue>x</red></blue>', '<reed>x</reed>',
                     '<rgb red=300>x</rgb>', '<rgb>x</rgb>', '<rgb red=1 green=1 blue=1>x</rgb>'):
            with self.assertRaises(ValueError, msg=text):
                markup.parse(text)
        for color in ('black', '#101010', 'nope', [1, 2], [0, 0, 300]):
            with self.assertRaises(ValueError, msg=color):
                markup.color_of(color)


class ValidateTest(unittest.TestCase):
    def test_defaults_and_errors(self):
        body = validate({'text': '안녕'})
        self.assertEqual(body['direction'], 'left')                  # 우→좌가 기본
        self.assertEqual((body['mode'], body['repeat'], body['background']),
                         ('scroll', {'every_scenes': 3}, None))
        for bad in ({}, {'text': ' '}, {'text': 'x' * 501}, {'text': 'x', 'mode': 'big'},
                    {'text': 'x', 'extra': 1}, {'text': 'x', 'speed': 1000},
                    {'text': 'x', 'background': 'clock'}, {'text': 'x', 'background': 'clip.none'},
                    {'text': 'x', 'start': 'tomorrow'},
                    {'text': 'x', 'start': '2027-01-02T00:00:00', 'end': '2027-01-01T00:00:00'},
                    {'text': 'x', 'repeat': {'every_scenes': 0}},
                    {'text': 'x', 'repeat': {'every_scenes': 1, 'every_minutes': 1}},
                    {'text': 'x', 'seconds': True}, [1]):
            with self.assertRaises(ValueError, msg=bad):
                validate(bad)
        validate({'text': 'x', 'start': '2027-01-01T00:00:00+09:00', 'end': '2027-01-01 09:00'})


class SceneTest(unittest.TestCase):
    @staticmethod
    def shot(scene, ms):
        frame = Frame()
        scene.render(frame, ms, Snapshot(NOW))
        return frame

    def colored(self, frame, rgb):
        return [x for x in range(64) if any(frame.get(x, y) == rgb for y in range(32))]

    def test_big_text_moves_in_the_chosen_direction_and_finishes_a_pass(self):
        chars = markup.parse('<red>가</red>')
        for direction, sign in (('right', 1), ('left', -1)):
            scene = BoardMessage(64, 32, chars=chars, direction=direction, speed=20, seconds=3)
            first = self.colored(self.shot(scene, 1500), RED)
            later = self.colored(self.shot(scene, 2000), RED)
            self.assertEqual(sum(later) / len(later) - sum(first) / len(first) > 0, sign > 0)
        rows = [y for y in range(32) for x in range(64) if self.shot(scene, 2000).get(x, y) == RED]
        self.assertGreaterEqual(max(rows) - min(rows), 16)           # 2배 크기
        long_one = BoardMessage(64, 32, chars=markup.parse('긴 문장 ' * 20), speed=20, seconds=3)
        self.assertGreater(long_one.seconds, 3)                      # 끝까지 한 번은 보여준다

    def test_text_keeps_a_black_edge_on_a_bright_background(self):
        class White:
            def render(self, frame, ms, snapshot):
                frame.rect(0, 0, 64, 32, WHITE)

        for mode in ('scroll', 'news'):
            scene = BoardMessage(64, 32, chars=markup.parse('<red>가나</red>'), mode=mode,
                                 background=White(), brightness=100)
            frame = self.shot(scene, 2000)
            lit = [(x, y) for y in range(32) for x in range(64) if frame.get(x, y) == RED]
            self.assertTrue(lit, mode)
            for x, y in lit:
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < 64 and 0 <= ny < 32:
                        self.assertIn(frame.get(nx, ny), (RED, (0, 0, 0)))

    def test_news_mode_wraps_and_keeps_colors(self):
        text = '새해 <red>복</red> 많이 받으시고 <rgb green=255>건강</rgb>하세요 올해도 잘 부탁드립니다'
        scene = BoardMessage(64, 32, chars=markup.parse(text), mode='news')
        self.assertGreater(scene.travel, 0)
        frame = self.shot(scene, 0)
        colors = {frame.get(x, y) for x in range(64) for y in range(32)}
        self.assertLessEqual({RED, WHITE, (0, 0, 0)}, colors)
        end = self.shot(scene, scene.seconds * 1000)
        self.assertIn(GREEN, {c for s in (frame, end, self.shot(scene, 5000))
                              for c in (s.get(x, y) for x in range(64) for y in range(32))})


class BoardTest(Temp):
    def make(self):
        self.now, self.mono = [NOW], [1000.0]
        store = Store(self.dir / 'board.json')
        return store, Board(store, 64, 32, lambda: self.now[0], lambda: self.mono[0])

    def shown(self, board):
        """한 경계에서 나오는 문구 id 들(끝까지 재생)."""
        board.animation_done()
        ids = []
        while board.current:
            ids.append(board.current[0])
            board.render(Frame(), board.current[2].seconds * 1000, Snapshot(self.now[0]))
        return ids

    def test_every_n_animations_and_start_end(self):
        store, board = self.make()
        a = store.add({'text': 'A', 'repeat': {'every_scenes': 3}})['id']
        later = store.add({'text': 'B', 'start': '2027-01-01T09:10:00',
                           'end': '2027-01-01T09:20:00', 'repeat': {'every_scenes': 1}})['id']
        self.assertEqual([self.shown(board) for _ in range(5)], [[a], [], [], [a], []])
        self.now[0] = NOW + timedelta(minutes=10)
        self.assertEqual(self.shown(board), [later])
        self.assertEqual(self.shown(board), [a, later])
        self.now[0] = NOW + timedelta(minutes=20)
        self.assertNotIn(later, self.shown(board))

    def test_minutes_count_from_the_end_of_the_last_showing(self):
        store, board = self.make()
        a = store.add({'text': 'A', 'repeat': {'every_minutes': 5}})['id']
        self.assertEqual(self.shown(board), [a])
        self.mono[0] += 299
        self.assertEqual(self.shown(board), [])
        self.mono[0] += 1
        self.assertEqual(self.shown(board), [a])

    def test_edit_and_delete_take_effect_at_once(self):
        store, board = self.make()
        a = store.add({'text': 'A', 'background': 'starfield'})['id']
        board.animation_done()
        self.assertTrue(board.render(Frame(), 100, Snapshot(NOW)))
        store.delete(a)
        self.assertFalse(board.render(Frame(), 100, Snapshot(NOW)))

    def test_engine_inserts_only_after_an_animation(self):
        cfg = config.load(ROOT / 'config' / 'example.json')
        cfg['playlist'] = [{'scene': 'fire', 'seconds': 2}]
        cfg['interlude'] = [{'scene': 'clock', 'seconds': 2}]
        cfg['interlude_every'] = 1
        engine = Engine(cfg, clock=lambda: NOW)
        for n, slot in enumerate(engine.scheduler.slots):        # 라이브러리와 같은 id 규칙
            slot.id = 'clock@a' if slot.title == 'clock' else 'a'
        store = Store(self.dir / 'board.json')
        engine.board = Board(store, 64, 32, lambda: NOW)
        store.add({'text': 'A', 'seconds': 3, 'repeat': {'every_scenes': 1}})
        seen = []
        for _ in range(40):
            engine.step(1000)
            name = 'board' if engine.board.current else engine.scheduler.slot.id
            if not seen or seen[-1] != name:
                seen.append(name)
        self.assertEqual(seen[:5], ['clock@a', 'a', 'board', 'clock@a', 'a'])


class NoImpactTest(Temp):
    """문구 기능이 켜져 있어도(등록 없음), 고장 나도 기존 재생은 같다."""

    def frames(self, board=None):
        cfg = config.load(ROOT / 'config' / 'example.json')
        cfg['playlist'] = [{'scene': 'fire', 'seconds': 1}, {'scene': 'starfield', 'seconds': 1}]
        cfg['interlude'] = [{'scene': 'clock', 'seconds': 1}]
        engine = Engine(cfg, seed=3, clock=lambda: NOW)
        engine.board = board
        out = []
        for _ in range(60):
            engine.step(100)
            out.append(engine.data)
        return engine, out

    def test_empty_board_changes_nothing(self):
        board = Board(Store(self.dir / 'board.json'), 64, 32, lambda: NOW)
        self.assertEqual(self.frames(board)[1], self.frames()[1])

    def test_broken_board_is_dropped_and_playback_continues(self):
        class Broken:
            def render(self, *args):
                raise RuntimeError('boom')

        with self.assertLogs('pi_led.engine', 'ERROR'):
            engine, out = self.frames(Broken())
        self.assertIsNone(engine.board)
        self.assertEqual(out, self.frames()[1])

    def test_bad_files_never_stop_the_renderer(self):
        cfg = config.load(ROOT / 'config' / 'example.json')
        cfg['playlist'] = [{'scene': 'fire', 'seconds': 1}]
        (self.dir / 'local').mkdir()
        (self.dir / 'local' / 'api.json').write_text('{bad')
        engine = Engine(cfg, clock=lambda: NOW)
        with self.assertLogs('pi_led.api', 'ERROR'):
            service.attach(engine, self.dir)
        self.assertIsNone(engine.board)
        (self.dir / 'board.json').write_text('{"not": "a list"}')
        self.assertEqual(Store(self.dir / 'board.json').list(), [])

    def test_reading_does_not_wait_for_a_writer(self):
        store = Store(self.dir / 'board.json')
        store.add({'text': 'A'})
        with store.lock:                       # 저장이 오래 걸리는 상황
            self.assertEqual(len(store.snapshot()), 1)


class PreviewTest(Temp):
    def setUp(self):
        super().setUp()
        self.store = Store(self.dir / 'board.json')
        self.previewer = preview.Previewer(lambda key: None, 64, 32, 60, 50)
        self.server = server.make_server(self.store, TOKEN, '127.0.0.1', 0, preview=self.previewer)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path, method='GET', body=None):
        conn = HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=60)
        headers = {'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'}
        conn.request(method, path, None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        result = response.status, response.getheader('Content-Type'), response.read()
        conn.close()
        return result

    def test_frames_match_what_the_panel_shows(self):
        item = self.store.add({'text': '<red>가나</red>', 'background': 'starfield', 'seconds': 4})
        status, _, body = self.get('/v1/messages/%s/preview?fps=5' % item['id'])
        answer = json.loads(body.decode())
        board = Board(self.store, 64, 32, lambda: NOW)
        board.animation_done()
        scene = board.current[2]
        self.assertEqual((status, answer['preview_fps'], answer['display_fps']), (200, 5, 60))
        self.assertAlmostEqual(answer['duration_seconds'], scene.seconds, places=3)
        self.assertEqual(answer['display_frames'], int(round(scene.seconds * 60)))
        self.assertEqual(answer['frame_count'], len(answer['frames']))
        self.assertEqual((answer['display']['brightness_percent'], answer['display']['pwm_bits'],
                          answer['display']['bytes_per_pixel']), (50, 11, 3))
        third = answer['frames'][7]
        frame = Frame()
        scene.render(frame, third['t_ms'], Snapshot(NOW))
        self.assertEqual(zlib.decompress(base64.b64decode(third['data'])), bytes(frame.buf))

    def test_preview_without_saving(self):
        body = {'text': '<red>가나</red>', 'seconds': 4}
        status, _, data = self.get('/v1/preview?fps=5', 'POST', body)
        posted = json.loads(data.decode())
        self.assertEqual((status, posted['id'], self.store.list()), (200, None, []))
        saved = self.store.add(body)
        stored = json.loads(self.get('/v1/messages/%s/preview?fps=5' % saved['id'])[2].decode())
        self.assertEqual(dict(stored, id=None), posted)
        status, kind, _ = self.get('/v1/preview?format=apng&fps=2', 'POST', body)
        self.assertEqual((status, kind), (200, 'image/apng'))
        for bad in ({}, {'text': 'a', 'speed': 1}, {'text': 'a', 'id': 'x'},
                    {'text': 'a', 'background': 'clip.none'}):
            self.assertEqual(self.get('/v1/preview', 'POST', bad)[0], 400, bad)
        self.assertEqual(self.get('/v1/preview?fps=0', 'POST', body)[0], 400)
        self.assertEqual(self.get('/v1/preview')[0], 405)
        self.previewer.slot.acquire()
        self.addCleanup(self.previewer.slot.release)
        self.assertEqual(self.get('/v1/preview', 'POST', body)[0], 429)

    def test_apng(self):
        item = self.store.add({'text': '안녕', 'mode': 'news'})
        status, kind, body = self.get('/v1/messages/%s/preview?format=apng&scale=2&fps=2' % item['id'])
        self.assertEqual((status, kind, body[:8]), (200, 'image/apng', b'\x89PNG\r\n\x1a\n'))
        self.assertEqual(struct.unpack('>II', body[16:24]), (128, 64))
        self.assertEqual(body.count(b'fcTL'), struct.unpack('>I', body[body.index(b'acTL') + 4:][:4])[0])

    def test_limits_and_errors(self):
        item = self.store.add({'text': '긴 글 ' * 100, 'speed': 8})
        meta, frames = preview.sample(build_scene(item['id'], item, None, 64, 32), 60, 30)
        self.assertEqual(len(frames), preview.MAX_FRAMES)                  # fps 를 낮춘다
        self.assertAlmostEqual(meta['preview_fps'] * meta['duration_seconds'], 600, delta=1)
        path = '/v1/messages/%s/preview' % item['id']
        for query in ('?fps=0', '?fps=31', '?scale=9', '?format=gif', '?x=1', '?fps=abc'):
            self.assertEqual(self.get(path + query)[0], 400, query)
        self.assertEqual(self.get('/v1/messages/ffffffff/preview')[0], 404)
        self.previewer.slot.acquire()                      # 다른 미리보기를 만드는 중
        self.addCleanup(self.previewer.slot.release)
        self.assertEqual(self.get(path)[0], 429)


class ApiTest(Temp):
    def setUp(self):
        super().setUp()
        self.store = Store(self.dir / 'board.json')
        self.server = server.make_server(self.store, TOKEN, '127.0.0.1', 0, lambda: ['clip.a-1'])
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, token=TOKEN, ctype='application/json', raw=None):
        conn = HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=5)
        headers = {'Authorization': 'Bearer ' + token, 'Content-Type': ctype}
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        conn.request(method, path, data, headers)
        response = conn.getresponse()
        result = response.status, json.loads(response.read().decode('utf-8'))
        conn.close()
        return result

    def test_create_read_update_delete(self):
        status, made = self.call('POST', '/v1/messages', {'text': '<red>안녕</red>'})
        self.assertEqual(status, 201)
        path = '/v1/messages/' + made['id']
        self.assertEqual(self.call('GET', path), (200, made))
        status, changed = self.call('PATCH', path, {'mode': 'news'})
        self.assertEqual((status, changed['mode'], changed['text']), (200, 'news', made['text']))
        status, replaced = self.call('PUT', path, {'text': '새 글'})
        self.assertEqual((replaced['mode'], replaced['text']), ('scroll', '새 글'))
        self.assertEqual(len(self.call('GET', '/v1/messages')[1]['messages']), 1)
        self.assertEqual(Store(self.dir / 'board.json').list(), [replaced])     # 파일에 남는다
        self.assertEqual(self.call('DELETE', path), (200, {'deleted': made['id']}))
        for method, body in (('GET', None), ('DELETE', None), ('PATCH', {'mode': 'news'})):
            self.assertEqual(self.call(method, path, body)[0], 404)

    def test_rejections(self):
        self.assertEqual(self.call('GET', '/v1/messages', token='wrong')[0], 401)
        self.assertEqual(self.call('POST', '/v1/messages', {'text': 'a'}, token='')[0], 401)
        for kwargs in ({'body': {'text': '<red>x'}}, {'raw': b'{bad'}, {'raw': b'x' * 9000},
                       {'body': {'text': 'a'}, 'ctype': 'text/plain'}, {'raw': b'[' * 5000}):
            status, answer = self.call('POST', '/v1/messages', **kwargs)
            self.assertEqual((status, sorted(answer)), (400, ['error']), kwargs)
        self.assertEqual(self.store.list(), [])
        self.assertEqual(self.call('GET', '/docs')[0], 404)
        self.assertEqual(self.call('GET', '/v1/backgrounds?q=a-1')[1]['clips'], ['clip.a-1'])
        with self.assertRaises(ValueError):
            server.make_server(self.store, 'short', '127.0.0.1', 0)

    def test_indoor_and_motion(self):
        self.assertEqual(self.call('GET', '/v1/indoor')[0], 404)          # 센서 없음
        mono = [500.0]
        sensor = indoor.Provider({'address': '00:11:22:33:44:55'}, clock=lambda: mono[0],
                                 wall=lambda: NOW + timedelta(seconds=mono[0] - 500))
        api = server.make_server(self.store, TOKEN, '127.0.0.1', 0, indoor=sensor.status)
        threading.Thread(target=api.serve_forever, daemon=True).start()
        self.addCleanup(api.server_close)
        self.addCleanup(api.shutdown)
        self.server = api
        sensor.asked = mono[0]          # 여기서는 읽으러 가지 않게(아래에서 따로 확인)
        empty = self.call('GET', '/v1/indoor')[1]
        self.assertEqual((empty['connected'], empty['temperature_c'], empty['last_motion_at']),
                         (False, None, None))
        sensor.feed('T=24.4 C  RH=42.7 %  PIR=1')
        mono[0] += 10
        sensor.feed('PIR idle @302.4s')
        mono[0] += 20
        sensor.feed('T=24.5 C  RH=42.0 %  PIR=0')
        self.assertEqual(self.call('GET', '/v1/indoor')[1], {
            'connected': True, 'temperature_c': 24.5, 'humidity_percent': 42.0, 'motion': False,
            'last_motion_at': '2027-01-01T09:00:10+09:00', 'seconds_since_motion': 20})
        mono[0] += 60
        sensor.asked = mono[0]
        stale = self.call('GET', '/v1/indoor')[1]
        self.assertEqual((stale['connected'], stale['temperature_c'], stale['seconds_since_motion']),
                         (False, None, 80))

    def test_request_reads_the_sensor_when_there_is_no_value(self):
        attempts = []

        class Fake:
            def __init__(self):
                self.chunks = [b'T=21.0 C  RH=50.0 %  PIR=0\r\n', b'']

            def recv(self, size):
                return self.chunks.pop(0)

            def close(self):
                pass

        def connect(*args):
            attempts.append(1)
            if len(attempts) == 1:
                raise OSError('off')                 # 처음엔 꺼져 있다
            return Fake()

        sensor = indoor.Provider({'address': '00:11:22:33:44:55'}, connector=connect)
        stop = threading.Event()
        self.addCleanup(lambda: (stop.set(), sensor.wake.set()))
        with self.assertLogs('pi_led.info.indoor', 'WARNING'):
            sensor.start(stop)
            with sensor.changed:
                sensor.changed.wait_for(lambda: sensor.failures, 2)
        self.assertEqual(len(attempts), 1)          # 다음 자동 시도는 15초 뒤
        status = sensor.status(wait=3)
        self.assertEqual((status['temperature_c'], len(attempts)), (21.0, 2))
        sensor.latest = None
        sensor.status(wait=3)                       # 곧바로 또 요청해도 다시 흔들지 않는다
        self.assertEqual(len(attempts), 2)

    def test_setup_keeps_the_token_private(self):
        path = service.setup(self.dir, ['127.0.0.1'])
        first = json.loads(path.read_text())
        self.assertGreaterEqual(len(first['token']), server.MIN_TOKEN)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        service.setup(self.dir, ['127.0.0.1', '10.0.0.1'])
        self.assertEqual(json.loads(path.read_text())['token'], first['token'])


if __name__ == '__main__':
    unittest.main()
