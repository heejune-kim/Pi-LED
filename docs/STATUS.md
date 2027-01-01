# 작업 인수인계

- 2027-01-02: 저장 없는 미리보기 `POST /v1/preview` 추가.

- 2027-01-02: 미리보기 응답에 `display`(해상도 밖의 패널 표시 방식) 추가, API.md 2.2절.

- 2027-01-02: `GET /v1/messages/{id}/preview`(JSON 프레임·APNG) 추가. 자식 프로세스(nice 19, 코어 1개)에서 생성.

- 2027-01-02: 게이트웨이의 /api/pi-led/ 는 주석 처리로 닫음(사용자 요청). 외부 404, 내부 127.0.0.1:8065 는 familyhub-api 컨테이너에서 도달 확인.

- 2027-01-01: 패널의 "최근 감지" 화면은 끔(사용자 요청, `show_motion` 으로 켬). 움직임은 API 로만 제공.

## 2027-01-01 API 외부 공개

- 게이트웨이(FAMILY-HUB nginx) routes/pi-led.conf 추가, zz-duckdns.conf 에 include 한 줄(백업 .bak.*). reload 만 했다.
- 검증: 개발 VM 에서 도메인 HTTPS 로 토큰 없음 401, 조회·등록·삭제 200, 기존 경로 응답 코드 변화 없음, 8065 직접 접속 불가.

## 2027-01-01 문구 API, 최근 감지 화면, 공통 틀 정리

- HTTP API(docs/API.md): 문구 등록·수정·삭제(색 태그, 큰 글자 가로·작은 글자 세로, 배경, 시작·종료·반복), `GET /v1/indoor`(온습도·움직임, 값이 없으면 요청 때 센서에서 읽음). 파이는 127.0.0.1 과 Tailscale 주소의 8065, 토큰은 local/api.json.
- "최근 감지" 화면 추가(날짜·시각, 마지막 값 하나만 local/motion.json).
- InfoPage·Feed·_optional_slot 로 공통화. 화면 156장 픽셀이 정리 전후 동일.
- 검증: 개발 VM·파이 3.7.3 테스트 97개, Tailscale 경유 API, 화면 순서, imom PID·마이크·스피커 유지.
- 미확인: 패널 육안, 재부팅 뒤 Tailscale 주소 바인드. 파이 저전압 기록(2026-12-26, 12-28) 원인 미확인, 온도 60℃ 안팎.

## 2026-12-27 실내 온습도 화면

- DUE 센서 보드 값을 블루투스로 받아 "실내" 화면 추가. 주소는 파이 local/indoor.json(git 제외). 움직임 정보 활용은 논의 중. 커밋 전.
- 파이 저전압 기록(2026-12-26 21시대)이 dmesg 에 있음. 원인 미확인.

## 2026-12-26 날씨 화면 개편(파이 반영)

- 체감온도, 낮·노을·밤 배경, 습도·전망·안내를 매번 이어서 표시(4~6장), 장당 7초. 설계는 DESIGN.md "날씨 화면". 시안 local/weather-preview.{png,gif}.
- 최저·최고 표는 24시간 그래프로 교체(최고·최저점에 작은 숫자), 시계·날씨 화면은 장당 12초. 검증: 개발 VM·파이 3.7.3 테스트, 화면 순서는 상태 파일로 확인. 패널 가독성은 미확인.

## 2026-12-26 뉴스 화면

- 고정 빨간 띠를 없애고 출처·시각(9px)이 제목과 함께 스크롤. 본문 기본 9px, `news.font` / `pi-led set NEWS_FONT 7` 로 7px(galmuri7 추가).
- 검증: 개발 VM·파이 3.7.3 에서 66개 통과, 렌더러 재시작. 패널 육안 확인과 7px 가독성은 미확인.

## 2026-12-25 밝기 50%, 사용자 설정과 pi-led 명령

