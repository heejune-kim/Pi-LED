"""한글 글꼴, 날씨 공급자(모의), 미디어 클립."""
import json
import shutil
import contextlib
import io
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime
from pathlib import Path

from pi_led import config, scenes
from pi_led.playback import content, program
from pi_led.gfx import fit, kfont, text
from pi_led.info import news, weather
from pi_led.sim.server import Engine
from pi_led.gfx.frame import Frame
from pi_led.scenes import media
from pi_led import timeutil, userenv
from pi_led.info import indoor, outlook
from pi_led.scenes import sky
from pi_led.scenes import motion
from pi_led.scenes.base import Snapshot

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 25, 5, 8, 30)


class FontTest(unittest.TestCase):
    def test_all_hangul_syllables(self):
        for size in (9, 11):
            font = kfont.load(size)
            self.assertTrue(all(c in font.index for c in range(0xAC00, 0xD7A4)))
            self.assertGreater(font.width('한글'), size)
            frame = Frame()
            font.center(frame, 0, '한글 뷁', (255, 255, 255))
            self.assertTrue(any(frame.buf))


class ClippingTest(unittest.TestCase):
    """글자가 화면이나 영역 아래로 잘리지 않아야 한다."""

    def test_font_origin_is_glyph_top(self):
        for size in (9, 11):
            rows = [y for c in '한글뷁를습도흐림' for _, y in kfont.load(size).glyph(c)[1]]
            self.assertEqual((min(rows), max(rows)), (0, size - 1))

    def test_weather_and_static_layout_fit(self):
        scene = scenes.create('weather', 64, 32)
        info = {'name': '우리동네', 'temp': -12.5, 'feels': -19.0, 'humidity': 100, 'code': 3}
        lit = lambda h: sum(any(scene.text_layer(info, 64, h).buf[i:i + 3])
                            for i in range(0, 64 * h * 3, 3))
        self.assertEqual(lit(32), lit(48))          # 32줄 화면에서 빠지는 점이 없다
        for message in ('우리동네', '오늘 저녁 일곱 시에 가족 모임', 'SBS 뉴스 gypq, 속보입니다'):
            for height in (32, 21):
                layout = text.Layout(message, 64, height)
                if layout.mode == 'static':
                    big = Frame(64, 64)
                    top = (height - len(layout.lines) * (layout.size + 1)) // 2
                    text.draw_text(big, chr(10).join(layout.lines), y=top, size=layout.size)
                    self.assertFalse(any(big.buf[height * 64 * 3:]), (message, height))


    def test_news_header_fits(self):
        feeds = config.load(ROOT / 'config' / 'example.json')['news']['feeds']
        for feed in feeds:
            self.assertLessEqual(kfont.load(9).width(feed['name'] + ' 00:00'), 64, feed['name'])


class FitTest(unittest.TestCase):
    def test_low_or_tall_content_is_centered_or_shrunk(self):
        canvas = Frame(16, 40)
        canvas.rect(2, 30, 4, 10, (200, 0, 0))
        frame = Frame(16, 32)
        fit.place(frame, canvas)
        self.assertEqual(fit.ink_rows(frame.buf, 16), (11, 21))
        canvas.rect(2, 0, 4, 40, (200, 0, 0))
        frame.clear()
        fit.place(frame, canvas)
        self.assertEqual(fit.ink_rows(frame.buf, 16), (0, 32))

    def test_clip_halves_are_centered_separately(self):
        low, high = Frame(64, 32), Frame(64, 32)
        for f, y in ((low, 20), (high, 22)):         # 왼쪽은 아래, 오른쪽은 위로 치우침
            f.rect(4, y, 4, 10, (255, 255, 255))
            f.rect(40, 0, 4, 10, (255, 255, 255))
        data = fit.center_clip(bytes(low.buf) + bytes(high.buf), 64, 32, True)
        for half in (slice(0, 96), slice(96, 192)):
            rows = [y for y in range(32) if any(
                max(data[n + y * 192:n + (y + 1) * 192][half]) for n in (0, 6144))]
            self.assertLessEqual(abs(rows[0] - (31 - rows[-1])), 1)
        self.assertEqual(len(data), 12288)


class AddAnimTest(unittest.TestCase):
    def test_rejects_non_media_and_bad_names(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'media'))
        import add_anim
        self.assertEqual(add_anim.kind_of(b'GIF89a...'), 'gif')
        for data in (b'#EXTM3U\nhttp://x', b'<html>'):
            with self.assertRaises(SystemExit):
                add_anim.kind_of(data)
        for name in ('../x', 'a b', ''):
            with self.assertRaises(SystemExit):
                add_anim.clip_name(name)
        self.assertEqual(add_anim.clip_name('고양이'), 'user-고양이')


