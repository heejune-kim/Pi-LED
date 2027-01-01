# 문구 API 명세 (v1)

다른 앱·서비스가 전광판(64x32)에 문구를 등록·수정·삭제하는 HTTP API. 구현: `pi_led/api/`, `pi_led/scenes/board.py`.

## 1. 접속과 인증

| 어디서 | 기본 주소(BASE) |
|---|---|
| 외부(**지금은 닫힘**, 7절로 열 수 있음) | `https://<게이트웨이 도메인>:8081/api/pi-led` |
| Tailscale | `http://<파이 tailscale 주소>:8065` |
| 파이 내부 | `http://127.0.0.1:8065` |

아래 경로는 모두 BASE 뒤에 붙인다. 예: `BASE/v1/messages`.

| 항목 | 값 |
|---|---|
| 인증 | 모든 요청에 `Authorization: Bearer <토큰>` |
| 본문 | JSON(UTF-8), `Content-Type: application/json`, 8192바이트 이하 |

- 외부 접속은 파이의 HTTPS 게이트웨이(nginx)를 거친다. 이 경로는 게이트웨이의 Basic 인증 대신 **토큰 하나**로 인증하며, 요청 속도는 외부 IP 당 초당 5건(순간 30건)을 넘으면 429.
- 외부에서는 반드시 `https` 를 쓴다. 8065 는 공유기에서 열지 않는다.
- 토큰은 파이의 `/opt/pi-led/local/api.json`(본인만 읽기)에 있다. 저장소·로그·URL 에 넣지 않고, 앱에는 보안 저장소에 넣는다.
- **토큰을 가진 사람은 문구를 바꾸고, 실내 온습도와 움직임(집에 사람이 있는지)을 볼 수 있다.** 유출되면 새로 만든다(7절).
- `/docs` 같은 문서·탐색 페이지는 없다. 이 파일이 명세다. 브라우저용 CORS 도 없다(서버·앱에서 호출).

## 2. 끝점

| 메서드와 경로 | 동작 | 성공 |
|---|---|---|
| `GET /v1/messages` | 전체 목록 `{"messages": [...], "max": 30}` | 200 |
| `POST /v1/messages` | 등록. 응답에 `id` | 201 |
| `GET /v1/messages/{id}` | 한 건 | 200 |
| `PATCH /v1/messages/{id}` | 보낸 항목만 수정 | 200 |
| `PUT /v1/messages/{id}` | 전체 교체(빠진 항목은 기본값) | 200 |
| `DELETE /v1/messages/{id}` | 삭제 `{"deleted": id}` | 200 |
| `GET /v1/messages/{id}/preview` | 패널에 나오는 모습을 프레임으로(2.1절) | 200 |
| `POST /v1/preview` | 저장하지 않고 본문 문구의 미리보기(2.1절) | 200 |
| `GET /v1/backgrounds?q=` | 배경 장면 이름과 클립 id(최대 100개, `q` 로 검색) | 200 |
| `GET /v1/defaults` | 기본값 | 200 |
| `GET /v1/indoor` | 실내 온습도와 움직임(2절) | 200 |

오류는 `{"error": "이유"}`: 400(형식·값), 401(토큰), 404(없는 id·경로), 405(메서드), 429(다른 미리보기를 만드는 중), 500(저장·미리보기 실패).

### 2.1 미리보기 `GET /v1/messages/{id}/preview`

등록한 문구가 패널에 **어떤 프레임으로, 초당 몇 장, 몇 초 동안** 나오는지 돌려준다. 패널과 같은 코드로 그린다. `enabled`·`start`·`end`·`repeat` 와 상관없이 만들 수 있다.

