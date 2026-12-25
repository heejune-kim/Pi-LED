"""NumPy 가 있으면 사용한다(파이 1.16.2 호환 API 만). PI_LED_NO_NUMPY=1 로 끈다."""
import os

np = None
if os.environ.get('PI_LED_NO_NUMPY') != '1':
    try:
        import numpy as np
    except ImportError:
        pass
