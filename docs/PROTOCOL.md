# 프로토콜과 파일 형식

## 1. 프레임 전송 v1 (렌더러 → 데몬)

Unix domain stream socket `/run/pi-led/frame.sock` (0660, 그룹 pi). 단방향.

| 오프셋 | 크기 | 필드 | 값 |
|---|---|---|---|
| 0 | 4 | magic | `PLED` |
| 4 | 1 | version | 1 |
| 5 | 1 | pixel format | 0 = RGB888 |
| 6 | 2 | flags | 0 |
| 8 | 2 | width | 데몬 설정과 같아야 함 |
| 10 | 2 | height | 〃 |
| 12 | 4 | sequence | 증가, 2^32 순환 |
| 16 | 4 | length | width×height×3 |
| 20 | length | payload | 행 우선 RGB |

network byte order. 압축·공유 메모리 없음(60 FPS에서 약 370KB/s).

- 부분 읽기·쓰기를 누적한다. 헤더가 틀리면 연결을 끊는다.
- 데몬은 읽은 것 중 최신 프레임만 출력한다. 새 연결이 이전 연결을 대체한다. 2초(`--timeout-ms`) 입력이 없으면 소등.
- 클라이언트는 비차단: 전송 중 1 + 대기 1. 대기 프레임은 최신으로 교체, 1초 간격 재연결.
- sequence는 진단용(stream이라 순서 보장).
- 메트릭: received/presented/rejected/timeouts를 60초마다와 종료 시 journal에 기록.

## 2. 클립 `.anim`

| 크기 | 필드 |
|---|---|
| 5 | `ANIM1` |
| 2, 2 | width, height |
| 2 | 프레임 간격 ms |
| 2 | 프레임 수 N |
| N × w×h×3 | RGB 프레임 |

big-endian. 길이가 정확히 맞아야 읽는다. 쓰기는 임시 파일 후 교체.

## 3. 글꼴 `.pfnt`

`PFNT1`, ascent(u8), 글자 수(u32), 이어서 글자마다 코드포인트(u32), advance(u8), w(u8), h(u8), xoff(i8), top(i8), 행 비트 h×u16. w ≤ 16.

## 4. 로컬 제어 파일 (`local/`, git 제외)

| 파일 | 내용 | 쓰는 쪽 |
|---|---|---|
| say.json | `{"text","color":[r,g,b],"until":epoch,"id":epoch}` 있으면 장면 대신 표시 | `project.py say` |
| messages.txt | 한 줄 한 문구 | 사람 |
| news.json | 가져온 기사 `[출처, epoch, 제목]` 최대 60건(12시간 이내) | Engine |
| state.json | `{"id": 현재 slot id}` 재시작 시 이어 재생 | Engine |
| weather.json | `{"name","latitude","longitude"}` config 덮어쓰기 | 사람 |
| remote.json | SSH 접속(README) | 개발 PC |

## 5. 콘텐츠 파일

catalog.json, events.json, sidecar 형식은 [CONTENT](CONTENT.md).

## 6. 시뮬레이터 HTTP (127.0.0.1)

`GET /frame?after=N` → RGB 본문 + `X-State` JSON(새 프레임까지 최대 0.5초 대기). `POST /control?cmd=next|prev|pause|restart|select&value=` 는 `X-Pi-Led: 1` 헤더 필요.

## 7. 외부

Open-Meteo `v1/forecast?current=temperature_2m,relative_humidity_2m,weather_code`(5분), 언론사 RSS(10분, 제목만, DOCTYPE/ENTITY 거부, 1MB 상한, pubDate 12시간 이내만, 최신순), Noto Animated Emoji(하루 1회).

## 실내 센서 (블루투스 SPP, 받기 전용)

Arduino-DUE 저장소의 센서 보드(HC-06 계열, RFCOMM 채널 1, 9600 8N1)가 보내는 ASCII 줄을 받는다. 원 규격은 그 저장소의 `docs/PROTOCOL.md`.

- 사용: `T=24.4 C  RH=42.7 %  PIR=0` (2초마다). `SENSOR ERROR ...` 는 값을 버린다. 그 밖의 줄(움직임 이벤트, 잘린 첫 줄)은 지금은 무시한다.
- 30초 넘게 새 값이 없으면 화면을 건너뛴다. 끊기면 15초부터 최대 300초 간격으로 다시 연결한다.
- 모듈은 한 번에 한 기기만 연결된다. 다른 수신 프로그램과 동시에 쓸 수 없다.