| 매개변수 | 기본값 | 설명 |
|---|---|---|
| `fps` | `10` | 미리보기로 뽑을 초당 프레임 1~30. 프레임이 600장을 넘으면 자동으로 낮춘다(`preview_fps` 확인) |
| `format` | `json` | `json`: 프레임 자료. `apng`: 움직이는 PNG(`<img>` 로 바로 재생, 반복) |
| `scale` | `1` | `apng` 의 확대 배율 1~8 (`json` 은 항상 64x32) |

    {"id": "1a2b3c4d", "width": 64, "height": 32,
     "duration_seconds": 8.0, "display_fps": 60, "display_frames": 480,
     "preview_fps": 10, "frame_count": 80,
     "pixel_format": "rgb888", "encoding": "zlib+base64",
     "display": {"panel": "HUB75", "scan": "1/16", "pixel_order": "row-major, top-left origin, R,G,B",
                 "bytes_per_pixel": 3, "brightness_percent": 50,
                 "luminance_correction": "CIE1931", "pwm_bits": 11},
     "frames": [{"t_ms": 0, "data": "eJzt..."}, {"t_ms": 100, "data": "..."}]}

- `duration_seconds`: 패널에 머무는 시간. `display_fps`: 패널 렌더링 속도. `display_frames`: 그 시간 동안 패널에 보내는 장 수.
- `data`: base64 → zlib 해제 → 6144바이트(64x32, 왼쪽 위부터 행 순서, 픽셀당 R,G,B).
- `display`: 패널이 값을 켜는 방식(2.2절). `brightness_percent` 는 현재 설정값이다. `format=apng` 에는 이 정보가 없다.
- 색은 밝기·보정을 적용하기 전 값이다. 실제 LED 는 설정 밝기만큼 어둡게 보인다.
- 만드는 데 파이에서 몇 초 걸린다(클라이언트 제한 시간 60초 권장). 한 번에 하나만 만들며, 겹치면 429.
- `apng` 도 `Authorization` 헤더가 필요하므로 웹에서는 받아서(blob) 표시한다.

**저장 전 미리보기** `POST /v1/preview?fps=&format=&scale=`: 본문은 `POST /v1/messages` 와 같은 문구 항목이고 아무것도 저장하지 않는다. 응답 형식·매개변수·오류(400, 429)는 위와 같다. `id` 는 `null` 이다. 무늬가 난수인 기본 배경(`starfield` 등)은 등록 뒤의 배치와 다를 수 있다(움직임의 종류는 같다).

    curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
      -d '{"text":"<red>안녕</red>","mode":"news"}' "$BASE/v1/preview?format=apng&scale=6" -o preview.png

재생 예(JavaScript, `ctx` 는 64x32 canvas):

    const r = await (await fetch(url, {headers})).json();
    const frames = await Promise.all(r.frames.map(async f => {
      const bytes = Uint8Array.from(atob(f.data), c => c.charCodeAt(0));
      const raw = new Uint8Array(await new Response(new Blob([bytes]).stream()
          .pipeThrough(new DecompressionStream('deflate'))).arrayBuffer());
      const img = new ImageData(r.width, r.height);
      for (let i = 0; i < r.width * r.height; i++) img.data.set([raw[3*i], raw[3*i+1], raw[3*i+2], 255], 4*i);
      return img;
    }));
    let n = 0;
    setInterval(() => ctx.putImageData(frames[n++ % frames.length], 0, 0), 1000 / r.preview_fps);

### 2.2 패널 해상도와 RGB 저장·표시 방식

**패널**: HUB75 P3, 가로 64 × 세로 32(2,048 픽셀), 1/16 스캔, 한 장.

**저장(미리보기 `data`, 렌더러와 데몬 사이도 같음)**: RGB888, 픽셀당 3바이트(R, G, B 각 0~255), 알파 없음. 왼쪽 위 (0,0)부터 가로줄 순서.

    픽셀 (x, y) 의 시작 위치 = (y * 64 + x) * 3      한 프레임 = 64 * 32 * 3 = 6144 바이트

**표시**: LED 라이브러리(rpi-rgb-led-matrix)가 받은 값을 그대로 전류에 비례시키지 않고 다음처럼 바꿔 켠다.

1. 밝기 설정 B(기본 50%)를 곱한다: `v = 값 / 255 * B` (0~100)
2. 사람 눈에 고르게 보이도록 CIE1931 보정: `d = v / 902.3` (v ≤ 8), 아니면 `((v + 16) / 116)^3`
3. 11비트(0~2047) PWM 점등 시간 `round(2047 * d)` 로 색마다 켠다. 화면은 위아래 16줄씩 두 줄을 동시에 번갈아 켠다.