class ManageClipsTest(unittest.TestCase):
    def test_remove_is_dry_run_first_keeps_marked_and_restores(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'media'))
        import manage_clips
        import record
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp, 'clips', 'generated')
            folder.mkdir(parents=True)
            for name, added, keep in (('a', '2020-01-01', False), ('b', '2020-01-02', True),
                                      ('c', '2099-01-01', False)):
                clip = folder / (name + '.anim')
                clip.write_bytes(b'x')
                record.write(clip, added=added, keep=keep)

            def run(*args):
                with contextlib.redirect_stdout(io.StringIO()):
                    manage_clips.main(list(args) + ['--content', tmp])
                return sorted(p.stem for p in folder.glob('*.anim'))

            self.assertEqual(run('remove', '--older-than', '30'), ['a', 'b', 'c'])
            self.assertEqual(run('remove', '--older-than', '30', '--yes'), ['b', 'c'])
            self.assertEqual(run('restore', '--all'), ['a', 'b', 'c'])
            self.assertEqual(record.read(folder / 'a.anim')['added'], '2020-01-01')
            with self.assertRaises(SystemExit):
                run('remove', '--yes')


class ForecastTest(unittest.TestCase):
    @staticmethod
    def hours(*wet):
        payload = {'time': ['2026-12-25T%02d:00' % h for h in range(7, 24)]}
        payload['precipitation'] = [0.5 if h in wet else 0 for h in range(7, 24)]
        payload['snowfall'] = [0.3 if h in wet else 0 for h in range(7, 24)]
        payload['weather_code'] = [0] * 17
        return weather.parse_hours(payload)

    def test_info_for_coming_current_and_no_precipitation(self):
        now = datetime(2026, 12, 25, 8, 30, tzinfo=timeutil.KST)
        info = weather.forecast_info(self.hours(16, 17, 18, 19), now)
        self.assertEqual((info['title'], info['lines']), ('눈 소식', ['오후 3시부터', '오후 7시 갬']))
        self.assertEqual(weather.forecast_info(self.hours(9, 10), now)['lines'],
                         ['지금 눈 와요', '오전 10시 갬'])
        self.assertEqual(weather.forecast_info(self.hours(*range(9, 24)), now)['lines'][1], '한동안 계속')
        clear = weather.forecast_info(self.hours(), now)
        self.assertEqual((clear['kind'], clear['lines']), ('없음', ['15시간 동안', '걱정 마세요']))
        self.assertIsNone(weather.forecast_info([], now))      # 자료가 없으면 말하지 않는다
        self.assertEqual(weather.parse_hours({'time': ['x']}), [])

    def test_scene_text_fits(self):
        font = kfont.load(9)
        for text_ in ('오후 11시부터', '내일 23시 갬', '오전 11시 갬', '지금 눈 와요', '24시간 동안', '걱정 마세요'):
            self.assertLessEqual(font.width(text_), 64, text_)

    def test_slot_is_skipped_without_forecast_data(self):
        provider = weather.Provider({'name': 'x', 'latitude': 0, 'longitude': 0},
                                    fetcher=lambda *a: {'hours': []})
        provider.refresh()
        self.assertIsNone(program._forecast_slot('a', 64, 32, provider).make())


class RepeatTest(unittest.TestCase):
    def test_slot_ids_are_unique_and_events_are_occasional(self):
        items = [{'id': i, 'type': 'scene', 'scene': 'fire', 'seconds': 5} for i in ('a', 'x', 'x')]
        cfg = dict(config.load(ROOT / 'config' / 'example.json'), news=None)
        ids = [s.id for s in program.build(cfg, items)]
        self.assertEqual(len(ids), len(set(ids)))
        clips = [{'id': 'c%d' % n, 'type': 'clip', 'seconds': 5} for n in range(120)]
        tree = {'id': 'e', 'type': 'scene', 'seconds': 5, 'event': 'christmas'}
        events = content.load_events(ROOT / 'content' / 'events.json')
        order = content.arrange(clips + [tree], NOW.date().replace(month=12, day=20), events)
        self.assertEqual(sum(i['id'] == 'e' for i in order), 10)


