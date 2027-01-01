"""Cross-platform project entry point. No GPIO or third-party imports."""
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DOCS = ['AGENTS.md', 'README.md'] + ['docs/%s.md' % n for n in (
    'DESIGN', 'HARDWARE', 'TARGET_ENVIRONMENT', 'AUDIO_COEXISTENCE', 'OPERATIONS', 'STATUS', 'ROADMAP', 'DECISIONS', 'PROTOCOL')]
PROBE = """set -eu
printf 'model='
if test -r /proc/device-tree/model; then tr -d '\\000' </proc/device-tree/model; fi
printf '\\n'
uname -smr
getconf LONG_BIT
grep '^PRETTY_NAME=' /etc/os-release || :
for cmd in python3 g++ make git; do
  if command -v "$cmd" >/dev/null; then "$cmd" --version 2>&1 | head -n 1; fi
done
if test -d /sys/module/snd_bcm2835; then echo snd_bcm2835=loaded; else echo snd_bcm2835=not_detected; fi
if command -v vcgencmd >/dev/null; then vcgencmd get_throttled || :; fi
cd "$HOME/Private/rpi-rgb-led-matrix" || exit 2
git rev-parse HEAD || :
for f in examples-api-use/demo lib/librgbmatrix.a lib/librgbmatrix.so include/led-matrix.h; do
  if test -f "$f"; then echo "present $f"; else echo "missing $f"; fi
done
if command -v systemctl >/dev/null; then
  systemctl list-units --all --no-legend --no-pager 'imom*' | awk '{print $1,$3,$4}'
  systemctl --user list-units --all --no-legend --no-pager 'imom*' | awk '{print $1,$3,$4}'
fi
"""

def load_config(path):
    from pi_led import config
    return config.load(path)


def cmd_check(args):
    print(platform.system(), platform.machine(), sys.version.split()[0])
    for tool in ('git', 'ssh', 'scp'):
        print(tool, shutil.which(tool) or 'missing (not needed for local preview)')
    for filename in DOCS:
        if not (ROOT / filename).read_text(encoding='utf-8').strip():
            raise ValueError(filename + ' is empty')
    cfg = load_config(args.config)
    if cfg['output'] != 'preview':
        raise ValueError('Invalid starter configuration')
    print('Starter check OK. RGB bytes per frame:', cfg['width'] * cfg['height'] * 3)
    return 0


def cmd_probe(args):
    from pi_led.system import remote
    settings = remote.load(args.remote)
    if args.host:
        settings = {'host': args.host}
    command = remote.ssh_command(settings)
    if not shutil.which('ssh'):
        raise ValueError('OpenSSH client not found')
    # bytes 로 보내 Windows 에서도 LF 가 CRLF 로 바뀌지 않게 한다.
    return subprocess.run(command + ['sh', '-s'], input=PROBE.encode('ascii'),
                          timeout=35, cwd=str(ROOT)).returncode


def one_scene(cfg, name):
    from pi_led import scenes
    if name not in scenes.REGISTRY:
        raise ValueError('unknown scene %r: %s' % (name, ', '.join(scenes.REGISTRY)))
    return dict(cfg, playlist=[{'scene': name, 'seconds': 3600}], interlude=None, content=None,
                news=None)


def cmd_setup(args):
    """로컬 디렉터리와 설정 틀만 만든다. 아무것도 설치하지 않는다."""
    local = ROOT / 'local'
    local.mkdir(exist_ok=True)
    target = local / 'remote.json'
    if target.exists():
        print('keep  ', target)
    else:
        shutil.copyfile(str(ROOT / 'config' / 'remote.example.json'), str(target))
        print('create', target, '(host 를 채우세요)')
    from pi_led.gfx import accel
    print('numpy ', accel.np.__version__ if accel.np is not None else 'missing (선택 사항)')
    print('g++   ', shutil.which('g++') or 'missing (데몬 mock 테스트는 건너뜀)')
    return 0


def cmd_list_scenes(args):
    from pi_led import scenes
    for name, cls in scenes.REGISTRY.items():
        print('%-12s %s' % (name, cls.title))
    return 0


def cmd_preview(args):
    from pi_led.sim.server import serve
    cfg = load_config(args.config)
    if args.scene:
        cfg = one_scene(cfg, args.scene)
    serve(cfg, args.bind, args.port, args.open, args.seed)
    return 0


def cmd_snapshot(args):
    from pi_led.gfx import image
    from pi_led.output import offline
    from pi_led import scenes, timeutil
    cfg = load_config(args.config)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.scene:
        one_scene(cfg, args.scene)
    names = [args.scene] if args.scene else list(scenes.REGISTRY)
    encode = image.png_bytes if args.format == 'png' else image.ppm_bytes
    start = timeutil.parse_time(args.time)
    for name in names:
        frames = offline.render_sequence(name, args.at, args.frames, args.fps or cfg['fps'],
                                         cfg['width'], cfg['height'], args.seed, start)
        for n, frame in enumerate(frames):
            path = out / ('%s-%04d.%s' % (name, n, args.format))
            path.write_bytes(encode(frame, args.scale))
        print('%s: %d frame(s) -> %s' % (name, args.frames, out))
    return 0


