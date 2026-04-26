import threading
import time
import cv2
from frame_buffer import FrameBuffer
from config import Config

RESOLUTIONS = {
    "360p": (640, 360),
    "480p": (640, 480),
    "720p": (1280, 720),
}


class WebcamCapture:
    def __init__(self, capture_buffer: FrameBuffer, cfg: Config):
        self.buffer = capture_buffer
        self.cfg = cfg
        self._running = False
        self._thread: threading.Thread | None = None
        self._cap: cv2.VideoCapture | None = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="webcam")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._cap:
            self._cap.release()
            self._cap = None

    def _run(self):
        self._cap = cv2.VideoCapture(self.cfg.webcam_index, cv2.CAP_DSHOW)
        w, h = RESOLUTIONS.get(self.cfg.process_resolution, (640, 480))
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        self._cap.set(cv2.CAP_PROP_FPS, 30)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        while self._running:
            ret, frame = self._cap.read()
            if ret and frame is not None:
                self.buffer.update(frame)
            else:
                time.sleep(0.005)
