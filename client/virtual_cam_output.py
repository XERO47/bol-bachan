import threading
import time

import cv2
import numpy as np

from config import Config
from frame_buffer import FrameBuffer

RESOLUTIONS = {
    "360p": (640, 360),
    "480p": (640, 480),
    "720p": (1280, 720),
}


class VirtualCamOutput:
    """
    Runs at fixed FPS. Always outputs the latest deepfake frame.
    If no new frame arrived (server slow / disconnected), repeats the last
    good deepfake frame — the real webcam feed is NEVER shown.
    """

    def __init__(self, output_buffer: FrameBuffer, cfg: Config):
        self.buffer = output_buffer
        self.cfg = cfg
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="vcam")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self):
        try:
            self._run_inner()
        except Exception as e:
            print(f"[vcam] FATAL ERROR: {e}", flush=True)
            import traceback
            traceback.print_exc()

    def _run_inner(self):
        import pyvirtualcam

        w, h = RESOLUTIONS.get(self.cfg.process_resolution, (640, 480))
        fps = self.cfg.output_fps
        interval = 1.0 / fps

        print(f"[vcam] Opening virtual cam {w}x{h} @ {fps}fps", flush=True)

        # Black frame held until first deepfake frame arrives
        last_frame = np.zeros((h, w, 3), dtype=np.uint8)

        with pyvirtualcam.Camera(width=w, height=h, fps=fps, backend="obs") as cam:
            print(f"[vcam] Camera opened: {cam.device}", flush=True)
            first_deepfake = True
            while self._running:
                t = time.perf_counter()

                frame = self.buffer.get()
                if frame is not None:
                    if first_deepfake:
                        print(f"[vcam] First deepfake frame received! shape={frame.shape}", flush=True)
                        first_deepfake = False
                    # Resize only if dimensions differ (e.g. server returns different res)
                    if frame.shape[1] != w or frame.shape[0] != h:
                        frame = cv2.resize(frame, (w, h))
                    last_frame = frame

                cam.send(last_frame)

                elapsed = time.perf_counter() - t
                time.sleep(max(0.0, interval - elapsed))
