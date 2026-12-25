import random


class Snapshot:
    """렌더에 필요한 외부 값. now 는 표시 시간대의 naive datetime."""

    def __init__(self, now, data=None):
        self.now = now
        self.data = data or {}


class Scene:
    """render() 는 frame 전체를 그린다. 파일, GPIO, 네트워크에 접근하지 않는다."""

    name = ''
    title = ''

    def __init__(self, width, height, seed=0):
        self.width = width
        self.height = height
        self.seed = seed
        self.reset()

    def reset(self):
        self.rng = random.Random(self.seed)

    def render(self, frame, elapsed_ms, snapshot):
        raise NotImplementedError


class SteppedScene(Scene):
    """상태를 가진 장면. 고정 간격으로 적분해 FPS 와 무관하게 같은 결과를 낸다."""

    STEP_HZ = 60

    def reset(self):
        super().reset()
        self.steps = 0

    def advance(self, elapsed_ms):
        # 반올림: 프레임 시각의 부동소수 오차로 스텝이 0/2번 도는 것을 막는다.
        target = int(elapsed_ms * self.STEP_HZ / 1000.0 + 0.5)
        if target < self.steps:
            self.reset()
        while self.steps < target:
            self.step()
            self.steps += 1

    def step(self):
        raise NotImplementedError