- 밝기 50%(패널 전원 5V 10A). 데몬은 `system/start_daemon.py` 가 설정값으로 실행.
- `/opt/pi-led/local/.env`(`~/pi-led.env`)가 config 보다 우선. 명령 `pi-led`(tools/led.py).
- 검증: 개발 VM·파이 64개 통과, 파이에서 `pi-led` 상태 출력 확인. `pi-led brightness/set/off` 의 실제 재시작 동작은 미확인.

## 2026-12-25 시계·날씨 간격 설정, GitHub 공개

- `config/example.json` 의 `interlude_every`(기본 3). 바꾼 뒤 렌더러 재시작.
- github.com/heejune-kim/Pi-LED(공개)에 커밋·푸시. 영상 클립·local/·접속 정보는 제외. 클립은 tools/media 로 다시 만들며, 포켓몬 도트는 tools/media/fetch_sprites.py, 중복 검사는 find_duplicates.py, 도구 목록은 tools/README.md.

## 2026-12-25 중복 정리와 웹 도트 영상

- 사용자 승인으로 무늬는 형식당 3, 합성은 형식당 8만 남기고 중복 이모지와 함께 휴지통으로(830개, 되살리기 가능). 크리스마스 항목은 12개마다 1개.
- 재생 로그: `play <id>`. 클립 픽셀 비교 결과 완전 동일 파일은 없었음.
- PokeAPI 움직이는 도트 649개(1~649)를 clips/web 에 추가(사용자 지시, 개인용. Git 제외).
- 위키미디어 공용은 요청 제한·도표 위주라 쓰지 않음.

## 2026-12-25 천 개 추가, 비·눈 예보, 디렉터리 재정리

- 클립 1,200개(emoji/generated/user), 추가일은 옆 .json. 정리 `tools/media/manage_clips.py`, 생성 `generate_clips.py`.
- pi_led 를 gfx/info/playback/output/system 으로, tools 를 media/build 로 나눔. 파이 unit 갱신.
- 아이에게 부적절한 그림(1f595, 1f92c, 1fae6, 1fa78, 1f6ac)은 지우고 자동 수집에서 제외. 술 이모지는 남아 있음.
- 시간별 비·눈 안내: 날씨 다음 5초(scenes/forecast.py). 없으면 "눈비 없음" 안심 화면, 예보를 못 받으면 생략. 파이 59개 통과.
- 이전 코드·중복 클립·개발 VM 백업은 사용자 요청으로 삭제.
- 검증: 개발 VM·파이 58개 통과, 교체 후 imom PID 동일·카드 0/1/2 복구 뒤 재점등 정상.
- 미확인: 새 클립 육안 평가, 실제 비·눈 예보 화면(오늘은 소식 없음), 재부팅.
- 알려진 것: 콘텐츠가 바뀔 때 목록을 다시 읽느라 1초쯤 화면이 멈출 수 있음.

## 2026-12-25 부팅 자동 시작 (사용자 요청)

- unit 을 /etc/systemd/system 에 설치, `pi-led-boot.timer`(부팅 90초 뒤)와 `pi-led-content.timer` 만 enable. /run 의 이전 unit 은 제거.
- 데몬 시작 전 `pi_led.boot_wait`: 마이크 card 2 + imom active 가 20초 유지돼야 모듈을 내림(10분 초과 시 켜지 않음).
- 검증: 개발 VM·파이 55개 통과. 파이에서 LED 를 끄고(카드 0·1·2 복구) 타이머로 다시 켜서 wait → prepare → verify ok, imom PID 10244 유지, 마이크 RUNNING, BT 연결.
- **미확인: 실제 재부팅**(파이를 재부팅하지 않음). 다음 재부팅 뒤 `systemctl is-active pi-led-daemon`, `cat /proc/asound/cards`, `journalctl -u pi-led-daemon` 확인.
- 남은 위험: 점등 중 USB 마이크를 뽑았다 꽂으면 0번을 받을 수 있음.
- 아래 절의 "재부팅하면 사라짐/자동 시작 미설정"은 이 작업 전 상태.

## 2026-12-25 직접 추가 스크립트와 클립 150개

