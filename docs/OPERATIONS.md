# Pi 운영과 배포

## 접속과 점검

local/remote.json을 만든 뒤(README) `python3 tools/project.py probe`. sudo 없이 읽기만 한다. 파이는 무선 경로로만 접속하므로 네트워크 구성을 바꾸지 않는다.

## 실기 시험 절차 (2026-12-25 1회 실행, 요청받았을 때만)

사전 확인: 패널 5V 전원 정격과 배선, imom 상태, 다른 LED 프로세스 없음, 소리 재생 없음.

파이의 새 디렉터리(예: ~/Private/led-service)에 소스를 복사하고 빌드한다. 라이브러리 저장소는 수정하지 않는다.

    LIB=$HOME/Private/rpi-rgb-led-matrix
    mkdir -p build
    g++ -std=c++11 -O2 -DPI_LED_HUB75 -I$LIB/include native/led_daemon.cc $LIB/lib/librgbmatrix.a -lrt -lm -lpthread -o build/pi-led-daemon
    g++ -std=c++11 -O2 native/pwm_reset.cc -o build/pwm-reset
    python3 tools/project.py test
    python3 tools/project.py benchmark

root가 실행하는 파일은 pi가 수정할 수 없는 곳에 둔다.

    sudo install -d /opt/pi-led/bin
    sudo cp -r pi_led /opt/pi-led/
    sudo install -m 755 build/pi-led-daemon build/pwm-reset /opt/pi-led/bin/

첫 시험은 서비스 등록 없이 `systemd-run`이나 unit을 /run/systemd/system에 두고 짧게 실행한다(deploy/pi-led-daemon.service). 그 다음 일반 사용자로:

    python3 tools/project.py run --socket /run/pi-led/frame.sock --scene calibration

확인: 색 순서·네 모서리·행 중복, 마이크 RUNNING, BT 연결, 카드 번호, journal의 갱신·오류. 종료는 `systemctl stop pi-led-daemon`이며 ExecStopPost가 원복한다.

## 상시 재생과 부팅 자동 시작

unit 은 `/etc/systemd/system` 에 설치하고 타이머 두 개만 enable 한다.

    cd ~/Private/led-service/deploy
    sudo install -m 644 pi-led-daemon.service pi-led-renderer.service pi-led-boot.timer pi-led-content.service pi-led-content.timer /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl enable pi-led-boot.timer pi-led-content.timer

    sudo systemctl start pi-led-renderer      # 지금 켜기(데몬도 함께). 대기 단계 때문에 20초쯤 걸린다
    sudo systemctl stop pi-led-daemon         # 끄기: 오디오 원복. 다음 부팅에는 다시 켜진다
    sudo systemctl disable pi-led-boot.timer  # 부팅 자동 시작 해제

부팅 90초 뒤 타이머가 렌더러를 시작한다. 데몬은 `pi_led.system.boot_wait` 로 USB 마이크(`Set`)가 card 2 이고 imom-server 가 동작하는 상태가 20초 유지되기를 기다린 뒤에만 내장 사운드 모듈을 내린다. 10분 안에 맞지 않으면 LED 를 켜지 않는다(`journalctl -u pi-led-daemon`). 마이크를 다른 장치로 바꾸면 daemon unit 에 `--mic`, `--card` 를 지정한다.

점등 중에 USB 마이크를 뽑았다 꽂으면 비어 있는 0번을 받을 수 있다. 마이크를 만질 때는 먼저 LED 를 끈다.

영상·행사·문구는 `/opt/pi-led/content`, `local`의 파일만 바꾸면 된다(재시작 없음, CONTENT.md). 코드를 바꿨으면 pi_led, tools, config, content를 복사하고 `sudo systemctl restart pi-led-renderer`. 데몬과 오디오 모듈은 건드리지 않는다. content와 local은 pi 소유, 나머지는 root 소유로 둔다.

## 문제 시

- 원복만 다시: `cd /opt/pi-led && sudo python3 -m pi_led.system.audio_pwm restore` (데몬이 멈춘 상태에서).
- HW PWM이 멈추면 데몬은 INT·TERM에 반응하지 않을 수 있다. 감시 타이머가 종료시키며, 남으면 systemd가 KILL 한다. 시작한 프로세스만 종료한다.
- software로 대체: unit의 ExecStartPre/Post, ExecStopPost를 빼고 `--pwm-mode software`.

## 배포 명령 (설계, 미구현)

- package: 테스트를 통과한 Git 커밋에서 허용 목록만 묶고 SHA-256 기록.
- stage: releases/<commit>에 올리고 해시 확인, Pi에서 빌드와 GPIO 없는 자체 테스트.
- activate: current 링크를 원자 교체하고 확인, 실패 시 직전 버전 복원.
- rollback: 검증된 이전 버전으로 복원. 설정·캐시는 releases 밖. 로그에 비밀값 금지.

## 무엇이 재생됐는지 확인

    sudo journalctl -u pi-led-renderer -o short --since "1 hour ago" | grep "play "

## 설정 바꾸기 (pi-led 명령)

`sudo` 로 `/opt` 를 고칠 필요가 없다. 설정은 `/opt/pi-led/local/.env`(pi 소유, Git 제외)이며 `~/pi-led.env` 로도 열 수 있다. 이 값이 `config/example.json` 보다 우선한다.

    pi-led                     # 상태와 현재 설정
    pi-led brightness 40       # 바꾸고 바로 적용(20~30초 꺼졌다 켜짐)
    pi-led set CLOCK_EVERY 5   # CLOCK_SECONDS, WEATHER_SECONDS, NEWS_EVERY, NEWS_FONT(7/9/11)
    pi-led edit                # 파일을 직접 고치기
    pi-led off / pi-led on
    pi-led log                 # 최근에 나온 애니

명령 설치(한 번):

    sudo ln -sfn /opt/pi-led/tools/led.py /usr/local/bin/pi-led
    ln -sfn /opt/pi-led/local/.env ~/pi-led.env

## 실내 센서 화면

페어링(`bluetoothctl`)한 뒤 `/opt/pi-led/local/indoor.json` 에 주소를 적고 렌더러를 다시 켠다. 파일이 없으면 기능이 꺼진다.

    {"address": "<MAC>", "channel": 1}

## 문구 API

설치·토큰·끄기는 [API.md](API.md) 7절.