| 저장값 (B=50) | 0 | 64 | 128 | 255 |
|---|---|---|---|---|
| 점등 비율 | 0% | 1.5% | 4.4% | 18.4% |

**미리보기 화면에서**: 저장값을 그대로 그리면 된다. 일반 모니터도 비슷한 밝기 곡선을 쓰므로 위 보정을 다시 적용하면 너무 어두워진다. LED 특유의 번짐·색감까지 같지는 않다.

### 실내 정보 `GET /v1/indoor`

    {"connected": true, "temperature_c": 24.5, "humidity_percent": 42.0, "motion": false,
     "last_motion_at": "2027-01-01T09:00:10+09:00", "seconds_since_motion": 20}

- 값이 없으면 **요청을 받은 자리에서 센서에 다시 연결해 읽어 온다**(최대 12초 걸린다. 클라이언트 제한 시간은 15초 이상). 이런 강제 연결은 15초에 한 번까지다.
- 센서는 클래식 블루투스(SPP)이며 한 곳만 연결된다. 다른 프로그램이 연결 중이면 읽지 못한다.
- 그래도 30초 넘게 센서 값이 없으면 `connected` 는 `false`, 온습도와 `motion` 은 `null`.
- `motion` 은 지금 감지 중인지, `last_motion_at` 은 마지막으로 감지 중이던 시각(KST).
- `last_motion_at` 은 날짜와 시각이며 렌더러를 다시 켜도 남는다(`local/motion.json` 에 마지막 값 하나). 한 번도 감지하지 못했으면 `null`. 지난 이력은 제공하지 않는다.
- 센서 연결이 끊긴 동안의 움직임은 알 수 없다.
- PIR 은 가만히 있는 사람을 놓칠 수 있다. 센서가 설정돼 있지 않으면 404.

## 3. 문구 항목

`text` 만 필수이고 나머지는 생략하면 기본값이다.

| 필드 | 기본값 | 설명 |
|---|---|---|
| `text` | - | 1~500자. 색 태그 가능(4절), `\n` 은 줄바꿈(`news` 모드) |
| `enabled` | `true` | `false` 면 보관만 한다 |
| `color` | `"white"` | 태그 밖 글자색. 이름, `"#RRGGBB"`, `[r,g,b]` |
| `mode` | `"scroll"` | `scroll`: 큰 글자(22줄) 가로 스크롤. `news`: 작은 글자(9px) 줄바꿈 + 위아래 스크롤 |
| `direction` | `"left"` | `scroll` 전용. `left`: 오른쪽에서 들어와 왼쪽으로(첫 글자부터 읽힌다). `right`: 왼쪽에서 들어와 오른쪽으로 |
| `speed` | `24` | `scroll` 속도 8~80 (점/초) |
| `seconds` | `null` | 표시 시간 3~120초. `null` 이면 한 번 지나가는(다 읽는) 시간. 짧게 줘도 한 번은 끝까지, 최대 120초 |
| `background` | `null` | 움직이는 배경. 장면: `aquarium balls chomp fire fireworks matrix meteor plasma rainbow snow starfield`, 또는 클립 `clip.<이름>` |
| `background_brightness` | `35` | 배경 밝기 5~100(%). 글자에는 항상 검은 테두리가 있다 |
| `start` | `null` | 이 시각부터 표시. `2027-01-02T09:30:00`(KST) 또는 `+09:00`/`Z` 를 붙인 ISO 8601. `null` 이면 바로 |
| `end` | `null` | 이 시각부터 표시하지 않음. `null` 이면 계속 |
| `repeat` | `{"every_scenes": 3}` | 둘 중 하나. `{"every_scenes": N}`: 애니메이션 N개마다(1~1000). `{"every_minutes": M}`: 지난 표시가 **끝난 뒤** M분이 지난 다음 경계(1~10080) |