- `tools/add_anim.py`: GIF·mp4·webm 주소/파일을 `user-*.anim` 으로 추가(docs/CONTENT.md). 파이에서 mp4(20초)·webm·인터넷 GIF 변환 확인, 읽기 51~68ms.
- 개발 VM에서 Noto 이모지 클립 150개(048~197)를 만들어 파이에 복사. 파이의 클립 199개(78MB), 재생 목록 929칸. 재시작 없이 반영.
- 검증: 개발 VM 53개 통과, 파이 53개 통과. 복사 후 서비스 active, 마이크 RUNNING, BT 연결, card 2 유지, 59.1℃.
- 미확인: 새 클립의 패널 육안 평가.

## 2026-12-25 행사·뉴스 자동화, 화면 잘림 수정

- **파이에서 상시 재생 중.** 중지: `sudo systemctl stop pi-led-daemon`. 영상 자동 추가는 pi-led-content.timer(하루 1회, CPU 40% 제한).
- 콘텐츠: content/ 의 catalog·events(행사 기간), 시계 오전/오후, 긴 문장은 11px → 9px → 스크롤.
- 뉴스: 연합·SBS RSS 10분 주기, 12시간 이내만, 새 기사만 추가(local/news.json), 표시는 반복. 네이버·다음은 robots 정책 때문에 긁지 않음.
- 영상 변환: 파이의 Pillow 5.4(깨짐)와 ffmpeg 4.1 premultiply(검정이 16)를 피해 ffmpeg RGBA + NumPy 합성.
- 화면 맞춤: 글꼴 윗 여백 제거, 켜진 픽셀 기준 상하좌우 정렬(pi_led/fit.py), 클립은 읽을 때 정렬. 이 때문에 글자 장면 golden 갱신.
- 검증: 개발 VM(Python 3.14)과 파이 3.7.3에서 52개 통과. 점등 중 imom active, 마이크 RUNNING, BT 연결, card 2 유지, 58.5℃.
- 미확인: 수정한 배치의 패널 육안 확인, 타이머의 다음 자동 실행, 장시간 발열(변환 중 62.3℃까지 올랐음, 이후 CPU 40% 제한 추가).
- 미적용(승인 필요): 재부팅 후 자동 시작(unit 은 /run 에 있어 재부팅하면 사라짐), pulseaudio 제거.

## 2026-12-25 상시 재생, 한글, 날씨, 영상

- **파이에서 상시 재생 중**(pi-led-daemon, pi-led-renderer). 중지: `sudo systemctl stop pi-led-daemon`. 사용자가 요청할 때까지 유지.
- 장면 추가: fire, matrix, snow, aquarium, balls, chomp, message, weather, media. 클립 48개. 각 항목 앞에 시계 7초·날씨 5초. calibration은 순환에서 제외.
- 한글 API(`pi_led/text.py`, `say`), Galmuri 9·11. 지역 설정은 local/weather.json.
- 검증: 개발 VM과 파이 3.7.3에서 38개 통과, 파이에서 날씨 수신, 마이크 RUNNING·BT 연결·card 2 유지.
- 미확인: 새 장면·클립·한글의 육안 평가, 장시간 안정성·발열(시작 직후 58.5℃, 3B+ 소프트 제한 60℃), imom 음성 실사용.
- pulseaudio 제거는 검토만 했고 적용하지 않음.

## 2026-12-25 장면 최적화와 전체 장면 점등

