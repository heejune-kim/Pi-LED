"""색 태그가 있는 문구 → [(글자, (r, g, b))]. 형식은 docs/API.md. Python 3.7.

<red>..</red> 같은 색 이름, <rgb red=0 green=255 blue=0>..</rgb>. 겹쳐 쓸 수 있다.
글자 그대로의 < > & 는 &lt; &gt; &amp;.
"""
import re

from pi_led.gfx.text import COLORS

MIN_LEVEL = 60                      # 이보다 어두운 색은 LED 에서 안 보인다
_NAMES = {k: v for k, v in COLORS.items() if all(ord(c) < 128 for c in k)}
_TAG = re.compile(r'<(/?)([A-Za-z]+)([^<>]*)>')      # '<' 바로 뒤가 글자일 때만 태그
_ATTR = re.compile(r'\s*([A-Za-z]+)\s*=\s*["\']?(\d{1,3})["\']?')
_ENTITIES = (('&lt;', '<'), ('&gt;', '>'), ('&amp;', '&'))


def color_of(value):
    """색 이름, '#RRGGBB', [r, g, b] → (r, g, b). 너무 어두우면 ValueError."""
    if isinstance(value, str):
        if value.lower() in _NAMES:
            rgb = _NAMES[value.lower()]
        elif re.match(r'^#[0-9a-fA-F]{6}$', value):
            rgb = tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
        else:
            raise ValueError('unknown color: %s' % value[:20])
    elif (isinstance(value, (list, tuple)) and len(value) == 3
          and all(type(c) is int and 0 <= c <= 255 for c in value)):
        rgb = tuple(value)
    else:
        raise ValueError('color must be a name, "#RRGGBB" or [r, g, b]')
    if max(rgb) < MIN_LEVEL:
        raise ValueError('color is too dark to be seen (one of r,g,b must be >= %d)' % MIN_LEVEL)
    return rgb


def _rgb_tag(attributes):
    values, rest = {}, attributes
    for name, number in _ATTR.findall(attributes):
        name = name.lower()
        values['green' if name == 'greed' else name] = int(number)   # 흔한 오타 허용
    rest = _ATTR.sub('', rest).strip()
    if rest or set(values) - {'red', 'green', 'blue'} or not values:
        raise ValueError('use <rgb red=0 green=255 blue=0>')
    return color_of([values.get(k, 0) for k in ('red', 'green', 'blue')])


def _plain(text):
    for entity, char in _ENTITIES:
        text = text.replace(entity, char)
    return text


def parse(text, default=(255, 255, 255)):
    stack, out, pos = [('', default)], [], 0

    def emit(piece):
        rgb = stack[-1][1]
        out.extend((c, rgb) for c in _plain(piece))

    for match in _TAG.finditer(text):
        closing, name, attributes = match.group(1), match.group(2).lower(), match.group(3)
        emit(text[pos:match.start()])
        pos = match.end()
        if name != 'rgb' and name not in _NAMES:
            raise ValueError('unknown tag <%s> (write a literal "<" as &lt;)' % name[:20])
        if closing:
            if stack[-1][0] != name or attributes.strip():
                raise ValueError('</%s> does not match an open tag' % name)
            stack.pop()
        elif name == 'rgb':
            stack.append((name, _rgb_tag(attributes)))
        elif attributes.strip():
            raise ValueError('<%s> takes no attributes' % name)
        else:
            stack.append((name, _NAMES[name]))
    emit(text[pos:])
    if len(stack) > 1:
        raise ValueError('<%s> is not closed' % stack[-1][0])
    return [(' ' if c in '\t\r' else c, rgb) for c, rgb in out]