def cmd_benchmark(args):
    import time
    from pi_led.gfx import accel
    from pi_led.output import offline
    from pi_led import scenes
    cfg = load_config(args.config)
    print('python %s, numpy %s, %dx%d, %d frames at %d FPS'
          % (platform.python_version(), accel.np.__version__ if accel.np is not None else 'off',
             cfg['width'], cfg['height'], args.frames, cfg['fps']))
    print('%-12s %9s %9s %9s' % ('scene', 'avg ms', 'p95 ms', 'max ms'))
    for name in scenes.REGISTRY:
        times = []
        frames = offline.render_sequence(name, 0, args.frames, cfg['fps'], cfg['width'], cfg['height'])
        while True:
            started = time.perf_counter()
            if next(frames, None) is None:
                break
            times.append((time.perf_counter() - started) * 1000)
        times.sort()
        print('%-12s %9.2f %9.2f %9.2f' % (name, sum(times) / len(times),
                                          times[int(len(times) * 0.95)], times[-1]))
    return 0


def cmd_run(args):
    from pi_led.output.runner import run
    cfg = load_config(args.config)
    if args.scene:
        cfg = one_scene(cfg, args.scene)
    run(cfg, args.socket, args.seed, args.frames)
    return 0


def cmd_say(args):
    from pi_led.gfx import text
    message = ' '.join(args.text).replace('\\n', '\n')
    seconds = args.seconds
    if seconds is None:
        seconds = max(8.0, min(60.0, text.scroll_seconds(message)))
    text.post(ROOT / 'local' / 'say.json', message, args.color, seconds)
    print('%.0f초 동안 표시합니다' % seconds)
    return 0


def cmd_api_setup(args):
    from pi_led.api import service
    path = service.setup(ROOT / 'local', args.bind, args.port)
    print('%s 를 만들었습니다(토큰은 파일 안에 있습니다). 렌더러를 다시 켜면 적용됩니다.' % path)
    return 0


def cmd_test(args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    if args.update_golden:
        env['PI_LED_UPDATE_GOLDEN'] = '1'
    return subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-t', '.'],
                          cwd=str(ROOT), env=env).returncode


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='action')
    sub.required = True

    def add(name, func, help_text):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(func=func)
        p.add_argument('--config', default=str(ROOT / 'config' / 'example.json'))
        return p

    add('check', cmd_check, '로컬 파일과 설정 확인')
    p = add('probe', cmd_probe, 'Pi 읽기 전용 점검')
    p.add_argument('--host', help='OpenSSH alias (local/remote.json 대신 사용)')
    p.add_argument('--remote', default=str(ROOT / 'local' / 'remote.json'))
    add('setup', cmd_setup, '로컬 설정 틀 생성')
    add('list-scenes', cmd_list_scenes, '장면 목록')
    p = add('preview', cmd_preview, '브라우저 시뮬레이터')
    p.add_argument('--scene')
    p.add_argument('--bind', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8064)
    p.add_argument('--open', action='store_true', help='기본 브라우저 열기')
    p.add_argument('--seed', type=int, default=1)
    p = add('snapshot', cmd_snapshot, 'GUI 없이 PNG/PPM 저장')
    p.add_argument('--scene')
    p.add_argument('--at', type=float, default=3.0, help='장면 시작 후 초')
    p.add_argument('--frames', type=int, default=1)
    p.add_argument('--fps', type=float)
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--time', default='2026-12-25T05:08:30', help='KST')
    p.add_argument('--format', choices=['png', 'ppm'], default='png')
    p.add_argument('--scale', type=int, default=1)
    p.add_argument('--out', default=str(ROOT / 'build' / 'snapshots'))
    p = add('benchmark', cmd_benchmark, '장면별 렌더 시간')
    p.add_argument('--frames', type=int, default=300)
    p = add('run', cmd_run, '렌더러를 출력 데몬에 연결')
    p.add_argument('--socket', required=True)
    p.add_argument('--scene')
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--frames', type=int)
    p = add('say', cmd_say, '실행 중인 전광판에 한글 문구 표시')
    p.add_argument('text', nargs='+')
    p.add_argument('--color', default='white', help='#RRGGBB 또는 색 이름(빨강, red ...)')
    p.add_argument('--seconds', type=float)
    p = add('api-setup', cmd_api_setup, '문구 API 설정 파일과 토큰 만들기')
    p.add_argument('--bind', action='append', help='받을 주소(여러 번 가능, 기본 127.0.0.1)')
    p.add_argument('--port', type=int, default=8065)
    p = add('test', cmd_test, '단위 및 golden 테스트')
    p.add_argument('--update-golden', action='store_true')

    args = ap.parse_args()
    try:
        return args.func(args)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print('error:', exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
