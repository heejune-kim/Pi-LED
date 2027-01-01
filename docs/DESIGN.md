# 설계

## 프로세스

| 프로세스 | 사용자 | 코드 | 수명 |
|---|---|---|---|
| pi-led-daemon | root → daemon | native/led_daemon.cc | 상시. 패널 독점 |
| pi-led-renderer | pi | `tools/project.py run` | 상시. 따로 재시작 가능 |
| pi-led-content (timer) | pi, nice 19 | tools/media/fetch_media.py | 하루 1회 실행 후 종료 |
| audio_pwm prepare/verify/restore | root | pi_led/system/audio_pwm.py | 데몬 시작·종료 때만 |

## 데이터 흐름

    content/ ─ Library ─ arrange ─ program.build ─▶ Scheduler ─▶ Scene.render ─▶ Frame
    Poller(날씨, 뉴스) ─────────────────────────▶ snapshot / news 항목        │
    local/{say.json, messages.txt} ─────────────▶ Engine                       ▼
                                   FrameClient ─Unix socket─▶ 데몬 ─▶ HUB75 (또는 브라우저)

## 모듈

| 계층 | 모듈 | 책임 | 의존 |
|---|---|---|---|
| 그리기 | frame, color, font, kfont, sprite, text, fit, accel | 프레임버퍼, 글꼴, 점·스프라이트 | 표준 라이브러리, 선택적 NumPy |
| 장면 | scenes/ | Frame 채우기. REGISTRY에 등록 | 그리기 |
| 콘텐츠 | content, program | 파일 읽기, 행사 판정, 순서·삽입 규칙 | 장면, scheduler |
| 재생 | scheduler | Slot 순회, 지연 생성, 전환, 오류 격리 | scenes.create |
| 수집 | polling, weather, news | 주기 수집, 캐시, 만료, 백오프 | 표준 라이브러리 |
| 실행 | sim/server(Engine), runner, protocol, config | 루프, 핫 리로드, 입출력 | 위 전부 |
| 출력 | native/, audio_pwm | 패널, PWM, 오디오 모듈 | librgbmatrix |
| 도구 | tools/ | CLI, 글꼴 변환, 영상 수집 | Pillow(수집만) |

의존은 위에서 아래 한 방향이다. 장면은 파일·네트워크·GPIO를 모른다(자료 읽기는 생성 시점에만).

## 적용한 패턴

| 패턴 | 위치 | 효과 |
|---|---|---|
| Registry + Factory | `scenes.REGISTRY`, `scenes.create`, `media:` | 장면 추가가 등록 한 줄 |
| Template Method | `Scene.render`, `SteppedScene.step`, `Poller.fetch_value` | 공통 동작(재현성, 백오프)을 한 곳에 |
| Repository | `content.Library` | 파일 형식을 재생기에서 분리, 실패 시 이전 상태 유지 |
| Builder | `program.build` | 시계·날씨·뉴스 삽입 규칙 분리 |
| Lazy Proxy | `scheduler.Slot.make` | 선택될 때만 생성, 실패 항목 건너뜀 |
| Strategy | `content.arrange`, 데몬 Output(mock/HUB75) | 순서·출력 방식 교체 지점 |

## 핵심 계약

- Frame: RGB888, 왼쪽 위 원점, 행 우선, width×height×3.
- `Scene(width, height, seed, **params)`, `render(frame, elapsed_ms, snapshot)`. `seconds`를 설정하면 항목 시간을 덮어쓴다(뉴스). SteppedScene은 60Hz 고정 스텝이라 FPS와 무관하게 같은 결과.
- `Slot(id, seconds, make)`: id로 위치를 기억한다. `make()`가 None이거나 예외면 건너뛴다. 모두 실패하면 검은 화면.
- snapshot: `now`(KST), `data['weather']`, `data['messages']`.

## 예외 처리

| 상황 | 동작 |
|---|---|
| 깨진 클립·장면 오류 | 기록 후 다음 항목 |
| 잘못된 항목·행사·sidecar | 그 항목만 버림 |
| catalog/events 문법 오류 | 이전 목록 유지 |
| 날씨·뉴스 실패 | 마지막 값 유지, 30초부터 백오프. 만료 후 날씨는 "연결 대기", 뉴스는 생략 |
| 렌더러 종료 | 데몬 2초 후 소등, 렌더러 unit 재시작 |
| 데몬·PWM 멈춤 | 감시 타이머로 종료, ExecStopPost가 오디오 원복 |

## 동시성

Engine 렌더 루프 1개, 수집 스레드는 공급자마다 1개(캐시 튜플 교체만 공유), 시뮬레이터 HTTP 스레드는 Engine lock 사용. 콘텐츠 확인은 10초마다 렌더 루프에서 stat만 하고, 바뀌었을 때만 다시 읽는다.

## 부드러움

프레임 주기 단위 시간 양자화, 서브픽셀 점(`splat`), 400ms 전환 페이드, 60 FPS. 파이에서 p95 16.7ms를 넘는 장면은 점을 모아 NumPy로 찍거나 fps를 낮춘다.

## 화면 맞춤

`fit.py`가 실제 켜진 픽셀의 위아래 여백을 보고 가운데에 놓는다. 영역보다 크면 줄 단위로 줄인다(글자는 그 전에 9px까지 작게 하거나 스크롤하므로 보통 해당 없음). 영상 클립은 모든 프레임의 합집합으로 한 번만 이동해 움직임이 흔들리지 않으며, 두 그림 묶음은 좌우를 따로 맞춘다.

## 확장

- 영상·행사·문구: 코드 없이 파일([CONTENT](CONTENT.md)).
- 새 장면: scenes/에 클래스 → REGISTRY → catalog.json → golden 사례.
- 새 공급자: `Poller` 상속 → Engine에서 생성 → snapshot.data 또는 program.build.