class InterludeTest(unittest.TestCase):
    def test_clock_and_weather_every_n_items(self):
        items = [{'id': 'i%d' % n, 'type': 'scene', 'scene': 'fire', 'seconds': 5} for n in range(7)]
        cfg = dict(config.load(ROOT / 'config' / 'example.json'), news=None, interlude_every=3)
        ids = [s.id for s in program.build(cfg, items)]
        self.assertEqual([i for i in ids if i.startswith('clock@')],
                         ['clock@i0', 'clock@i3', 'clock@i6'])
        self.assertEqual(ids[:5], ['clock@i0', 'weather@i0', 'i0', 'i1', 'i2'])
        with self.assertRaises(ValueError):
            config.validate(dict(cfg, interlude_every=0))


class SpriteFetchTest(unittest.TestCase):
    def test_skips_existing_and_trashed_numbers(self):
        sys.path.insert(0, str(ROOT / 'tools' / 'media'))
        import fetch_sprites
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, 'clips', 'web')
            trash = Path(tmp, 'trash', 'web')
            out.mkdir(parents=True)
            trash.mkdir(parents=True)
            fetch_sprites.clip_path(out, 1).write_bytes(b'x')
            fetch_sprites.clip_path(trash, 2).write_bytes(b'x')
            self.assertEqual(fetch_sprites.wanted(out, 1, 4), [3, 4])


class UserEnvTest(unittest.TestCase):
    def test_env_overrides_config_and_ignores_bad_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, '.env')
            userenv.write(path, {'BRIGHTNESS': 40, 'CLOCK_EVERY': 5})
            with path.open('a', encoding='utf-8') as f:
                f.write('NEWS_EVERY=abc\nWEATHER_SECONDS=9  # 메모\nNOPE=1\n')
            with self.assertLogs('pi_led.userenv'):
                values = userenv.read(path)
        self.assertEqual(values, {'BRIGHTNESS': 40, 'CLOCK_EVERY': 5, 'WEATHER_SECONDS': 9})
        cfg = userenv.apply(config.load(ROOT / 'config' / 'example.json'), values)
        config.validate(cfg)
        self.assertEqual((cfg['hub75']['brightness_percent'], cfg['interlude_every']), (40, 5))
        self.assertEqual(cfg['interlude'][1]['seconds'], 9)


class NewsSceneTest(unittest.TestCase):
    @staticmethod
    def red_rows(scene, seconds):
        frame = Frame()
        scene.render(frame, seconds * 1000, Snapshot(NOW))
        return [y for y in range(32)
                if any(tuple(frame.buf[(y * 64 + x) * 3:(y * 64 + x) * 3 + 3]) == (230, 90, 70)
                       for x in range(64))]

    def test_header_shows_first_then_scrolls_away_with_long_title(self):
        long_title = '밤사이 눈이 많이 내려 출근길 곳곳이 얼어붙겠으니 조심해야 합니다'
        scene = scenes.REGISTRY['news'](64, 32, source='연합 05:02', headline=long_title)
        self.assertTrue(self.red_rows(scene, 0))
        self.assertFalse(self.red_rows(scene, scene.seconds))
        short = scenes.REGISTRY['news'](64, 32, source='SBS 05:02', headline='눈')
        self.assertEqual(self.red_rows(short, 0), self.red_rows(short, short.seconds))

    def test_small_font_is_selectable(self):
        title = '국회 예산안 통과'
        nine = scenes.REGISTRY['news'](64, 32, headline=title)
        seven = scenes.REGISTRY['news'](64, 32, headline=title, size=7)
        self.assertLessEqual(len(seven.lines), len(nine.lines))
        with self.assertRaises(ValueError):
            userenv.parse_value('NEWS_FONT', '8')


class SkyWeatherTest(unittest.TestCase):
    INFO = {'name': '우리동네', 'temp': -12.5, 'feels': -19.0, 'humidity': 40,
            'sun': {NOW.strftime('%Y-%m-%d'): ('07:45', '17:19')}}

    def test_text_is_always_surrounded_by_black(self):
        scene = scenes.create('weather', 64, 32)
        for code in (0, 2, 3, 45, 61, 73, 95):
            for hour in (3, 8, 12, 17, 22):
                info = dict(self.INFO, code=code)
                layer = scene.text_layer(info, 64, 32)
                frame = Frame()
                scene.render(frame, 1700, Snapshot(NOW.replace(hour=hour), {'weather': info}))
                text_at = {i for i in range(0, 6144, 3) if any(layer.buf[i:i + 3])}
                for i in text_at:
                    self.assertEqual(frame.buf[i:i + 3], layer.buf[i:i + 3])
                    x, y = i // 3 % 64, i // 3 // 64
                    for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                        j = (ny * 64 + nx) * 3
                        if 0 <= nx < 64 and 0 <= ny < 32 and j not in text_at:
                            self.assertEqual(bytes(frame.buf[j:j + 3]), bytes(3), (code, hour))

    def test_day_night_and_dusk(self):
        sun = ('07:45', '17:19')
        self.assertEqual([sky.phase(t, sun) for t in ('03:00', '07:50', '12:00', '17:30', '22:00')],
                         ['night', 'dusk', 'day', 'dusk', 'night'])


