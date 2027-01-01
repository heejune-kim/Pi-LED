"""브라우저 Canvas 시뮬레이터. 서버는 원본 RGB 프레임만 보내고
원형 LED·밝기·gamma·glow 같은 표시 효과는 브라우저에서만 적용한다."""
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pi_led import config
from pi_led.fsutil import write_atomic
from pi_led.playback import content, program
from pi_led.info import indoor, news, weather
from pi_led.gfx import text
from pi_led.gfx.frame import Frame
from pi_led.scenes.base import Snapshot
from pi_led.playback.scheduler import Scheduler
from pi_led.timeutil import now_kst

log = logging.getLogger('pi_led.engine')
PAGE = Path(__file__).with_name('index.html')
ROOT = Path(__file__).resolve().parents[2]
LOOPBACK = ('127.0.0.1', 'localhost', '::1')


class Engine:
    def __init__(self, cfg, seed=0, clock=now_kst, weather=None, messages_file=None,
                 say_file=None, library=None, news=None, state_file=None, indoor=None):
        self.cfg, self.library, self.news, self.state_file = cfg, library, news, state_file
        self.library_checked, self.saved_id = 0.0, None
        self.board = None           # API 로 등록한 문구(api.board.Board)
        self.say_layout = None
        self.say_file, self.say, self.say_checked, self.say_ms = say_file, None, 0.0, 0.0
        self.weather, self.messages_file = weather, messages_file
        self.indoor = indoor
        self.messages, self.messages_read = [], 0.0
        self.fps = cfg['fps']
        self.scheduler = Scheduler(config.playlist(cfg) if library is None else
                                   [{'scene': 'clock', 'seconds': 10}], cfg['width'],
                                   cfg['height'], seed, transition_ms=cfg.get('transition_ms', 0))
        self.frame = Frame(cfg['width'], cfg['height'])
        self.clock = clock
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.data = bytes(self.frame.buf)
        self.seq = 0
        self.pending_ms = 0.0
        self.fresh = threading.Condition(self.lock)
        self.measured_fps = 0.0
        self.render_ms = 0.0
        if library is not None:
            self.reload(force=True)
            self.resume()

    def reload(self, force=False):
        """10초마다 콘텐츠 파일과 날짜를 확인해 재생 목록을 갈아 끼운다(재시작 불필요)."""
        if self.library is None or (not force and time.monotonic() - self.library_checked < 10):
            return
        self.library_checked = time.monotonic()
        if not self.library.refresh(self.clock().date()):
            return
        slots = program.build(self.cfg, self.library.playlist(), self.news, weather=self.weather,
                              indoor=self.indoor)
        if slots:
            self.scheduler.set_slots(slots)
            log.info('playlist: %d slots', len(slots))

    def resume(self):
        """마지막으로 재생하던 항목부터 잇는다."""
        try:
            saved = json.loads(Path(self.state_file).read_text(encoding='utf-8'))['id']
        except (OSError, TypeError, ValueError, KeyError):
            return
        self.scheduler.select_id(saved)

    def remember(self):
        slot_id = self.scheduler.slot.id
        if slot_id != self.saved_id and not slot_id.startswith(('clock@', 'weather@', 'forecast@', 'extra@', 'indoor@', 'motion@',
                                                                 'news@')):
            log.info('play %s', slot_id)       # journalctl 로 무엇이 나왔는지 확인한다
        if self.state_file and slot_id != self.saved_id:
            self.saved_id = slot_id
            try:
                write_atomic(self.state_file, json.dumps({'id': slot_id}))
            except OSError:
                log.warning('cannot save state')

    def quantize(self, dt_ms):
        """실제 경과 시간을 프레임 주기의 정수배로 바꾼다(나머지는 이월).
        타이머 지터가 있어도 애니메이션 이동량이 프레임마다 같아진다."""
        period = 1000.0 / self.fps
        self.pending_ms += min(dt_ms, 1000.0)
        frames = max(0, int(self.pending_ms / period + 0.5))
        self.pending_ms -= frames * period
        return frames * period

    def posted(self):
        if self.say_file and time.monotonic() - self.say_checked >= 0.5:
            self.say_checked = time.monotonic()
            say = text.read_posted(self.say_file)
            if say and (not self.say or say['id'] != self.say['id']):
                self.say_ms = 0.0
            self.say = say
        return self.say

    def data_for_scenes(self):
        if self.messages_file and time.monotonic() - self.messages_read > 5:
            self.messages_read = time.monotonic()
            try:
                lines = Path(self.messages_file).read_text(encoding='utf-8')[:2000].splitlines()
            except (OSError, UnicodeError):
                lines = []
            self.messages = [s.strip() for s in lines if s.strip()]
        messages = list(self.messages)
        if self.library is not None:
            messages = content.event_messages(self.library.events, self.clock().date()) + messages
        return {'weather': self.weather.get() if self.weather else None, 'messages': messages,
                'presence': self.indoor.presence() if self.indoor else (None, None)}

    def step(self, dt_ms):
        with self.lock:
            advance = self.quantize(dt_ms)
            self.reload()
            say = self.posted()
            started = time.perf_counter()
            if say:                     # 요청 문구가 있는 동안 장면은 멈춰 둔다
                self.say_ms += advance
                if self.say_layout is None or self.say_layout[0] != say['id']:
                    self.say_layout = (say['id'], text.Layout(say['text'], self.frame.width,
                                                              self.frame.height))
                self.frame.clear()
                self.say_layout[1].draw(self.frame, self.say_ms, say['color'])
            else:
                self.play(advance)
            self.render_ms = (time.perf_counter() - started) * 1000
            self.data = bytes(self.frame.buf)
            self.seq += 1
            self.fresh.notify_all()

    def play(self, advance):
        """재생 목록을 진행한다. 애니메이션이 끝난 자리에 등록 문구를 끼워 넣는다."""
        snapshot = Snapshot(self.clock(), self.data_for_scenes())
        if self.board_step(lambda board: board.render(self.frame, advance, snapshot)):
            return
        before = self.scheduler.slot.id
        self.scheduler.tick(advance)
        # 시계·날씨·뉴스 화면(id 에 @)이 아닌 항목이 끝났을 때만.
        if '@' not in before and self.scheduler.slot.id != before:
            def boundary(board):
                board.animation_done()
                return board.render(self.frame, 0, snapshot)
            if self.board_step(boundary):
                return
        self.scheduler.render(self.frame, snapshot)
        self.remember()

    def board_step(self, action):
        """문구 기능의 오류는 여기서 막는다. 실패하면 그 기능만 끄고 재생은 계속한다."""
        if self.board is None:
            return False
        try:
            return action(self.board)
        except Exception:
            log.exception('message board disabled')
            self.board = None
            return False

    def run(self):
        period = 1.0 / self.fps
        last = deadline = time.monotonic()
        window_start, window_count = last, 0
        while not self.stop.is_set():
            now = time.monotonic()
            self.step((now - last) * 1000)
            last = now
            window_count += 1
            if now - window_start >= 1.0:
                self.measured_fps = window_count / (now - window_start)
                window_start, window_count = now, 0
            deadline += period
            delay = deadline - time.monotonic()
            if delay < 0:          # 늦은 프레임은 버리고 다시 맞춘다
                deadline = time.monotonic()
            else:
                self.stop.wait(delay)

    def command(self, cmd, value=None):
        with self.lock:
            s = self.scheduler
            if cmd == 'pause':
                s.paused = not s.paused
            elif cmd == 'next':
                s.next()
            elif cmd == 'prev':
                s.previous()
            elif cmd == 'restart':
                s.restart()
            elif cmd == 'select' and value is not None:
                s.select(int(value))
            else:
                raise ValueError(cmd)

    def snapshot(self, after=None):
        with self.lock:
            if after is not None:
                self.fresh.wait_for(lambda: self.seq != after, timeout=0.5)
            s = self.scheduler
            return self.data, {
                'width': self.frame.width, 'height': self.frame.height, 'seq': self.seq,
                'scene': getattr(s.scene, 'title', s.slot.title), 'index': s.index, 'paused': s.paused,
                'elapsed': round(s.elapsed_ms / 1000, 1), 'fps': round(self.measured_fps, 1),
                'target_fps': self.fps, 'render_ms': round(self.render_ms, 2),
                'errors': s.errors, 'scenes': [slot.title for slot in s.slots],
            }


