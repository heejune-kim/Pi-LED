# 콘텐츠 추가·관리 (코드 수정·재시작 불필요)

실행 중인 렌더러는 10초마다 `content/`와 날짜를 확인한다. 파이 경로는 `/opt/pi-led/content/`(pi 소유).

    content/
      catalog.json     내장 장면·행사 항목
      events.json      행사 기간·문구·이모지
      clips/*.anim     영상(git 제외). 선택적으로 같은 이름의 .json

## 영상 추가

    python3 tools/media/fetch_media.py --gif 파일.gif      # 64x32 변환(ffmpeg 또는 Pillow 8 이상)
    scp 결과.anim 파이:/opt/pi-led/content/clips/

파일 이름이 ID(`clip.<이름>`)다. 설정을 바꾸려면 `<이름>.json`:

    {"seconds": 20, "event": "christmas", "valid_from": "2026-12-01", "valid_until": "2026-12-25", "enabled": true}

지우거나 `enabled: false`로 두면 빠진다. 다른 사람의 GIF는 사용 권한을 확인한다.

## 상시 항목과 행사 항목

- `event`와 유효기간이 없으면 **상시**.
- `event`가 있으면 그 행사 기간에만 재생하며, 열두 항목마다 하나꼴로 자주 나온다.
- `valid_from`/`valid_until`(YYYY-MM-DD, 포함)은 일회성 기간.

## events.json

    {"id": "christmas", "from": "12-01", "until": "12-25", "messages": ["메리 크리스마스!"], "emoji": ["1f384"]}
    {"id": "seollal", "dates": ["2027-02-07"], "before": 3, "after": 1, "messages": ["..."]}

`from/until`은 매년 반복(연말을 넘겨도 됨), `dates`는 음력 명절처럼 해마다 다른 날. `emoji` 코드가 클립 파일 이름에 있으면 자동으로 그 행사로 분류한다. `messages`는 message 장면에 섞이며 `{newyear_days}`는 새해까지 남은 일수.

설·추석 날짜는 2035년까지 넣었다(korean_lunar_calendar로 확인). 그 뒤는 추가해야 한다.

## catalog.json

    {"id": "event.newyear.greeting", "scene": "greeting", "seconds": 14, "event": "newyear",
     "params": {"message": "새해 복 많이 받으세요", "color": "yellow", "background": "fireworks"}}

`scene`은 `tools/project.py list-scenes`의 이름, `params`는 장면 생성 인자. background: fireworks, moon, snow. 저장 전에 `python3 tools/project.py test`로 확인한다. 문법이 틀리면 이전 목록이 유지되고 journal에 남는다.

## 순서 규칙

상시 장면 사이에 클립을 고르게 섞고, 세 항목마다 시계 7초·날씨 5초·눈비 안내(config `interlude_every`, 1이면 항목마다), 세 항목마다 뉴스 한 건(`news.every`). ID는 `local/state.json`에 남아 재시작하면 이어서 재생한다.

## 자동화

| 대상 | 방식 | 주기 |
|---|---|---|
| 날씨 | 렌더러 스레드 | 5분 |
| 뉴스 | 렌더러 스레드 | 10분. 발행 12시간 이내만, 새 기사만 추가(비슷한 제목 제외), 표시는 반복 |
| 콘텐츠 반영, 행사 전환 | 렌더러 | 10초 / 날짜 변경 |
| 새 영상 4개(자동분 최대 120개) | pi-led-content.timer | 하루 1회 |

타이머가 받는 영상은 `auto-*`이며 오래된 것부터 지운다. 직접 넣은 파일은 지우지 않는다.

변환은 ffmpeg를 우선 쓴다. 파이의 Pillow 5.4는 GIF 투명 처리를 잘못해 영상이 깨지므로 쓰지 않는다.

## 주소나 파일로 직접 추가 (tools/media/add_anim.py)

파이에서 실행하면 10초 안에 재생 목록에 들어간다. 파일 이름은 `user-<이름>.anim`이며 자동 정리 대상이 아니다.

```sh
cd /opt/pi-led
python3 tools/media/add_anim.py https://example.com/cat.gif --name cat
python3 tools/media/add_anim.py https://example.com/a.mp4 --name ski --start 12 --duration 8 --fill
python3 tools/media/add_anim.py --list
python3 tools/media/add_anim.py --remove cat
```

GIF·mp4·webm 파일 주소만 받는다(YouTube 같은 페이지 주소는 안 됨). 50MB, 20초까지. `--fill`은 꽉 채우고 자르기, `--event`/`--until`은 재생 기간 제한.

## 클립 디렉터리, 추가 기록, 정리

```
content/
  catalog.json  events.json      재생 목록과 행사
  clips/emoji/                   이모지 영상(NNN-*, 자동 추가는 auto-*)
  clips/generated/               직접 그린 영상(gen-번호-종류)
  clips/user/                    add_anim.py 로 넣은 영상(user-*)
  clips/web/                     인터넷에서 가져온 영상(web-*). web-pkm-* 는 PokeAPI/sprites 의 도트 그림(저작권 닌텐도 등, 개인 화면 전용)
  trash/                         정리한 클립(되살릴 수 있음)
```

클립 옆의 `<이름>.json`에 `added`(추가일, KST), `source`, 재생 설정, `keep`(보존)을 기록한다. 이름은 디렉터리가 달라도 겹치면 안 된다. 재생 순서는 이름의 해시 순이라 출처가 섞여 나온다.

만들기: `python3 tools/media/generate_clips.py --count 100 --start <다음 번호>` (개발 PC, NumPy).

정리(파이에서는 `cd /opt/pi-led`). `remove`와 `empty-trash`는 `--yes`가 없으면 대상만 보여 준다.

```sh
python3 tools/media/manage_clips.py stats
python3 tools/media/manage_clips.py list --older-than 30
python3 tools/media/manage_clips.py remove --older-than 60 --source generated --yes
python3 tools/media/manage_clips.py remove --oldest 100 --yes
python3 tools/media/manage_clips.py keep user-cat
python3 tools/media/manage_clips.py restore --all
python3 tools/media/manage_clips.py empty-trash --yes
```

`--older-than`은 추가한 뒤 지난 날 수다(본 횟수는 세지 않는다). 실행 중에 옮겨도 10초 안에 반영된다.

## 시간별 비·눈 안내

날씨 화면 다음에 5초 동안, 앞으로 24시간 안의 첫 비·눈을 움직이는 구름 그림과 함께 `오후 3시부터 / 오후 7시 갬`처럼 보여 준다(`scenes/forecast.py`). 비·눈이 없으면 해 그림과 `눈비 없음 / 24시간 동안 / 걱정 마세요`를 보여 주고, 예보를 받지 못했을 때만 건너뛴다. 한 시간 강수 0.1mm 이상을 비·눈으로 보며, 예보이므로 실제와 다를 수 있다.

## 아이에게 부적절한 그림

자동 수집은 `tools/media/fetch_media.py`의 `BLOCKED` 코드를 받지 않는다. 새로 발견하면 여기에 코드를 더하고 해당 클립을 지운다.

변경 감지는 디렉터리 수정 시각을 본다. 파일을 제자리에서 덮어썼다면 `touch content/catalog.json`으로 알려 준다.

## 포켓몬 도트와 중복 검사

`python3 tools/media/fetch_sprites.py`는 없는 번호만 받는다(휴지통에 있는 것은 제외). `python3 tools/media/find_duplicates.py`는 화면에서 같아 보이는 클립을 알려 준다. 도구 목록은 [../tools/README.md](../tools/README.md).

## 뉴스 화면

출처·발표 시각(붉은색 9px)이 제목 위에 먼저 나오고, 화면보다 길면 함께 위로 올라간다. 본문 글꼴은 `news.font`(7, 9, 11. 기본 9) 또는 `pi-led set NEWS_FONT 7`. 7px 은 획이 많은 글자가 뭉개질 수 있다.
