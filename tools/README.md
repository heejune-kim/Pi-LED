# 도구

| 파일 | 하는 일 | 필요 |
|---|---|---|
| `project.py` | 검사·시험·미리보기·실행의 진입점 | Python |
| `led.py` | 파이의 `pi-led` 명령: 켜기·끄기·밝기·설정 | 파이 |
| `media/fetch_media.py` | 움직이는 이모지(Noto, CC BY 4.0) 받기, 파이의 하루 1회 자동 추가 | ffmpeg+NumPy 또는 Pillow 8+ |
| `media/fetch_sprites.py` | 움직이는 포켓몬 도트 받기(개인용) | ffmpeg, NumPy |
| `media/add_anim.py` | 주소·파일의 GIF/mp4/webm 추가 | ffmpeg, NumPy |
| `media/generate_clips.py` | 무늬·파티클·이모지 합성 영상 만들기 | NumPy |
| `media/manage_clips.py` | 조회·휴지통·보존·되살리기 | Python |
| `media/find_duplicates.py` | 화면에서 같아 보이는 클립 찾기 | NumPy |
| `media/record.py` | 추가일 기록(다른 도구가 사용) | |
| `build/build_font.py` | BDF 글꼴을 .pfnt 로 변환 | |

사용법은 각 파일 첫머리와 [../docs/CONTENT.md](../docs/CONTENT.md).

## 새로 받은 저장소에서 클립 채우기

영상 클립은 저장소에 없다.

```sh
python3 tools/media/fetch_media.py --add 150 --max-auto 1000   # 이모지(두 개씩)
python3 tools/media/generate_clips.py --count 80               # 직접 그린 것
python3 tools/media/fetch_sprites.py                           # 포켓몬 1~649
```
