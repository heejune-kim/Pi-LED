"""managed-hardware 준비/원복 mock 시험. 실제 모듈·서비스·레지스터를 건드리지 않는다."""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if os.name == 'posix':
    from pi_led.system import audio_pwm, boot_wait


class FakePi:
    def __init__(self, root, module=True, pulse=True):
        self.proc = Path(root, 'proc')
        card = self.proc / 'asound' / 'card2' / 'pcm0c' / 'sub0'
        card.mkdir(parents=True)
        (card.parents[1] / 'id').write_text('Set\n')
        self.card_dir = card.parents[1]
        self.mic = card / 'status'
        self.mic.write_text('state: RUNNING\n')
        self.active = {'imom-server.service', 'alsa-state.service'}
        if pulse:
            self.active.update(('pulseaudio.socket', 'pulseaudio.service'))
        self.calls = []
        self.fail = None
        self.set_module(module)

    def set_module(self, on):
        (self.proc / 'modules').write_text('snd_bcm2835 24576 0\n' if on else 'snd_usb_audio 1 0\n')

    def __call__(self, args, timeout=15):
        text = ' '.join(args)
        self.calls.append(text)
        if self.fail and self.fail in text:
            return 1, ''
        if 'is-active' in args:
            return (0 if args[-1] in self.active else 3), ''
        if args[0] == 'bluetoothctl':
            return 0, 'Connected: yes\n'
        if args[0] == 'rmmod':
            self.set_module(False)
        if args[0] == 'modprobe':
            self.set_module(True)
        return 0, ''

    def changes(self):
        return [c for c in self.calls if 'is-active' not in c and not c.startswith('bluetoothctl')]


@unittest.skipUnless(os.name == 'posix', 'Pi 전용(POSIX)')
class ManagedHardwareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def make(self, **kw):
        pi = FakePi(self.tmp, **kw)
        return pi, audio_pwm.Manager(run=pi, proc=str(pi.proc), state_dir=self.tmp,
                                     pwm_reset='pwm-reset')

    def test_prepare_then_restore_in_verified_order(self):
        pi, m = self.make()
        m.prepare()
        self.assertFalse(m.module_loaded())
        steps = pi.changes()
        self.assertIn('stop pulseaudio.socket', steps[0])
        self.assertEqual(steps[1:], ['systemctl stop alsa-state.service',
                                     'rmmod snd_bcm2835', 'pwm-reset'])
        pi.calls = []
        m.restore()
        steps = pi.changes()
        self.assertEqual(steps[:3], ['pwm-reset', 'modprobe snd_bcm2835',
                                     'systemctl start alsa-state.service'])
        self.assertIn('start pulseaudio.socket', steps[3])
        self.assertIn('start pulseaudio.service', steps[4])
        self.assertTrue(m.module_loaded())
        self.assertFalse(os.path.exists(m.state_path))
        self.assertFalse([c for c in steps if 'imom' in c or ' -f' in c])

    def test_module_absent_is_never_loaded(self):
        pi, m = self.make(module=False)
        m.prepare()
        m.restore()
        self.assertFalse([c for c in pi.calls if c.startswith(('rmmod', 'modprobe'))])

    def test_failures_restore_original_state(self):
        for bad in ('stop alsa-state', 'rmmod', 'pwm-reset'):
            with self.subTest(bad=bad):
                shutil.rmtree(os.path.join(self.tmp, 'proc'), ignore_errors=True)
                pi, m = self.make()
                pi.fail = bad
                with self.assertLogs('pi_led.audio'):
                    with self.assertRaises(audio_pwm.AudioError):
                        m.prepare()
                self.assertTrue(m.module_loaded())
                self.assertIn('systemctl start alsa-state.service', pi.calls)
                pi.fail = None
                m.restore()
                self.assertFalse(os.path.exists(m.state_path))

    def test_repeat_keeps_first_record_and_health_loss_is_reported(self):
        pi, m = self.make()
        m.prepare()
        m.prepare()
        pi.mic.write_text('closed\n')
        with self.assertRaises(audio_pwm.AudioError):
            m.verify()
        with self.assertRaises(audio_pwm.AudioError):
            m.restore()                      # 복구는 시도하고 기록은 남긴다
        self.assertTrue(m.module_loaded())
        pi.mic.write_text('state: RUNNING\n')
        m.restore()
        self.assertFalse(os.path.exists(m.state_path))

    def test_usb_card_renumbering_is_detected(self):
        pi, m = self.make()
        m.prepare()
        pi.card_dir.rename(pi.card_dir.with_name('card0'))
        for check in (m.verify, m.restore):
            with self.assertRaisesRegex(audio_pwm.AudioError, 'Set'):
                check()
        self.assertTrue(os.path.exists(m.state_path))

    def test_refuses_while_onboard_audio_is_playing(self):
        pi, m = self.make()
        play = pi.proc / 'asound' / 'card1' / 'pcm0p' / 'sub0'
        play.mkdir(parents=True)
        (play / 'status').write_text('state: RUNNING\n')
        (play.parents[1] / 'id').write_text('Headphones\n')
        with self.assertRaises(audio_pwm.AudioError):
            m.prepare()
        self.assertEqual(pi.changes(), [])


