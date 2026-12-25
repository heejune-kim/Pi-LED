"""managed-hardware 의 root 전용 준비/원복. Python 3.7. docs/AUDIO_COEXISTENCE.md 참조.

순서(imom CHG-061 에서 확인): 상태 기록 → pulseaudio·alsa-state 정지 → rmmod
→ PWM 초기화 → [LED 데몬 실행] → PWM 초기화 → modprobe → 서비스 복구.
imom 서비스와 부팅 설정은 바꾸지 않는다. rmmod/modprobe 에 강제 옵션을 쓰지 않는다.
"""
import argparse
import fcntl
import glob
import json
import logging
import os
import subprocess

MODULE = 'snd_bcm2835'
BCM_IDS = ('b1', 'Headphones', 'ALSA')     # snd_bcm2835 가 만드는 카드 이름
log = logging.getLogger('pi_led.audio')


class AudioError(Exception):
    pass


def run_command(args, timeout=15):
    """(returncode, stdout). 시간 초과와 실행 실패는 AudioError."""
    try:
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioError('%s: %s' % (args[0], exc))
    return r.returncode, r.stdout.decode('utf-8', 'replace')


class Manager:
    def __init__(self, run=run_command, proc='/proc', state_dir='/run/pi-led',
                 pwm_reset='/opt/pi-led/bin/pwm-reset', user='pi', uid=1000):
        self.run = run
        self.proc = proc
        self.state_path = os.path.join(state_dir, 'audio-state.json')
        self.lock_path = os.path.join(state_dir, 'audio.lock')
        self.pwm_reset = pwm_reset
        self.pulse = ['sudo', '-u', user, 'env', 'XDG_RUNTIME_DIR=/run/user/%d' % uid,
                      'systemctl', '--user']

    # 조회
    def module_loaded(self):
        with open(os.path.join(self.proc, 'modules')) as f:
            return any(line.split()[0] == MODULE for line in f if line.strip())

    def _status(self, pattern):
        out = []
        for path in glob.glob(os.path.join(self.proc, 'asound', pattern, 'status')):
            with open(path) as f:
                out.append(f.read())
        return out

    def bcm_playing(self):
        for card in glob.glob(os.path.join(self.proc, 'asound', 'card[0-9]*')):
            try:
                with open(os.path.join(card, 'id')) as f:
                    ident = f.read().strip()
            except OSError:
                continue
            if ident in BCM_IDS:
                name = os.path.basename(card)
                if any('RUNNING' in s for s in self._status(name + '/pcm*p/sub*')):
                    return True
        return False

    def cards(self):
        """{카드 이름: 번호}. imom 설정이 번호(card 2)에 의존한다."""
        out = {}
        for card in glob.glob(os.path.join(self.proc, 'asound', 'card[0-9]*')):
            try:
                with open(os.path.join(card, 'id')) as f:
                    out[f.read().strip()] = int(os.path.basename(card)[4:])
            except OSError:
                continue
        return out

    def health(self):
        return {
            'imom': self.run(['systemctl', 'is-active', 'imom-server.service'])[0] == 0,
            'mic': any('RUNNING' in s for s in self._status('card[0-9]*/pcm*c/sub*')),
            'bluetooth': 'Connected: yes' in self.run(['bluetoothctl', 'info'])[1],
        }

    def check_health(self, before, cards, restored=False):
        now = self.health()
        lost = sorted(k for k in before if before[k] and not now[k])
        current = self.cards()
        # 해제 중에는 USB 등 다른 카드만, 원복 후에는 모든 카드의 번호가 같아야 한다.
        moved = sorted(name for name, number in cards.items()
                       if (restored or name not in BCM_IDS) and current.get(name) != number)
        if moved:
            lost.append('ALSA 카드 번호(%s)' % ', '.join(moved))
        if lost:
            raise AudioError('imom 상태가 나빠졌습니다: ' + ', '.join(lost))

    # 변경
    def _must(self, args):
        code, _ = self.run(args)
        if code != 0:
            raise AudioError('failed (%d): %s' % (code, ' '.join(args)))

    def _load_state(self):
        try:
            with open(self.state_path) as f:
                return json.load(f)
        except FileNotFoundError:
            return None

    def _save_state(self, state):
        tmp = self.state_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(state, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.state_path)

    def prepare(self):
        state = self._load_state()
        if state is None:          # 남은 기록이 있으면 최초 상태를 덮어쓰지 않는다
            if self.bcm_playing():
                raise AudioError('%s 장치에서 재생 중이라 중단합니다' % MODULE)
            state = {
                'module': self.module_loaded(),
                'pulse': self.run(self.pulse + ['is-active', 'pulseaudio.socket'])[0] == 0,
                'pulse_service':
                    self.run(self.pulse + ['is-active', 'pulseaudio.service'])[0] == 0,
                'alsa_state': self.run(['systemctl', 'is-active', 'alsa-state.service'])[0] == 0,
                'health': self.health(),
                'cards': self.cards(),
            }
            self._save_state(state)
        try:
            if self.module_loaded():
                if state['pulse']:
                    self._must(self.pulse + ['stop', 'pulseaudio.socket', 'pulseaudio.service'])
                if state['alsa_state']:
                    self._must(['systemctl', 'stop', 'alsa-state.service'])
                self._must(['rmmod', MODULE])
                if self.module_loaded():
                    raise AudioError(MODULE + ' 이 남아 있습니다')
            self._must([self.pwm_reset])
            self.check_health(state['health'], state['cards'])
        except (AudioError, OSError):
            log.exception('prepare failed, restoring')
            self.restore()
            raise

    def verify(self):
        state = self._load_state()
        if state is None:
            raise AudioError('prepare 기록이 없습니다')
        self.check_health(state['health'], state['cards'])

    def restore(self):
        state = self._load_state()
        if state is None:
            return
        errors = []

        def attempt(args):
            try:
                self._must(args)
            except AudioError as exc:
                errors.append(str(exc))

        if state['module'] and not self.module_loaded():
            attempt([self.pwm_reset])          # 실패해도 오디오 복구는 계속한다
            attempt(['modprobe', MODULE])
        if state['alsa_state']:
            attempt(['systemctl', 'start', 'alsa-state.service'])
        if state['pulse']:
            attempt(self.pulse + ['start', 'pulseaudio.socket'])
        if state.get('pulse_service'):          # socket 만으로는 서비스가 뜨지 않는다
            attempt(self.pulse + ['start', 'pulseaudio.service'])
        if not errors:
            try:
                self.check_health(state['health'], state['cards'], restored=state['module'])
            except AudioError as exc:
                errors.append(str(exc))
        if errors:                              # 기록을 남겨 다시 restore 할 수 있게 한다
            raise AudioError('; '.join(errors))
        os.unlink(self.state_path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('action', choices=['prepare', 'verify', 'restore'])
    ap.add_argument('--user', default='pi')
    ap.add_argument('--uid', type=int, default=1000)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(name)s: %(message)s')
    if os.geteuid() != 0:
        ap.error('root 권한이 필요합니다')
    manager = Manager(user=args.user, uid=args.uid)
    os.makedirs(os.path.dirname(manager.lock_path), exist_ok=True)
    with open(manager.lock_path, 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)     # 중복 실행 방지
        try:
            getattr(manager, args.action)()
        except AudioError as exc:
            log.error('%s', exc)
            return 1
    log.info('%s ok', args.action)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
