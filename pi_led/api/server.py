"""문구 등록 HTTP API(docs/API.md). 토큰 필수. 문서 페이지(/docs)는 두지 않는다. Python 3.7."""
import hmac
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from pi_led.api.store import BACKGROUNDS, DEFAULTS, MAX_MESSAGES

log = logging.getLogger('pi_led.api')

MAX_BODY = 8192
MIN_TOKEN = 24
BIND_RETRY_S = 30
MAX_CONNECTIONS = 8              # 요청이 몰려도 렌더링이 밀리지 않게


class Limited(ThreadingHTTPServer):
    """동시에 MAX_CONNECTIONS 개까지만 처리하고 넘으면 바로 끊는다."""

    def __init__(self, address, handler):
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def make_server(store, token, bind, port, clips=lambda: [], indoor=None):
    if not isinstance(token, str) or len(token) < MIN_TOKEN:
        raise ValueError('api token must be at least %d characters' % MIN_TOKEN)
    expected = ('Bearer ' + token).encode('utf-8')

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        server_version = 'pi-led'
        sys_version = ''
        timeout = 10

        def log_message(self, *args):
            pass

        def _send(self, code, body=None):
            data = b'' if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
            if code >= 400:
                self.close_connection = True           # 읽지 않은 본문이 남을 수 있다
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            if self.close_connection:
                self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(data)

        def _fail(self, code, message):
            self._send(code, {'error': message})

        def _body(self):
            if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
                raise ValueError('Content-Type must be application/json')
            length = int(self.headers.get('Content-Length', ''))
            if not 0 < length <= MAX_BODY:
                raise ValueError('body must be 1..%d bytes' % MAX_BODY)
            return json.loads(self.rfile.read(length).decode('utf-8'))

        def _route(self):
            given = self.headers.get('Authorization', '').encode('utf-8', 'replace')
            if not hmac.compare_digest(given, expected):
                return self._fail(401, 'missing or wrong token')
            url = urlsplit(self.path)
            parts = [p for p in url.path.split('/') if p]
            method = self.command
            try:
                if parts == ['v1', 'messages']:
                    if method == 'GET':
                        return self._send(200, {'messages': store.list(), 'max': MAX_MESSAGES})
                    if method == 'POST':
                        return self._send(201, store.add(self._body()))
                    return self._fail(405, 'use GET or POST')
                if len(parts) == 3 and parts[:2] == ['v1', 'messages']:
                    key = parts[2]
                    if method == 'GET':
                        item = store.get(key)
                    elif method in ('PUT', 'PATCH'):
                        if store.get(key) is None:
                            return self._fail(404, 'no such message')
                        item = store.update(key, self._body(), method == 'PATCH')
                    elif method == 'DELETE':
                        if store.delete(key):
                            return self._send(200, {'deleted': key})
                        item = None
                    else:
                        return self._fail(405, 'use GET, PUT, PATCH or DELETE')
                    return self._send(200, item) if item else self._fail(404, 'no such message')
                if parts == ['v1', 'backgrounds'] and method == 'GET':
                    word = parse_qs(url.query).get('q', [''])[0].lower()
                    found = [c for c in clips() if word in c]
                    return self._send(200, {'scenes': list(BACKGROUNDS), 'clips': found[:100],
                                            'clip_count': len(found)})
                if parts == ['v1', 'indoor'] and method == 'GET':
                    if indoor is None:
                        return self._fail(404, 'no indoor sensor configured')
                    return self._send(200, indoor())
                if parts == ['v1', 'defaults'] and method == 'GET':
                    return self._send(200, DEFAULTS)
                return self._fail(404, 'no such path')
            except (ValueError, UnicodeError, RecursionError) as exc:
                return self._fail(400, str(exc)[:200])
            except OSError:
                log.exception('api storage error')
                return self._fail(500, 'cannot save')

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _route

    server = Limited((bind, port), Handler)
    server.daemon_threads = True
    return server


def start(store, settings, stop, clips, indoor=None):
    """settings: {'bind': [주소], 'port', 'token'}. 주소가 아직 없으면(부팅 직후) 다시 시도한다."""
    def serve(address):
        while not stop.is_set():
            try:
                server = make_server(store, settings.get('token'), address,
                                     settings.get('port', 8065), clips, indoor)
            except OSError as exc:
                log.warning('api cannot listen on %s: %s', address, type(exc).__name__)
                stop.wait(BIND_RETRY_S)
                continue
            except ValueError as exc:
                log.error('api disabled: %s', exc)
                return
            log.info('api listening on %s:%s', address, server.server_address[1])
            server.serve_forever()
            return

    for address in settings.get('bind') or ['127.0.0.1']:
        threading.Thread(target=serve, args=(address,), daemon=True, name='api').start()
