"""표시 시간대. Asia/Seoul 은 DST 가 없어 고정 UTC+9 를 쓴다.
(Python 3.7 에는 zoneinfo 가 없고 Windows 에는 tz 데이터가 없다.)"""
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), 'KST')


def now_kst():
    return datetime.now(KST).replace(tzinfo=None)


def parse_time(text):
    """'YYYY-MM-DDTHH:MM:SS' (KST 로 해석)."""
    return datetime.strptime(text, '%Y-%m-%dT%H:%M:%S')
