"""
Passthrough mode — directly copies webcam frames → output_buffer.
Used to test that the virtual camera is visible in the browser
BEFORE the GPU server is configured.
"""
import threading
import time

import cv2

from frame_buffer import FrameBuffer


class Passthrough:
    def __init__(self, capture_buffer: FrameBuffer, output_buffer: FrameBuffer):
        self.capture = capture_buffer
        self.output = output_buffer
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="passthrough")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)

    def _run(self):
        while self._running:
            frame = self.capture.get()
            if frame is not None:
                # BGR → RGB for pyvirtualcam
                self.output.update(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            time.sleep(0.005)
