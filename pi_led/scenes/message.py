from pi_led.gfx import text
from pi_led.gfx.color import hsv
from .base import Scene

DEFAULT = ['즐거운 하루 되세요', '오늘도 반짝반짝 ★']


class Message(Scene):
    """snapshot.data['messages'] 를 하나씩 길이에 맞게 보여 준다."""

    name = 'message'
    title = 'Message'

    def reset(self):
        super().reset()
        self.layouts = {}

    def render(self, frame, elapsed_ms, snapshot):
        frame.clear()
        lines = snapshot.data.get('messages') or DEFAULT
        t = elapsed_ms / 1000.0
        for n in range(1000):
            message = lines[n % len(lines)]
            layout = self.layouts.get(message)
            if layout is None:
                layout = self.layouts[message] = text.Layout(message, frame.width, frame.height)
            if t < layout.duration:
                layout.draw(frame, t * 1000, hsv(0.12 + (n % len(lines)) * 0.23, 0.7, 1.0))
                return
            t -= layout.duration