class PageTimeTest(unittest.TestCase):
    def test_all_weather_pages_use_the_same_time(self):
        provider = weather.Provider({'name': 'x', 'latitude': 0, 'longitude': 0})
        items = [{'id': 'a', 'type': 'scene', 'scene': 'fire', 'seconds': 5}]
        cfg = dict(config.load(ROOT / 'config' / 'example.json'), news=None)
        times = {s.id.split('@')[0]: s.seconds
                 for s in program.build(cfg, items, weather=provider) if '@' in s.id}
        self.assertEqual({times[k] for k in ('clock', 'weather', 'forecast', 'extra')}, {12})
        for name in ('weather', 'forecast', 'humidity', 'outlook', 'advice'):
            self.assertIsNone(getattr(scenes.create(name, 64, 32), 'seconds', None), name)


class PageAnimationTest(unittest.TestCase):
    def test_pages_move_and_stay_readable(self):
        pages = [('advice', {'icon': i, 'lines': ['내일 눈 소식', '빙판길 조심']})
                 for i in ('snow', 'rain', 'cold', 'hot', 'drop', 'swing')]
        for kind, info in pages:
            scene = scenes.REGISTRY[kind](64, 32, info=info)
            shots = []
            for ms in (1000, 1400):
                frame = Frame()
                scene.render(frame, ms, Snapshot(NOW))
                shots.append(bytes(frame.buf))
            self.assertNotEqual(shots[0], shots[1], info['icon'])


class IndoorTest(unittest.TestCase):
    ADDRESS = {'address': '00:11:22:33:44:55'}

    def test_lines_from_the_board(self):
        now = [100.0]
        provider = indoor.Provider(self.ADDRESS, clock=lambda: now[0])
        self.assertIsNone(provider.get())
        for line in ('=41.7 %  PIR=0', 'T=24.4 C  RH=42.7 %  PIR=1', 'PIR idle @302.4s'):
            provider.feed(line)
        self.assertEqual(provider.get(), {'temp': 24.4, 'humidity': 42.7})
        now[0] += indoor.FRESH_S + 1
        self.assertIsNone(provider.get())                  # 오래된 값은 숨긴다
        provider.feed('T=24.4 C  RH=42.7 %  PIR=0')
        provider.feed('SENSOR ERROR (check wiring)  PIR=0')
        self.assertIsNone(provider.get())

    def test_split_packets_and_disconnect(self):
        class Fake:
            chunks = [b'T=-3.5 C  RH=1', b'9.0 %  PIR=0\r\nPIR MOTION', b' @1.0s\r\n', b'']
            closed = False

            def recv(self, size):
                return self.chunks.pop(0)

            def close(self):
                self.closed = True

        fake = Fake()
        provider = indoor.Provider(self.ADDRESS, connector=lambda *a: fake)
        self.assertEqual(provider.listen(threading.Event()), 2)
        self.assertEqual(provider.get(), {'temp': -3.5, 'humidity': 19.0})
        self.assertTrue(fake.closed)

    def test_page_appears_only_with_data(self):
        provider = indoor.Provider(self.ADDRESS)
        items = [{'id': 'a', 'type': 'scene', 'scene': 'fire', 'seconds': 5}]
        cfg = dict(config.load(ROOT / 'config' / 'example.json'), news=None)
        slot = [s for s in program.build(cfg, items, indoor=provider) if s.id == 'indoor@a'][0]
        self.assertEqual((slot.seconds, slot.make()), (12, None))
        provider.feed('T=22.0 C  RH=28.0 %  PIR=0')
        slot.make().render(Frame(), 700, Snapshot(NOW))
        with self.assertRaises(ValueError):
            config.validate(dict(cfg, indoor={'address': 'DUE-BT'}))