- 점 찍기를 모아서 처리(`splat_many`, NumPy/순수 Python 동일 결과). 가중치를 표로 바꿔 starfield·fireworks·meteor golden 갱신. benchmark는 설정 FPS(60)로 잰다.
- 파이 3.7.3: 32개 통과. p95: starfield 8.2ms, fireworks 5.1ms, 나머지 7ms 미만(16.7ms 이내).
- 전체 playlist 2회(187초): 11160프레임, 누락·거부 0. 데몬 CPU 약 70%(코어 3), 렌더러 약 20%, 온도 55.8℃ 이하, load 약 1.05.
- imom PID 동일, 마이크 RUNNING, BT 연결, USB card 2 유지, journal 문제 줄 0. 종료 후 카드와 pulseaudio(socket·service) 복구 — 수정한 원복 경로 실기 확인.
- **사용자 확인: 네 모서리와 색 순서가 모두 맞음.**
- 검토 대기: pulseaudio 제거(docs/AUDIO_COEXISTENCE.md). 아직 바꾸지 않음.
- 미확인: 전체 장면의 육안 평가, 점등 중 imom 음성 재생·인식 실사용, 장시간(수 시간) 실행, XRUN, 재부팅 직후 초기화.
- 다음: 상시 운용 범위 결정 → 렌더러 unit, 배포·롤백.

## 2026-12-25 파이 빌드와 첫 점등 (사용자 승인)

- 파이 `~/Private/led-service`에 복사·빌드(Git 저장소 아님), `/opt/pi-led`에 설치. 라이브러리 저장소는 변경 없음.
- 파이 Python 3.7.3 / NumPy 1.16.2: 32개 통과. HUB75 링크 성공(ARMv8 coprocessor 폐기 예정 경고만).
- managed-hardware로 calibration 약 60초: 3600프레임 전송·출력, drop/reject 0. **사용자 육안 확인: 잘 보임.**
- 점등 중·후 imom PID 동일, 마이크 RUNNING, BT 연결, USB card 2 유지. 종료 후 카드 0·1·2 복구, imom journal 오류 0줄. 데몬 CPU 약 68%, 온도 53.7→55.3℃.
- 발견: 원복 때 pulseaudio.service가 안 올라옴 → helper 수정, 파이에 반영, 서비스 수동 시작. 수정된 helper는 mock만 통과했고 실기 원복은 다음 점등에서 확인한다.
- 남은 상태: `sched_rt_runtime_us=990000`, CPU governor `performance`(시험 전 값 미기록, 재부팅 시 기본값). 시험용 런타임 unit은 제거했고 LED는 꺼져 있다.
- 미확인: 색 순서·네 모서리·행 중복의 항목별 확인, 장시간 동시 실행, XRUN, BT 음성 재생 품질, 재부팅 직후 초기화.

## 2026-12-25 Phase 1 구현 + Phase 2 코드(mock)

완료
- 코어, 장면 7종(calibration, rainbow, starfield, plasma, fireworks, clock, meteor), scheduler, 브라우저 시뮬레이터, snapshot, benchmark, probe(local/remote.json).
- 출력 데몬, 프로토콜·클라이언트, `run` 명령, managed-hardware helper, pwm-reset, systemd unit 초안.

검증 (개발 VM, x86_64)
- `python3 tools/project.py test` — Python 3.14.4, NumPy 2.3.5: 32개 통과.
- Docker python:3.7-slim(3.7.17) 최종 코드: NumPy 1.16.2와 NumPy 없음 모두 32개 통과(g++가 없어 C++ 시험 등 5~6개 건너뜀). 3.7.3·ARM은 아님.
- 데몬은 mock 빌드로 통합 시험. HUB75 분기는 파이에서 읽어 온 헤더로 문법 검사만 했다(링크·실행 안 함).
- headless Chromium에서 시뮬레이터 화면 60 FPS, JS 오류 없음.

파이에서 한 일 (읽기·계산만)
- 환경 확인, 라이브러리 헤더 읽기, stdin으로 넣은 짧은 계산 벤치마크(nice 19). 업로드·빌드·GPIO·모듈·서비스 변경 없음.

미확인
- 파이(ARM, 3.7.3)에서 코드 실행·성능, HUB75 링크, 점등, 색·방향, helper와 pwm-reset 실기, imom 공존, 장시간 안정성.
- Windows 네이티브 실행(코드상 고려, 시험 안 함).

다음 명령
- `python3 tools/project.py preview`
- 실기 단계: docs/OPERATIONS.md의 실기 시험 절차.
