# Pi LED

라즈베리 파이에서 동작하는 64x32 HUB75 LED Panel용 Animation Service.

64x32 HUB75 LED 패널용 애니메이션 서비스. 작업 지침은 [AGENTS.md](AGENTS.md).

## 시작

개발 도구는 Python 3.9 이상을 권장한다(`pi_led/`는 3.7 호환). Linux·WSL은 `python3`, Windows는 `py -3`.

    python3 tools/project.py setup                 # local/ 설정 틀 생성(설치 없음)
    python3 tools/project.py check
    python3 tools/project.py test
    python3 tools/project.py preview               # http://127.0.0.1:8064/
    python3 tools/project.py preview --scene plasma --open
    python3 tools/project.py list-scenes
    python3 tools/project.py snapshot --scene plasma --scale 8
    python3 tools/project.py snapshot --scene meteor --frames 60     # 연속 프레임
    python3 tools/project.py benchmark
    python3 tools/project.py say "안녕하세요" --color 하늘   # 실행 중인 전광판에 표시
    python3 tools/project.py probe                 # 파이 읽기 전용 점검

WSL에서는 Windows 브라우저로 같은 주소를 연다. 원격 헤드리스 호스트는 SSH 포트 포워딩(`ssh -L 8064:127.0.0.1:8064 ...`)을 쓴다. NumPy가 있으면 자동으로 쓰며 없어도 동작한다.

Python 3.7 검증 예(Docker):

    docker run --rm -v "$PWD":/app:ro -w /app python:3.7-slim sh -c "pip install numpy==1.16.2 && python tools/project.py test"

## 원격 설정

`config/remote.example.json`을 `local/remote.json`으로 복사해 채운다. 키: `host`(필수, 주소 또는 SSH 별칭), `user`, `port`, `identity_file`, `host_key_alias`(이미 known_hosts에 있는 이름), `connect_timeout`. null은 OpenSSH 기본값을 쓴다. SSH 설정 파일은 바꾸지 않으며 호스트 키 검사는 끄지 않는다.

## 문서

- [CONTENT](docs/CONTENT.md) 영상·행사 추가, 자동화
- [KOREAN_TEXT](docs/KOREAN_TEXT.md) 한글 출력 API
- [DESIGN](docs/DESIGN.md) 구조 · [PROTOCOL](docs/PROTOCOL.md) 프레임 전송 · [DECISIONS](docs/DECISIONS.md) 결정 기록
- [HARDWARE](docs/HARDWARE.md) 배선 · [TARGET_ENVIRONMENT](docs/TARGET_ENVIRONMENT.md) 파이 환경
- [AUDIO_COEXISTENCE](docs/AUDIO_COEXISTENCE.md) imom 공존 · [OPERATIONS](docs/OPERATIONS.md) 운영
- [STATUS](docs/STATUS.md) 현재 상태 · [ROADMAP](docs/ROADMAP.md) 다음 단계

파이에서 밝기·표시 간격은 `pi-led` 명령이나 `local/.env` 로 바꾼다(docs/OPERATIONS.md).
