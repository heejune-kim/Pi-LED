"""마지막으로 움직임을 감지한 날짜와 시각. snapshot.data['presence'] = (감지 중, KST 시각)."""
from .page import InfoPage, draw_bitmap

_PERSON = ('.##..', '.##..', '####.', '.##.#', '.##..', '.#.#.', '#...#')
_DAYS = '월화수목금토일'
_GREEN, _GRAY = (60, 230, 90), (150, 150, 165)


def labels(when):
    """(날짜, 시각): ('1/1(금)', '오전 9:05')."""
    half = '오전' if when.hour < 12 else '오후'
    return ('%d/%d(%s)' % (when.month, when.day, _DAYS[when.weekday()]),
            '%s %d:%02d' % (half, when.hour % 12 or 12, when.minute))


class Motion(InfoPage):
    name = 'motion'
    title = 'Motion'

    def draw(self, frame, t, snapshot):
        moving, when = snapshot.data.get('presence', (None, None))
        title, color = ('감지 중', _GREEN) if moving else ('최근 감지', _GRAY)
        left = self.header(frame, title, 7, color)
        if not moving or int(t / 0.4) % 2 == 0:       # 감지 중이면 사람 그림이 깜빡인다
            draw_bitmap(frame, left, 1, _PERSON, color)
        if when is None:
            self.font.center(frame, 16, '기록 없음', (255, 255, 255))
            return
        date, clock = labels(when)
        self.font.center(frame, 11, date, (255, 225, 120))
        self.font.center(frame, 22, clock, (255, 255, 255))
