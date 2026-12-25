# HUB75 서비스 공통 작업 지침

Raspberry Pi에서 네트워크 없이도 애니메이션을 재생하고, 사용 가능한 정보를 순환 표시하는 서비스다. 답변과 운영 문서는 한국어로 작성한다. 모든 코딩 에이전트의 공통 지침은 이 파일이며, 에이전트별 파일은 이 파일을 참조만 한다.

## 작업 시작

1. 현재 디렉터리와 git status를 확인하고 기존 변경을 보존한다. README.md, docs/STATUS.md, docs/DESIGN.md, docs/OPERATIONS.md를 읽는다. 파이를 다루면 docs/TARGET_ENVIRONMENT.md, docs/AUDIO_COEXISTENCE.md, docs/HARDWARE.md도 읽는다.
2. 이번 요청이 우선한다. 새 세션이라는 이유로 초기화, 재설치, 재배포하지 않는다.
3. 개발 호스트와 표시 장치를 구분한다. 파이 접근 없이도 로컬 구현과 테스트를 진행하고 실기 검증은 미확인으로 기록한다.
4. 지식은 저장소에 남긴다. 특정 에이전트의 메모리, 플러그인, 셸 별칭에 의존하지 않는다.

## 구현 규칙

- Windows, WSL, Linux에서 프로젝트 루트의 tools/project.py를 쓴다. 경로는 pathlib, 외부 실행은 인자 배열과 명시적 cwd. UTF-8, LF.
- 파이에서 도는 코드(`pi_led/`)는 Python 3.7 호환, 표준 라이브러리 중심이다. NumPy는 선택이며 1.16.2 API만 쓰고 순수 Python 경로와 결과가 같아야 한다. match/case, walrus, 최신 타입 문법을 쓰지 않는다. 개발 도구 의존성은 런타임과 분리한다.
- 문법 검사만으로 3.7 호환을 주장하지 않는다. 확인한 인터프리터를 STATUS에 적는다.
- 개발 PC에서는 GPIO, sudo, 네트워크, 비밀값 없이 미리보기와 테스트가 가능해야 한다.
- 렌더링과 정보 수집은 일반 사용자 권한이다. GPIO와 모듈 작업만 권한을 쓴다. 한 패널에 출력 프로세스는 하나다.
- 영상·행사·문구는 코드가 아니라 `content/` 파일로 추가한다(docs/CONTENT.md). 구조·계약은 docs/DESIGN.md, 형식은 docs/PROTOCOL.md를 따르고 바꾸면 함께 갱신한다.
- 새 장면은 모듈 추가와 등록으로 구현한다. 기존 장면의 동작을 바꾸면 golden 갱신 이유를 남긴다.
- 무관한 리팩터링, 시스템·OS·Python 업그레이드, 원격 push는 범위에 넣지 않는다. 기존 rpi-rgb-led-matrix 저장소는 수정하지 않는다.
- 대상 주소, HostKeyAlias 실값, 키, 토큰, 실측 로그, 개인 알림 내용은 커밋하지 않는다. 접속 설정은 local/remote.json(git 제외)에 둔다.

## imom 보호 (파이는 imom과 공유한다)

- ALSA 카드 번호가 바뀌면 안 된다(USB 마이크 = card 2에 설정이 의존).
- blacklist, dtparam=audio=off, snd_usb_audio index, .asoundrc, imom.conf, isolcpus, 부팅 설정을 바꾸지 않는다. imom 서비스를 재시작하거나 파이를 재부팅하지 않는다.
- LED 출력은 하드웨어 PWM(managed-hardware)이 기본이다. snd_bcm2835 해제·복구는 docs/AUDIO_COEXISTENCE.md의 절차(`pi_led/system/audio_pwm.py`)로만 하고, 강제 제거하지 않는다. software PWM은 명시적 대체 모드다.
- 파이에 대한 업로드, 빌드, 점등, 모듈 변경, 서비스 등록은 해당 단계를 사용자가 요청했을 때만 한다.

## 완료 기준

`python3 tools/project.py test`를 실행하고 명령과 결과를 남긴다. 시뮬레이터 통과, Pi 빌드, 실제 출력, 음성 공존은 각각 별도로 보고한다. 작업이 끝나면 docs/STATUS.md를 갱신하고, 중요한 설계 결정은 docs/DECISIONS.md에 적는다. 인수인계에 대화 전문이나 개인정보를 넣지 않는다.