## 4. 색 태그

    <red>빨간 글자</red> 보통 글자 <rgb red=0 green=255 blue=0>초록 글자</rgb>

- 이름: `white red orange yellow green blue sky purple pink`
- `<rgb red=.. green=.. blue=..>`: 0~255, 빠진 값은 0. `greed` 는 `green` 으로 받는다.
- 겹쳐 쓸 수 있고 안쪽 색이 이긴다. 닫지 않았거나 모르는 태그는 400.
- 세 값이 모두 60 미만인 색은 LED 에서 안 보여 거절한다.
- `<` 를 글자로 쓰려면 `&lt;` (`<` 뒤가 영문자가 아니면 그대로 써도 된다).
- 글꼴에 없는 글자(이모지 등)는 `?` 로 나온다.

## 5. 표시 시점

- **애니메이션 하나가 끝난 직후**에 끼워 넣는다. 시계·날씨·눈비·실내·뉴스 화면 묶음은 끊지 않고, 이 화면들은 `every_scenes` 에 세지 않는다.
- 등록·수정한 문구는 다음 경계에서 처음 나온다. 날씨 묶음 중이면 2분 가까이 걸릴 수 있다.
- 여러 건이 같은 때에 걸리면 등록 순서대로 이어서 나온다.
- 수정·삭제는 표시 중이어도 바로 반영된다.
- 문구는 파이에 저장되어 재시작 뒤에도 남는다. 반복 계산은 다시 시작하므로 재시작 직후 한 번 나온다.
- `project.py say` 로 띄운 문구가 있으면 그것이 우선한다.

## 6. 예

    BASE=http://127.0.0.1:8065        # 파이 안의 서비스(FamilyHub 백엔드 등)
    AUTH="Authorization: Bearer $PI_LED_TOKEN"
    JSON="Content-Type: application/json"

    # 등록: 수족관 배경의 큰 글자, 애니 5개마다
    curl -sS -X POST $BASE/v1/messages -H "$AUTH" -H "$JSON" -d '{
      "text": "<red>택배</red> 왔어요", "background": "aquarium",
      "repeat": {"every_scenes": 5}}'

    # 작은 글자로, 1월 2일 아침에만 30분 간격
    curl -sS -X POST $BASE/v1/messages -H "$AUTH" -H "$JSON" -d '{
      "text": "오늘은 <rgb red=0 green=255 blue=0>분리수거</rgb> 하는 날", "mode": "news",
      "start": "2027-01-02T07:00:00", "end": "2027-01-02T10:00:00", "repeat": {"every_minutes": 30}}'

    curl -sS $BASE/v1/messages -H "$AUTH"
    curl -sS -X PATCH $BASE/v1/messages/<id> -H "$AUTH" -H "$JSON" -d '{"enabled": false}'
    curl -sS -X DELETE $BASE/v1/messages/<id> -H "$AUTH"

## 7. 설치 (운영자)

    cd /opt/pi-led
    python3 tools/project.py api-setup --bind 127.0.0.1 --bind <파이 tailscale 주소>
    sudo systemctl restart pi-led-renderer

### 외부 공개 (게이트웨이)

`deploy/nginx/pi-led.conf` 를 게이트웨이의 `routes/` 에 두고, 도메인용 server 블록이 특정 파일만 읽으면 그 블록에 `include /gateway/routes/pi-led.conf;` 를 더한 뒤 `nginx -t` 후 reload 한다. 게이트웨이는 다른 프로젝트 소유라, 그 프로젝트의 설정 설치 스크립트를 다시 돌리면 include 줄이 지워질 수 있다(외부에서만 404 가 되면 확인). 닫으려면 그 줄과 파일을 지운다.

토큰 새로 만들기: `local/api.json` 을 지우고 `api-setup` 을 다시 실행한 뒤 렌더러를 다시 켠다.

`local/api.json` 이 없으면 API 는 꺼져 있다. 끄려면 파일을 지우고 렌더러를 다시 켠다. 등록된 문구는 `local/board.json`.
주소를 아직 쓸 수 없으면(부팅 직후 Tailscale 준비 전) 30초마다 다시 시도한다.
