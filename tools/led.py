#!/usr/bin/env python3
"""LED 를 켜고 끄고 설정을 바꾼다(파이에서는 `pi-led` 명령).

  pi-led                     상태와 현재 설정
  pi-led brightness 50       밝기
  pi-led set CLOCK_EVERY 5   설정 바꾸고 바로 적용
  pi-led edit                설정 파일을 열고 저장하면 적용
  pi-led apply               파일을 직접 고친 뒤 적용
  pi-led on | off            켜기 | 끄기(오디오 원복)
  pi-led log                 최근에 나온 애니
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from pi_led import config, userenv  # noqa: E402

ENV = ROOT / 'local' / '.env'


def systemctl(*args):
    subprocess.run(['sudo', 'systemctl'] + list(args), check=True)


def restart(what):
    """daemon 이면 둘 다(20~30초 꺼짐), 아니면 렌더러만. 꺼져 있으면 건드리지 않는다."""
    if subprocess.run(['systemctl', 'is-active', '--quiet', 'pi-led-daemon']).returncode:
        print('LED 가 꺼져 있습니다. 다음에 켤 때 적용됩니다.')
    elif what == 'daemon':
        print('LED 를 다시 켭니다(20~30초)...')
        systemctl('stop', 'pi-led-daemon')
        systemctl('start', 'pi-led-renderer')
    else:
        systemctl('restart', 'pi-led-renderer')


def status():
    for unit in ('pi-led-daemon', 'pi-led-renderer', 'pi-led-boot.timer', 'imom-server'):
        state = subprocess.run(['systemctl', 'is-active', unit], stdout=subprocess.PIPE)
        print('%-18s %s' % (unit, state.stdout.decode().strip()))
    cfg = config.load(ROOT / 'config' / 'example.json')
    seconds = {i['scene']: i['seconds'] for i in cfg.get('interlude') or []}
    now = {'BRIGHTNESS': cfg['hub75']['brightness_percent'],
           'CLOCK_EVERY': cfg.get('interlude_every', 1),
           'CLOCK_SECONDS': seconds.get('clock'), 'WEATHER_SECONDS': seconds.get('weather'),
           'NEWS_EVERY': (cfg.get('news') or {}).get('every'),
           'NEWS_FONT': (cfg.get('news') or {}).get('font', 9)}
    print('설정 파일: %s' % ENV)
    for key, value in now.items():
        print('  %-16s %-5s %s' % (key, value, userenv.KEYS[key][3]))


def set_value(key, text):
    key = key.upper()
    try:
        value = userenv.parse_value(key, text)
    except ValueError as exc:
        raise SystemExit(str(exc))
    values = userenv.read(ENV)
    values[key] = value
    ENV.parent.mkdir(parents=True, exist_ok=True)
    userenv.write(ENV, values)
    print('%s=%d' % (key, value))
    restart(userenv.KEYS[key][2])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('action', nargs='?', default='status',
                    choices=['status', 'brightness', 'set', 'edit', 'apply', 'on', 'off', 'log'])
    ap.add_argument('args', nargs='*')
    a = ap.parse_args(argv)
    expected = {'brightness': 1, 'set': 2}.get(a.action, 0)
    if len(a.args) != expected:
        ap.error('%s 에는 값 %d개가 필요합니다' % (a.action, expected))
    if a.action == 'status':
        status()
    elif a.action == 'brightness':
        set_value('BRIGHTNESS', a.args[0])
    elif a.action == 'set':
        set_value(*a.args)
    elif a.action in ('edit', 'apply'):
        if a.action == 'edit':
            if not ENV.is_file():
                userenv.write(ENV, {})
            subprocess.run([os.environ.get('EDITOR', 'nano'), str(ENV)], check=True)
        userenv.read(ENV)          # 잘못 적은 줄이 있으면 알려 준다
        restart('daemon')
    elif a.action == 'on':
        systemctl('start', 'pi-led-renderer')
    elif a.action == 'off':
        systemctl('stop', 'pi-led-daemon')
    else:
        subprocess.run('sudo journalctl -u pi-led-renderer -o short --since "30 min ago" '
                       '--no-pager | grep "play " | tail -20', shell=True)


if __name__ == '__main__':
    main()