class MotionPageTest(unittest.TestCase):
    ADDRESS = {'address': '00:11:22:33:44:55'}

    def test_date_and_time_of_the_last_motion(self):
        self.assertEqual(motion.labels(datetime(2027, 1, 1, 0, 5)), ('1/1(금)', '오전 12:05'))
        self.assertEqual(motion.labels(datetime(2026, 12, 31, 13, 0)), ('12/31(목)', '오후 1:00'))
        font = kfont.load(9)
        for text in motion.labels(datetime(2026, 12, 28, 12, 58)) + ('최근 감지', '기록 없음'):
            self.assertLessEqual(font.width(text) + 7, 64, text)
        scene = scenes.create('motion', 64, 32)
        green = (60, 230, 90)
        for presence, detecting in (((True, NOW), True), ((False, NOW), False), ((False, None), False)):
            frame = Frame()
            scene.render(frame, 0, Snapshot(NOW, {'presence': presence}))
            found = any(frame.get(x, y) == green for x in range(64) for y in range(11))
            self.assertEqual(found, detecting, presence)

    def test_only_the_last_time_is_kept_across_restarts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'motion.json'
            when = [datetime(2027, 1, 1, 9, 0, 0)]
            provider = indoor.Provider(self.ADDRESS, wall=lambda: when[0], store_file=path)
            provider.feed('PIR MOTION @1.0s')
            when[0] = datetime(2027, 1, 1, 9, 0, 30)
            provider.feed('PIR idle @31.0s')
            again = indoor.Provider(self.ADDRESS, store_file=path)
            self.assertEqual(again.presence(), (None, datetime(2027, 1, 1, 9, 0, 30)))
            self.assertEqual(json.loads(path.read_text()),
                             {'last_motion_at': '2027-01-01T09:00:30+09:00'})
            cfg = dict(config.load(ROOT / 'config' / 'example.json'), news=None)
            items = [{'id': 'a', 'type': 'scene', 'scene': 'fire', 'seconds': 5}]
            for source, shown in ((again, True), (indoor.Provider(self.ADDRESS), False)):
                self.assertNotIn('motion@a', [s.id for s in program.build(cfg, items, indoor=source)])
                on = dict(cfg, indoor={'show_motion': True})
                slot = [s for s in program.build(on, items, indoor=source) if s.id == 'motion@a'][0]
                self.assertEqual(slot.make() is not None, shown)


class OutlookTest(unittest.TestCase):
    @staticmethod
    def temps():
        return [(datetime(2026, 12, d, h, tzinfo=timeutil.KST), -13.0 + h, -17.0 + h)
                for d in (25, 26) for h in range(24)]

    def test_today_in_the_morning_tomorrow_after_noon(self):
        morning = outlook.outlook(self.temps(), [], datetime(2026, 12, 25, 9, tzinfo=timeutil.KST))
        snow = [(datetime(2026, 12, 26, 15, tzinfo=timeutil.KST), '눈')]
        evening = outlook.outlook(self.temps(), snow, datetime(2026, 12, 25, 18, tzinfo=timeutil.KST))
        self.assertEqual((morning['day'], evening['day']), ('오늘', '내일'))
        self.assertEqual([(r['low'], r['high'], r['sky']) for r in evening['rows']],
                         [(-13.0, -2.0, None), (-1.0, 10.0, '눈')])
        self.assertEqual([a['lines'][0] for a in outlook.advice(evening, 25)],
                         ['내일 한파', '내일 눈 소식'])
        self.assertIsNone(outlook.outlook([], [], NOW))

    def test_graph_follows_the_day_and_marks_now_only_today(self):
        def draw(now_hour, temps=None):
            when = datetime(2026, 12, 25, now_hour, tzinfo=timeutil.KST)
            snow = [(datetime(2026, 12, 25, 19, tzinfo=timeutil.KST), '눈'),
                    (datetime(2026, 12, 26, 19, tzinfo=timeutil.KST), '눈')]
            view = outlook.outlook(temps or self.temps(), snow, when)
            frame = Frame()
            scenes.REGISTRY['outlook'](64, 32, info=view).render(
                frame, 2000, Snapshot(NOW))
            return view, frame
        today, frame = draw(9)
        tomorrow, other = draw(18)
        self.assertEqual((today['now'], tomorrow['now']), (9, None))
        self.assertEqual(today['wet'], [(18, '눈')])
        white = lambda f: sum(f.buf[i:i + 3] == bytes((255, 255, 255))
                              for i in range(9 * 192, 19 * 192, 3))
        self.assertEqual((white(frame), white(other)), (5, 0))
        self.assertTrue(any(frame.buf[25 * 192:26 * 192]))          # 눈 시간 표시
        flat = [(w, -28.0, -30.0) for w, _, _ in self.temps()]      # 변화 없는 날도 그려진다
        self.assertTrue(any(draw(9, flat)[1].buf[10 * 192:24 * 192]))
        
        # 최고(위)와 최저(아래) 숫자가 선 밖에 그려진다.
        self.assertTrue(any(frame.buf[1 * 192:6 * 192]))
        self.assertTrue(any(frame.buf[19 * 192:24 * 192]))

    def test_every_advice_line_fits_and_pages_rotate(self):
        font = kfont.load(9)
        for low, high, sky_, humidity in ((-20, -15, '눈', 20), (-6, -1, '비', 50),
                                          (30, 36, None, 80), (26, 32, None, 50), (5, 18, None, 50)):
            view = {'day': '내일', 'rows': [{'low': low, 'high': high, 'feels_low': low,
                                          'feels_high': high, 'sky': sky_}] * 2}
            for page in outlook.advice(view, humidity):
                for line in page['lines']:
                    self.assertLessEqual(font.width(line), 64, line)
        provider = weather.Provider({'name': 'x', 'latitude': 0, 'longitude': 0},
                                    fetcher=lambda *a: {'humidity': 40, 'temps': self.temps()},
                                    now=lambda: datetime(2026, 12, 25, 9, tzinfo=timeutil.KST))
        provider.refresh()
        pages = provider.extra_pages()
        self.assertEqual([k for k, _ in pages], ['humidity', 'outlook', 'advice', 'advice'])
        for kind, info in pages:
            scenes.REGISTRY[kind](64, 32, info=info).render(
                Frame(), 1000, Snapshot(NOW))
        calm = {'day': '오늘', 'rows': [{'low': 10, 'high': 18, 'feels_high': 18, 'sky': None}] * 2}
        self.assertEqual(outlook.advice(calm, 50), [])


