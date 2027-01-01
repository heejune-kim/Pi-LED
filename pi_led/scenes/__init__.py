"""장면 등록. 새 장면은 모듈을 만들고 REGISTRY 에 추가한다."""
from .aquarium import Aquarium
from .balls import Balls
from .calibration import Calibration
from .chomp import Chomp
from .clock import DigitalClock
from .fire import Fire
from .fireworks import Fireworks
from .forecast import Forecast
from .greeting import Greeting
from .matrix import Matrix
from .media import Media
from .message import Message
from .news import News
from .meteor import Meteor
from .plasma import Plasma
from .rainbow import Rainbow
from .snow import Snow
from .starfield import Starfield
from .weather import Weather
from .weather_pages import AdvicePage, HumidityPage, OutlookPage
from .indoor import Indoor
from .motion import Motion

REGISTRY = {cls.name: cls for cls in
            (Calibration, Rainbow, Starfield, Plasma, Fireworks, Forecast, DigitalClock, Meteor,
             Fire, Matrix, Snow, Aquarium, Balls, Chomp, Weather, HumidityPage, OutlookPage, AdvicePage, Indoor, Motion, Message, Greeting, News)}


def create(name, width, height, seed=0):
    if name.startswith('media:'):
        return Media(width, height, seed, name[6:])
    if name not in REGISTRY:
        raise ValueError('unknown scene: %r (available: %s)' % (name, ', '.join(REGISTRY)))
    return REGISTRY[name](width, height, seed)
