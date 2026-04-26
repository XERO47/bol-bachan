import threading
import numpy as np
from typing import Optional


class FrameBuffer:
    """Thread-safe single-slot frame buffer. Always holds the latest frame."""

    def __init__(self):
        self._frame: Optional[np.ndarray] = None
        self._lock = threading.Lock()

    def update(self, frame: np.ndarray):
        with self._lock:
            self._frame = frame

    def get(self) -> Optional[np.ndarray]:
        with self._lock:
            return self._frame

    @property
    def has_frame(self) -> bool:
        with self._lock:
            return self._frame is not None