class WeatherTest(unittest.TestCase):
    PAYLOAD = {'current': {'temperature_2m': -3.4, 'relative_humidity_2m': 51,
                           'weather_code': 71}}

    def test_parse_cache_backoff_and_expiry(self):
        now = [0.0]
        results = [weather.parse(self.PAYLOAD), OSError(), OSError()]

        def fetcher(lat, lon):
            r = results.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

        p = weather.Provider({'name': '테스트', 'latitude': 0, 'longitude': 0}, fetcher,
                             lambda: now[0])
        self.assertIsNone(p.get())
        self.assertEqual(p.refresh(), weather.REFRESH_S)
        with self.assertLogs('pi_led.info.polling'):
            self.assertEqual((p.refresh(), p.refresh()), (30, 60))
        self.assertEqual((p.get()['temp'], p.get()['stale']), (-3.4, False))
        now[0] = weather.EXPIRE_S + 1
        self.assertIsNone(p.get())

    def test_scene_with_and_without_data(self):
        scene = scenes.create('weather', 64, 32)
        empty, full = Frame(), Frame()
        scene.render(empty, 0, Snapshot(NOW))
        scene.render(full, 0, Snapshot(NOW, {'weather': dict(weather.parse(self.PAYLOAD),
                                                            name='테스트')}))
        self.assertNotEqual(empty.buf, full.buf)


class MediaTest(unittest.TestCase):
    def test_clip_loops_and_rejects_bad_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'a.anim')
            media.save(path, 16, 16, 50, [bytes([1]) * 768, bytes([2]) * 768])
            scene = scenes.create('media:' + str(path), 16, 16)
            frame = Frame(16, 16)
            for ms, value in ((0, 1), (50, 2), (100, 1)):
                scene.render(frame, ms, Snapshot(NOW))
                self.assertEqual(frame.buf[0], value)
            with self.assertRaises(ValueError):
                scenes.create('media:' + str(path), 64, 32)


