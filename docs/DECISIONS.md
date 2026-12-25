# 결정 기록

| # | 결정 | 배경·대안 | 이유 | 단점 |
|---|---|---|---|---|
| 1 | 시뮬레이터는 표준 라이브러리 HTTP 서버 + 브라우저 Canvas | pygame/SDL(설치·DISPLAY 필요), tkinter(헤드리스·WSL 불편) | 의존성 없음, 원격·WSL에서 동작 | 브라우저 필요, 로컬 HTTP 포트 |
| 2 | 렌더는 Python 3.7 + 선택적 NumPy, 출력은 C++ | 전부 C++, Python 바인딩(Cython 설치 필요) | 파이 측정: plasma 14ms → 0.8ms. 개발 속도와 시뮬레이터 공용 | 두 언어, 두 계산 경로 유지 |
| 3 | Unix socket으로 raw RGB | 공유 메모리, 압축 | 370KB/s로 충분, 단순 | 복사 1회 |
| 4 | 기본 PWM은 managed-hardware | software(깜빡임 큼, 갱신 약 7% 낮음), 부팅에서 audio=off(재부팅·카드 번호 위험) | 사용자 지정, CHG-061에서 확인한 방식 | 켜진 동안 bcm 소리 없음, root helper 필요 |
| 5 | 모듈 복구는 데몬 종료 시 | 초기화 직후 modprobe(제안됨) | 검증된 순서가 종료 후 복구. 실행 중 재적재는 미검증 | LED 가동 내내 모듈 해제 |
| 6 | 권한 작업은 별도 helper(systemd ExecStartPre/StopPost) | 데몬 내부에서 수행 | 데몬이 죽어도 원복, mock 시험 가능, 데몬은 권한 하향 | unit 없이 실행하면 직접 호출해야 함 |
| 7 | 기본 60 FPS, 서브픽셀 렌더 | 30 FPS 정수 픽셀 | 부드러움 요청 | 파이 CPU 사용 증가(미측정) |
| 8 | KST는 고정 UTC+9 | zoneinfo(3.7에 없음) | 의존성 없음, DST 없음 | 다른 시간대는 코드 변경 |
| 10 | 점은 모아서 NumPy로 찍음(값 정렬 후 대입) | 픽셀별 Python, np.maximum.at, C++ 장면 | 파이 starfield p95 23.8→8.2ms, 순수 Python과 동일 결과 | 두 경로 유지 |
| 11 | 한글은 Galmuri BDF를 자체 비트맵(.pfnt)으로 변환 | TTF + Pillow 렌더 | LED에서 또렷하고 의존성 없음, OFL | 크기 9·11 고정 |
| 12 | 날씨는 Open-Meteo | 기상청 API | 키 없음, 비상업 무료 | 모델 값이며 외부에 좌표 전송 |
| 13 | 영상은 개발 PC에서 RGB로 미리 변환, git 제외 | 파이에서 GIF 디코드 | 파이 CPU 거의 0, 의존성 없음 | 메모리 약 20MB, 별도 복사 |
| 14 | 콘텐츠를 파일(catalog, events, clips)로 분리하고 stat 감시 | 코드 수정·재시작, DB, inotify | 의존성 없이 무중단 추가, 3.7 표준 라이브러리 | 최대 10초 지연 |
| 15 | 수집은 스레드, 영상 변환은 별도 timer 프로세스 | 모두 내부 스레드 | 변환의 CPU가 렌더 루프에 영향 없음 | unit 하나 추가 |
| 16 | 뉴스는 언론사 RSS 제목 | 네이버·다음 크롤링 | 네이버 robots.txt가 전면 금지, RSS는 공식 제공 | 포털 편집 순서 아님 |
| 9 | ALSA 카드 번호를 기록·비교 | index 고정 옵션(범위 밖) | imom 설정 보호 | 감지만 하고 자동 수정 못 함 |

17. 화면 배치는 글꼴 상자가 아니라 켜진 픽셀 기준으로 맞춘다(fit.py).
18. 파이에서의 GIF 변환은 ffmpeg 로 해석만 하고 alpha 합성·축소는 직접 한다.
19. 부팅 자동 시작은 타이머 + 마이크·imom 확인 후 점등. 부팅 설정·blacklist 는 바꾸지 않아 매 부팅마다 카드 번호가 원래대로 잡힌다.
