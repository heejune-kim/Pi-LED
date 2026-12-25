# 한글 문자열 출력

글꼴은 Galmuri 9·11(SIL OFL 1.1, `pi_led/gfx/fonts/OFL-Galmuri.txt`). 한글 음절 11,172자 전부와 영문·숫자·일부 기호를 담는다(크기 11은 뉴스용 한자 일부 포함). 목록에 없는 글자(이모지 등)는 `?`로 나온다.

## 전광판에 바로 띄우기

파이에서(렌더러가 실행 중일 때):

    cd /opt/pi-led
    python3 tools/project.py say "택배가 도착했어요" --color 노랑
    python3 tools/project.py say "회의 5분 전" --color "#ff5030" --seconds 20

`\n`은 줄바꿈. `--seconds`가 없으면 읽는 데 필요한 시간(8~60초). 끝나면 장면이 멈췄던 곳부터 이어진다. 요청은 `local/say.json` 하나이며 새 요청이 이전 것을 덮는다. 네트워크 API는 없다(SSH로 실행).

## 길이에 따른 표시 (`text.Layout`, say·뉴스·문구·인사말 공통)

1. 11px로 화면에 들어가면 가운데 고정(64x32에서 2줄, 한 줄에 한글 5~6자).
2. 아니면 9px 고정(3줄). 9px보다 작게 줄이지 않는다.
3. 그래도 넘치면 11px로 줄바꿈해 위로 스크롤(처음 1.5초, 끝 2초 정지).

단어 단위로 줄을 나누며, 화면보다 긴 단어만 글자 단위로 나눈다. 뉴스는 출처 줄 아래 21px 영역에 같은 규칙을 쓴다.

색 이름: white/흰색, red/빨강, orange/주황, yellow/노랑, green/초록, blue/파랑, sky/하늘, purple/보라, pink/분홍. 또는 `#RRGGBB`.

## Python API (`pi_led/gfx/text.py`)

| 함수 | 설명 |
|---|---|
| `draw_text(frame, text, color='white', x=None, y=None, size=11)` | 기존 프레임 위에 그림. None은 가운데. size 9 또는 11 |
| `render_text(text, color, width=64, height=32, elapsed_ms=0)` | 위 규칙을 적용한 새 Frame |
| `Layout(text, width, height).draw(frame, elapsed_ms, color, top=0)` | 영역에 그리기. `mode`, `size`, `duration` |
| `post(path, text, color, seconds)` | 실행 중인 렌더러에 요청 |
| `parse_color(value)` | (r,g,b), `#RRGGBB`, 색 이름 |

    from pi_led import text
    from pi_led.gfx.frame import Frame
    frame = Frame(64, 32)
    text.draw_text(frame, '안녕하세요', 'sky')

## 순환 문구

`local/messages.txt`에 한 줄에 하나씩 적으면 `message` 장면이 그 문구를 차례로 보여 준다(5초 안에 반영).

## 글꼴 다시 만들기

    python3 tools/build/build_font.py Galmuri11.bdf pi_led/gfx/fonts/galmuri11.pfnt

뉴스 화면은 Galmuri7(`galmuri7.pfnt`, OFL 1.1, 음절 11,172자)도 쓴다. `say` 와 Layout 은 9·11px 만 쓴다.
