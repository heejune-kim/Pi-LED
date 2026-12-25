# 대상 파이 환경 (2026-12-25 읽기 전용 확인)

| 항목 | 값 |
|---|---|
| 보드 / OS | Pi 3B+, armv7l 32bit, Raspbian 10 buster, 커널 6.6.45-v7+, 램 약 870MB |
| Python | `/usr/bin/python3` 3.7.3(사용 대상). `/usr/local/bin/python3.8`도 있으나 쓰지 않는다. 2.7도 있음 |
| NumPy / Pillow | 1.16.2 / 5.4.1 (Pillow는 현재 미사용) |
| 도구 | g++ 8.3.0, make 4.2.1, git 2.20.1. Cython 없음 |
| LED 라이브러리 | ~/Private/rpi-rgb-led-matrix, fed7fad, 깨끗함. librgbmatrix.a와 헤더 있음, .so·Python 바인딩 설치 없음 |
| 부팅·오디오 | isolcpus=3, dtparam=audio=on, snd_bcm2835 적재. card 0 HDMI, 1 Headphones, 2 USB(C-Media) |
| 서비스 | imom-server active. pi는 gpio·audio·spi·i2c 그룹 |

## 언어 선택 근거

64×32 plasma 계산 한 프레임(합성 커널, nice 19, 120회): 순수 Python 평균 14.1ms / p95 15.0ms, NumPy 평균 0.77ms. 따라서 픽셀 전체를 계산하는 장면은 Python + NumPy, 패널 출력은 C++. 전체 장면 파이 실측(`benchmark`, 1200프레임, 60 FPS, avg / p95 ms): calibration 2.3 / 6.2, rainbow 0.8 / 0.8, starfield 5.3 / 8.2, plasma 1.5 / 2.7, fireworks 2.8 / 5.1, clock 0.3 / 0.2, meteor 1.6 / 2.0. 모두 16.7ms 이내. NumPy를 끄면 starfield p95 24.5ms.

Python 3.7은 지원이 끝났다. OS 교체는 imom 이전 계획과 함께 별도로 다루며 지금은 바꾸지 않는다.
