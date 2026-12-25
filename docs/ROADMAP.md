# 로드맵

1. (완료) 로컬 코어, 장면 7종, 시뮬레이터, 헤드리스, 테스트.
2. (빌드·첫 점등 완료) 출력 데몬, 프로토콜, managed-hardware helper.
   - 파이 빌드 → benchmark(p95로 60/30 FPS 결정) → 짧은 점등(calibration) → imom 확인 → 원복 확인.
   - (전체 장면 3분 점등까지 완료) 그 뒤 장시간 동시 실행, XRUN, 발열, 재부팅 직후 PWM 초기화.
3. (완료) 날씨·뉴스 공급자, 한글, 콘텐츠 저장소, 행사, 자동 영상 갱신.
4. 재부팅 자동 시작(USB 카드 번호 보호 대책 필요), package/stage/activate/rollback, Git 초기화.
5. (장기) Python 3.7/buster 교체, 2036년 이후 음력 명절 날짜.