class TextApiTest(unittest.TestCase):
    def test_color_wrap_and_scroll(self):
        self.assertEqual(text.parse_color('#ff8000'), (255, 128, 0))
        self.assertEqual(text.parse_color('빨강'), text.COLORS['red'])
        for bad in ('nope', (1, 2), (300, 0, 0)):
            with self.assertRaises(ValueError):
                text.parse_color(bad)
        font = kfont.load(11)
        lines = text.wrap('안녕하세요 반갑습니다 ' * 2, font, 64)
        self.assertTrue(all(font.width(line) <= 64 for line in lines))
        frame = text.render_text('안녕', (0, 255, 0))
        self.assertEqual({bytes(frame.buf[i:i + 3]) for i in range(0, 6144, 3)},
                         {bytes(3), bytes((0, 255, 0))})
        long = '아주 긴 문장은 옆으로 흘러갑니다 ' * 5
        self.assertNotEqual(text.render_text(long, elapsed_ms=1000).buf,
                            text.render_text(long, elapsed_ms=2000).buf)

    def test_layout_policy_by_length(self):
        short = text.Layout('안녕하세요')
        self.assertEqual((short.mode, short.size), ('static', 11))
        middle = text.Layout('오늘 저녁 일곱 시에 가족 모임')
        self.assertEqual((middle.mode, middle.size), ('static', 9))
        long = text.Layout('아주 긴 문장은 다음 줄로 넘기고 위로 천천히 올려서 끝까지 읽을 수 있게 합니다')
        self.assertEqual((long.mode, long.size), ('scroll', 11))
        self.assertGreater(long.duration, long.travel / text.SCROLL_PX_S)
        for layout in (short, middle, long):
            self.assertTrue(all(kfont.load(layout.size).width(s) <= 64 for s in layout.lines))
        first, last = Frame(), Frame()
        long.draw(first, 0, 'white')
        long.draw(last, (long.duration - 0.1) * 1000, 'white')
        self.assertNotEqual(first.buf, last.buf)

    def test_posted_message_overrides_then_expires(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'say.json')
            cfg = dict(config.load(ROOT / 'config' / 'example.json'), transition_ms=0,
                       playlist=[{'scene': 'fire', 'seconds': 10}])
            engine = Engine(cfg, clock=lambda: NOW, say_file=path)
            text.post(path, '테스트', '#00ff00', 30)
            engine.step(100)
            self.assertEqual(bytes(engine.frame.buf), bytes(text.render_text('테스트', '#00ff00').buf))
            self.assertEqual(engine.scheduler.elapsed_ms, 0)
            self.assertIsNone(text.read_posted(path, clock=lambda: 1e12))
            path.write_text('broken', encoding='utf-8')
            self.assertIsNone(text.read_posted(path))


class EventTest(unittest.TestCase):
    def setUp(self):
        self.events = content.load_events(ROOT / 'content' / 'events.json')
        self.items = content.load_library(ROOT / 'content', self.events)

    def playing(self, day):
        return [i['id'] for i in content.arrange(self.items, day, self.events)]

    def test_windows(self):
        ids = self.playing(date(2026, 12, 25))
        self.assertIn('event.christmas.tree', ids)
        ids = self.playing(date(2026, 12, 26))
        self.assertNotIn('event.christmas.tree', ids)
        self.assertIn('event.yearend.greeting', ids)
        self.assertIn('event.seollal.greeting', self.playing(date(2027, 2, 6)))
        self.assertFalse([i for i in self.playing(date(2027, 5, 5)) if i.startswith('event.')])
        self.assertIn('scene.aquarium', self.playing(date(2027, 5, 5)))
        self.assertIn('새해까지 D-6', content.event_messages(self.events, date(2026, 12, 26)))

    def test_greetings_are_not_truncated(self):
        for item in self.items:
            message = item.get('params', {}).get('message')
            if message:
                scene = program._content_slot(item, 64, 32, 1).make()
                self.assertEqual(''.join(scene.lines).replace(' ', ''), message.replace(' ', ''))
                self.assertIn(scene.layout.mode, ('static', 'scroll'))

    def test_every_event_item_renders(self):
        for item in self.items:
            if item['type'] == 'scene':
                slot = program._content_slot(item, 64, 32, 1)
                frame = Frame()
                slot.make().render(frame, 1500, Snapshot(NOW))
                self.assertTrue(any(frame.buf), item['id'])


class HotReloadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.dir = Path(self.tmp)
        (self.dir / 'clips').mkdir()
        (self.dir / 'events.json').write_text('{"events": []}', encoding='utf-8')
        self.catalog([{'id': 'a', 'scene': 'fire'}, {'id': 'bad', 'scene': 'nope'}])

    def catalog(self, items):
        (self.dir / 'catalog.json').write_text(json.dumps({'items': items}), encoding='utf-8')

    def test_add_remove_without_restart_and_survive_bad_files(self):
        library = content.Library(self.dir)
        cfg = dict(config.load(ROOT / 'config' / 'example.json'), interlude=None, news=None)
        with self.assertLogs('pi_led.playback.content'):
            engine = Engine(cfg, clock=lambda: NOW, library=library,
                            state_file=self.dir / 'state.json')
        engine.step(100)
        self.assertEqual([s.id for s in engine.scheduler.slots], ['a'])
        media.save(self.dir / 'clips' / 'new.anim', 64, 32, 40, [bytes([9]) * 6144])
        (self.dir / 'clips' / 'broken.anim').write_bytes(b'junk')
        with self.assertLogs('pi_led.playback.content'):
            engine.reload(force=True)
        ids = [s.id for s in engine.scheduler.slots]
        self.assertEqual(sorted(ids), ['a', 'clip.broken', 'clip.new'])
        engine.scheduler.select(ids.index('clip.broken'))
        with self.assertLogs('pi_led.playback.scheduler'):
            engine.step(100)                       # 깨진 클립은 건너뛴다
        current = engine.scheduler.slot.id
        self.assertNotEqual(current, 'clip.broken')
        self.assertEqual(json.loads((self.dir / 'state.json').read_text())['id'], current)
        (self.dir / 'catalog.json').write_text('{', encoding='utf-8')
        with self.assertLogs('pi_led.playback.content'):
            engine.reload(force=True)              # 깨진 catalog 는 이전 목록 유지
        self.assertEqual(len(engine.scheduler.slots), 3)