@unittest.skipUnless(os.name == 'posix' and shutil.which('g++'), 'needs POSIX and g++')
class PwmResetTest(unittest.TestCase):
    def test_registers_on_fake_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary, mem = os.path.join(tmp, 'reset'), os.path.join(tmp, 'mem')
            subprocess.run(['g++', '-std=c++11', '-Wall', '-Wextra', '-Werror',
                            str(ROOT / 'native' / 'pwm_reset.cc'), '-o', binary], check=True)
            with open(mem, 'wb') as f:
                f.truncate(0x20D000)
                f.seek(0x20C000)
                f.write(struct.pack('<5I', 0x31, 0x234, 0x8000070E, 0, 8))
                f.seek(0x1010A0)
                f.write(struct.pack('<I', 0x96))
            subprocess.run([binary, '--mem', mem], check=True)
            with open(mem, 'rb') as f:
                f.seek(0x20C000)
                ctl, _, dmac, _, rng = struct.unpack('<5I', f.read(20))
                f.seek(0x1010A0)
                clock = struct.unpack('<I', f.read(4))[0]
            self.assertEqual((ctl, dmac, rng, clock), (0, 0, 0x20, 0x5A000000))


@unittest.skipUnless(os.name == 'posix', 'posix only')
class BootWaitTest(unittest.TestCase):
    class Fake:
        """10초마다 (마이크 카드 번호, imom 동작) 이 바뀌는 가짜 파이."""

        def __init__(self, seq):
            self.seq, self.now = seq, 0.0

        def state(self):
            return self.seq[min(int(self.now // 10), len(self.seq) - 1)]

        def cards(self):
            return {'Set': self.state()[0]}

        def run(self, args):
            return (0 if self.state()[1] else 3), ''

        def sleep(self, seconds):
            self.now += seconds

    def check(self, seq):
        fake = self.Fake(seq)
        ok = boot_wait.wait(fake, clock=lambda: fake.now, sleep=fake.sleep, timeout_s=100)
        return ok, fake.now

    def test_waits_until_mic_is_card_2_and_imom_stays_up(self):
        ok, at = self.check([(None, False), (2, False), (2, True), (2, False), (2, True)])
        self.assertTrue(ok)
        self.assertEqual(at, 60)          # 40초부터 20초 동안 유지

    def test_wrong_card_number_never_starts(self):
        with self.assertLogs('pi_led.boot', 'ERROR'):
            self.assertFalse(self.check([(0, True)])[0])


class StartDaemonTest(unittest.TestCase):
    def test_brightness_comes_from_config(self):
        from pi_led.system import start_daemon
        argv = start_daemon.command({'hub75': {'brightness_percent': 45}}, ['--group', 'pi'])
        self.assertEqual(argv[1:], ['--brightness', '45', '--group', 'pi'])