## 디렉터리 계층

```
pi_led/            런타임(파이에서 실행)
  config.py timeutil.py
  gfx/             프레임·색·글꼴·글자 배치·맞춤 (fonts/ 포함)
  info/            날씨·뉴스 수집
  playback/        콘텐츠·편성·스케줄러
  scenes/          장면
  output/          데몬 통신·실행·오프라인
  system/          오디오·부팅·원격
  sim/             엔진과 브라우저 미리보기
native/            C++ 출력 데몬
tools/             project.py(진입점), media/(영상 만들기·정리), build/(글꼴)
content/           재생 자료(CONTENT.md)
deploy/ config/ docs/ tests/
```

## 날씨 화면

시계 다음에 4~6장, 한 장당 같은 시간(`interlude` 의 weather `seconds`, 기본 12초. `pi-led set WEATHER_SECONDS 10`).

| 순서 | 내용 | 모듈 |
|---|---|---|
| 1 지금 | 지역·날씨, 기온, 체감. 배경은 낮(해)·일출/일몰 무렵(노을)·밤(달·별), 구름·비·눈 | scenes/weather.py, sky.py |
| 2 눈비 | 24시간 안의 첫 비·눈, 없으면 안심 문구 | scenes/forecast.py |
| 3 습도 | 습도와 느낌(건조·쾌적·습함) |
| 4 기온 | 24시간 기온 그래프 |
| 5~6 안내 | 알릴 것이 있을 때만, 중요한 순으로 최대 두 장 | scenes/weather_pages.py, info/outlook.py |

- 기온 대상: 0~11시에는 오늘, 정오부터는 내일. 날짜는 선이 비어 있는 위 모서리, 최고·최저 값은 그 점 위·아래의 3x5 숫자.
- 그래프: 세로축은 그날 범위(최소 10℃ 폭), 선 색이 절대 온도, 0℃ 점선은 범위에 걸칠 때만, 6·12·18시 눈금, 오늘은 현재 위치(흰 점)와 지난 시간 어둡게, 비·눈 시간은 25행에 파랑·흰 줄.
- 0℃ 중심 고정 축을 쓰지 않는 이유: 14줄 높이에서 하루 변화가 2~4줄로 눌려 안 보인다(DECISIONS).
- 안내 기준(기상특보가 아닌 간단한 규칙): 한파 ≤-12℃, 추위 ≤-5℃, 폭염 체감 ≥33℃, 더위 체감 ≥31℃, 일교차 ≥10℃, 건조 습도 ≤30%, 비·눈 예보. 우선순위 순으로 최대 두 개. 해당이 없으면 안내 장을 건너뛴다.
- 가독성: 글자 둘레 1px 은 검게, 그 바깥 1px 은 배경을 절반으로 낮춘다(테스트로 고정).
- 자료: Open-Meteo current(기온·체감·습도·코드), hourly, daily(일출·일몰). 5분 갱신, 1시간 지나면 버림.
- 움직임: 1장은 해·별·구름·비·눈, 3장은 내용별 입자(눈·비·아지랑이·물방울·낙엽). 배경은 어둡게 유지한다.

## 실내 화면

`info/indoor.py`(수신 스레드) → `scenes/indoor.py`. 날씨 묶음 뒤에 한 장, 같은 표시 시간. 움직임 값은 `GET /v1/indoor` 로만 준다. "최근 감지" 화면(`scenes/motion.py`)은 `indoor.json` 에 `"show_motion": true` 일 때만 나온다. 마지막 시각 하나만 `local/motion.json` 에 둔다.

## 문구 API

`api/server.py`(HTTP, 스레드) → `api/store.py`(검사·`local/board.json`) ← `api/board.py`(일정) → `scenes/board.py`(표시).
렌더러 프로세스 안에서 돌며 `local/api.json` 이 있을 때만 켠다. 엔진은 애니메이션(id 에 `@` 가 없는 항목)이 끝나면 `Board.animation_done()` 을 부르고, 문구가 나오는 동안 재생 목록을 멈춘다. 명세는 [API.md](API.md).

### 기존 재생에 영향이 없게 하는 장치

- HTTP 는 별도 스레드, 동시 접속 8개까지. 렌더 스레드는 잠금 없이 불변 목록(`Store.view`)만 읽는다. 파일 저장·클립 검색은 API 스레드에서만 한다.
- 문구가 없으면 프레임이 기능을 끈 것과 같다(테스트로 고정). 문구 쪽 예외는 그 기능만 끄고 재생은 계속한다.
- 문구 화면은 줄 단위 점 묶음을 붙여 넣어 준비·프레임 시간을 줄였다.

## 공통 틀 (새 기능을 넣을 때)

| 틀 | 위치 | 하위 클래스 |
|---|---|---|
| `InfoPage`(지우고 `draw()`, 머리줄) | scenes/page.py | Forecast, Indoor, Motion, WeatherPage → Humidity·Outlook·Advice |
| `Feed`(데몬 스레드 `run()`) | info/polling.py | Poller → 날씨·뉴스, indoor.Provider |
| `_optional_slot`(보여줄 것이 있을 때만) | playback/program.py | 눈비·덧붙임·실내·감지·뉴스 |

새 정보 화면은 `InfoPage` 를 상속하고 `scenes.REGISTRY` 에 등록한 뒤 slot 하나를 더한다. 파일 저장은 `fsutil.write_atomic`, 세로 스크롤 계산은 `gfx.text.scroll_offset`.

미리보기(`api/preview.py`)는 표시와 같은 `board.build_scene` 을 쓰고, 렌더링에 영향이 적게 nice 19·코어 하나의 자식 프로세스에서 한 번에 하나만 만든다.
