"""부팅 직후 LED 를 켜기 전에 imom 오디오가 자리 잡았는지 기다린다. Python 3.7.

내장 사운드(snd_bcm2835)를 내리기 전에 USB 마이크가 제 번호(card 2)를 받아야 한다.
조건이 끝내 맞지 않으면 실패해서 LED 를 켜지 않는다(오디오는 건드리지 않은 상태).
"""
import argparse
import logging
import time

from pi_led.system.audio_pwm import AudioError, Manager

log = logging.getLogger('pi_led.boot')


def ready(manager, mic, card):
    """아직 아니면 이유를, 준비됐으면 None."""
    number = manager.cards().get(mic)
    if number != card:
        return 'USB 마이크(%s) 카드 번호가 %s 입니다(기대 %d)' % (mic, number, card)
    try:
        if manager.run(['systemctl', 'is-active', 'imom-server.service'])[0] != 0:
            return 'imom-server 가 아직 동작하지 않습니다'
    except AudioError as exc:
        return str(exc)
    return None


def wait(manager, mic='Set', card=2, stable_s=20, timeout_s=600, step_s=2,
         clock=time.monotonic, sleep=time.sleep):
    """조건이 stable_s 동안 계속 맞으면 True, timeout_s 가 지나면 False."""
    start, since = clock(), None
    while True:
        reason = ready(manager, mic, card)
        now = clock()
        if reason is None:
            since = now if since is None else since
            if now - since >= stable_s:
                return True
        else:
            since = None
        if now - start >= timeout_s:
            log.error('LED 를 켜지 않습니다: %s', reason or '상태가 안정되지 않습니다')
            return False
        sleep(step_s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--mic', default='Set', help='/proc/asound/cardN/id')
    ap.add_argument('--card', type=int, default=2)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(name)s: %(message)s')
    if not wait(Manager(), args.mic, args.card):
        return 1
    log.info('audio ready')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
