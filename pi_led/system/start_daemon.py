"""설정 파일의 밝기로 출력 데몬을 실행한다(systemd ExecStart). Python 3.7.

config/example.json 의 hub75.brightness_percent 를 읽어 데몬으로 프로세스를 바꾼다.
"""
import argparse
import os

from pi_led import config

DAEMON = '/opt/pi-led/bin/pi-led-daemon'


def command(cfg, extra):
    brightness = cfg.get('hub75', {}).get('brightness_percent', 10)
    return [DAEMON, '--brightness', str(brightness)] + list(extra)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--config', default='config/example.json')
    args, extra = ap.parse_known_args(argv)      # 나머지는 데몬에 그대로 넘긴다
    argv = command(config.load(args.config), extra)
    os.execv(argv[0], argv)


if __name__ == '__main__':
    main()