class NewsTest(unittest.TestCase):
    NOW_S = 1798142400.0          # 2026-12-24 20:00:00 UTC (KST 25일 05:00)

    @staticmethod
    def rss(*items):
        body = ''.join('<item><title>%s</title>%s</item>'
                       % (title, '<pubDate>%s</pubDate>' % date if date else '')
                       for title, date in items)
        return ('<rss><channel>%s</channel></rss>' % body).encode('utf-8')

    def test_only_recent_news_newest_first(self):
        data = self.rss(('한 시간 전', 'Fri, 25 Dec 2026 04:00:00 +0900'),
                        ('\u2018방금\u2019  속보', 'Fri, 25 Dec 2026 04:55:00 +0900'),
                        ('사흘 전', 'Tue, 22 Dec 2026 04:00:00 +0900'),
                        ('날짜 없음', None))
        now = [self.NOW_S]
        provider = news.Provider([{'name': 'N', 'url': 'u'}], lambda url: data,
                                 wall=lambda: now[0])
        self.assertIsNone(provider.next_headline())
        self.assertIsNone(program._news_slot('x', 64, 32, provider).make())
        provider.refresh()
        self.assertEqual([h[2] for h in provider.value()], ["'방금' 속보", '한 시간 전'])
        scene = program._news_slot('x', 64, 32, provider).make()
        self.assertEqual((scene.source, scene.headline), ('N 04:55', "'방금' 속보"))
        titles = [provider.next_headline()[2] for _ in range(4)]   # 표시는 반복한다
        self.assertEqual(titles, ['한 시간 전', "'방금' 속보", '한 시간 전', "'방금' 속보"])
        now[0] += 13 * 3600                 # 갱신이 끊겨도 묵은 기사는 내보내지 않는다
        self.assertIsNone(provider.next_headline())

    def test_only_new_articles_are_added_and_survive_restart(self):
        first = ('대전 세종 충남 오후부터 눈, 시간당 3cm', 'Fri, 25 Dec 2026 04:00:00 +0900')
        same = ('[속보] 대전·세종·충남 오후부터 눈...시간당 3cm', 'Fri, 25 Dec 2026 04:10:00 +0900')
        other = ('국회 본회의 예산안 통과', 'Fri, 25 Dec 2026 04:20:00 +0900')
        feed = [self.rss(first)]
        with tempfile.TemporaryDirectory() as tmp:
            def make():
                return news.Provider([{'name': 'A', 'url': 'a'}], lambda url: feed[0],
                                     wall=lambda: self.NOW_S, store_file=Path(tmp, 'news.json'))
            provider = make()
            provider.refresh()
            provider.next_headline()
            feed[0] = self.rss(first, same, other)
            provider.refresh()
            self.assertEqual([h[2] for h in provider.value()], [other[0], first[0]])
            self.assertEqual(provider.next_headline()[2], other[0])      # 새 기사 먼저
            restarted = make()
            self.assertEqual(len(restarted.value()), 2)                   # 수집 전에도 표시

    def test_rejects_entities_and_all_old_feed(self):
        with self.assertRaises(ValueError):
            news.parse(b'<!DOCTYPE x><rss/>')
        old = self.rss(('옛날', 'Tue, 22 Dec 2026 04:00:00 +0900'))
        provider = news.Provider([{'name': 'N', 'url': 'u'}], lambda url: old,
                                 wall=lambda: self.NOW_S)
        with self.assertLogs('pi_led.info.polling'):
            provider.refresh()
        self.assertIsNone(provider.value())

    def test_clock_shows_am_pm(self):
        frames = []
        for hour in (9, 21):
            frame = Frame()
            scenes.create('clock', 64, 32).render(frame, 0, Snapshot(NOW.replace(hour=hour)))
            frames.append(bytes(frame.buf))
        self.assertNotEqual(*frames)