def make_engine(cfg, seed=0):
    """실행용 엔진: 콘텐츠 저장소, 날씨·뉴스 수집 스레드, 문구·상태 파일을 연결한다."""
    local = ROOT / 'local'
    local.mkdir(exist_ok=True)
    weather_feed = weather.Provider(cfg['weather']) if cfg.get('weather') else None
    indoor_feed = indoor.Provider(cfg['indoor'], store_file=local / 'motion.json') if cfg.get('indoor') else None
    news_feed = news.Provider(cfg['news']['feeds'],
                              store_file=local / 'news.json') if cfg.get('news') else None
    library = content.Library(ROOT / cfg['content']['dir']) if cfg.get('content') else None
    engine = Engine(cfg, seed, indoor=indoor_feed, weather=weather_feed, news=news_feed, library=library,
                    messages_file=local / 'messages.txt', say_file=local / 'say.json',
                    state_file=local / 'state.json' if library else None)
    for feed in (weather_feed, news_feed, indoor_feed):
        if feed:
            feed.start(engine.stop)
    return engine


def make_server(engine, bind='127.0.0.1', port=8064):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        timeout = 30
        disable_nagle_algorithm = True   # 헤더·본문 분할 전송의 40ms 지연 방지

        def log_message(self, *args):
            pass

        def _host_ok(self):
            # 루프백 바인드에서는 DNS rebinding 을 막는다.
            if bind not in LOOPBACK:
                return True
            host = urlsplit('//' + self.headers.get('Host', '')).hostname
            return host in LOOPBACK

        def _send(self, code, body=b'', ctype='text/plain', headers=()):
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self._host_ok():
                return self._send(403)
            path = urlsplit(self.path).path
            if path == '/':
                return self._send(200, PAGE.read_bytes(), 'text/html; charset=utf-8')
            if path == '/frame':
                try:
                    after = int(parse_qs(urlsplit(self.path).query)['after'][0])
                except (KeyError, ValueError):
                    after = None
                data, state = engine.snapshot(after)
                return self._send(200, data, 'application/octet-stream',
                                  [('X-State', json.dumps(state))])
            self._send(404)

        def do_POST(self):
            url = urlsplit(self.path)
            # 사용자 정의 헤더가 없으면 거부해 다른 웹 페이지의 요청을 막는다.
            if not self._host_ok() or self.headers.get('X-Pi-Led') != '1':
                self.close_connection = True
                return self._send(403)
            if url.path != '/control':
                return self._send(404)
            query = parse_qs(url.query)
            try:
                engine.command(query['cmd'][0], query.get('value', [None])[0])
            except (KeyError, ValueError):
                return self._send(400)
            self._send(204)

    server = ThreadingHTTPServer((bind, port), Handler)
    server.daemon_threads = True
    return server


def serve(cfg, bind='127.0.0.1', port=8064, open_browser=False, seed=0):
    engine = make_engine(cfg, seed)
    server = make_server(engine, bind, port)
    thread = threading.Thread(target=engine.run, daemon=True)
    thread.start()
    url = 'http://%s:%d/' % ('127.0.0.1' if bind == '0.0.0.0' else bind, server.server_address[1])
    print('Simulator: %s  (Ctrl+C 로 종료)' % url, flush=True)
    if bind not in LOOPBACK:
        print('주의: 인증 없이 네트워크에 노출됩니다.', flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        engine.stop.set()
        server.server_close()
