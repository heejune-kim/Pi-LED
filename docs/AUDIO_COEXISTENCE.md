# imom 오디오와 LED 공존

## 배경

하드웨어 PWM(덜 깜빡임)은 snd_bcm2835와 함께 쓸 수 없다. imom은 USB 마이크(card 2)와 블루투스 스피커(bluealsa)만 쓰고 bcm 카드는 열지 않는다.

## 모드

| 모드 | 동작 |
|---|---|
| managed-hardware (기본) | 데몬 시작 때 모듈을 내리고 PWM 초기화, 종료 때 원복 |
| hardware | 모듈이 원래 없는 환경. 모듈·서비스를 건드리지 않음 |
| software | `--led-no-hardware-pulse` 상당. 모듈 변경 없음. 명시적 대체 모드 |

## managed-hardware 절차 (`pi_led/system/audio_pwm.py`, root)

prepare: bcm 장치 재생 중이면 중단 → 모듈·pulseaudio·alsa-state·imom/마이크/BT·카드 번호 기록 → pi의 pulseaudio(socket, service)와 alsa-state 정지 → `rmmod snd_bcm2835`(강제 없음) → pwm-reset → 상태·카드 번호 확인. 실패하면 restore.
데몬: 시작 시 빈 프레임 갱신이 10초 안에 끝나야 한다. 멈추면 종료한다.
verify(ExecStartPost): 마이크·BT·imom·카드 번호 확인.
restore(ExecStopPost, 비정상 종료 포함): 원래 적재돼 있었을 때만 pwm-reset → `modprobe` → alsa-state·pulseaudio(socket, 원래 떠 있었으면 service도) 복구 → 확인. 실패하면 `/run/pi-led/audio-state.json`을 남기며 다시 실행할 수 있다.

렌더러 재시작이나 장면 변경은 이 절차를 반복하지 않는다. imom 서비스는 건드리지 않는다.

**모듈은 LED가 켜진 동안 내려간 상태를 유지한다.** 검증된 기록(imom CHG-061)이 LED 종료 후 modprobe였기 때문이다. PWM 사용 중 재적재는 검증된 적이 없어 구현하지 않았다. 켜진 동안 HDMI·3.5mm 소리는 없다.

## imom의 카드 번호 의존

`~/.asoundrc`(card 2), `imom.conf`(IMOM_MIXER_CARD=2). 런타임 rmmod에서는 USB가 2번을 유지하고 modprobe 후 0·1·2가 복구됐다(CHG-061 시험). 영구 비활성화 후 재부팅은 번호가 바뀔 수 있어 하지 않는다.

**남은 위험:** 모듈이 내려간 동안 USB 오디오가 다시 열거되면(분리·재연결, USB 리셋) 빈 0번을 받을 수 있다. 번호 고정(`snd_usb_audio index=2`)은 범위 밖이다. helper는 verify/restore 시점에 이를 감지해 실패로 보고할 뿐 고치지 못하고, 실행 중 상시 감시는 없다.

## 검증 범위

CHG-061: 해제·복구 10회 이상(짧은 시간)에서 마이크·BT 유지, HW PWM 약 220~227Hz, 마지막에는 PWM 초기화가 있어야 화면이 나왔다. 이 저장소의 helper와 pwm-reset은 2026-12-25 실기 1회(약 60초)에서 동작했고 imom·카드 번호가 유지됐다. 이후 고친 pulseaudio.service 복구는 mock만 통과했다. CHG-061의 초기화 스크립트는 남아 있지 않아 `native/pwm_reset.cc`를 기록된 값으로 새로 작성했다(실기 1회 확인).

미검증: 재부팅 직후 초기화, 장시간 동시 실행, 고부하 시 XRUN, BT 재연결, 발열, blacklist·재부팅 관련 전부.

## pulseaudio 제거 검토 (2026-12-25 읽기 전용, 미적용)

- pi의 pulseaudio는 데스크톱 자동 시작(/etc/xdg/autostart/pulseaudio.desktop)으로 뜬다. 조회 시 연결은 로그인 세션 항목과 조회 명령뿐, 재생 스트림 0.
- sink는 bcm2835 HDMI·3.5mm뿐(SUSPENDED), bluetooth 모듈 미적재. ~/.asoundrc와 imom 소스·설정에서 pulse 사용을 찾지 못했다. 블루투스는 bluealsa.
- 판단: 제거해도 imom 입출력에는 영향이 없을 것으로 본다(실사용 확인 전 추정). 잃는 것은 데스크톱의 pulse 경유 HDMI·3.5mm 소리와 볼륨 조절.
- 이득: helper 단계 감소와 상시 점유 해제. alsa-state 정지는 여전히 필요하다.
- 적용한다면 pi 사용자 범위에서 socket·service mask와 autospawn=no(되돌릴 수 있음, 재부팅 불필요). 패키지는 지우지 않는다. 사용자 승인 필요.
