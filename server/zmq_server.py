"""
ZMQ processing loop — runs in its own thread.

PULL port 5555  ← receives JPEG frames from client
PUSH port 5556  → sends processed JPEG frames back

ZMQ_CONFLATE=1 on PULL: always processes freshest frame, drops stale queue.
NOBLOCK on PUSH:         never stalls if client is slow.
"""
import struct
import threading
import time
from typing import Optional

import cv2
import numpy as np
import zmq

from face_swap import FaceSwapper


class ZMQServer:
    def __init__(
        self,
        swapper: FaceSwapper,
        pull_port: int = 5555,
        push_port: int = 5556,
        jpeg_quality: int = 85,
        auth_token: str = "",
    ):
        self._swapper = swapper
        self._pull_port = pull_port
        self._push_port = push_port
        self._quality = [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality]
        self._auth_token = auth_token

        self._running = False
        self._thread: Optional[threading.Thread] = None

        # Stats (written by loop thread, read by FastAPI — GIL-safe tuple swap)
        self.stats: tuple[float, float, int] = (0.0, 0.0, 0)  # (proc_ms, latency_ms, fps)
        self._fps_count = 0
        self._fps_ts = 0.0

    # ------------------------------------------------------------------
    def start(self):
        self._running = True
        self._fps_ts = time.time()
        self._thread = threading.Thread(target=self._run, daemon=True, name="zmq-server")
        self._thread.start()
        print(f"[ZMQ] Listening on PULL:{self._pull_port}  PUSH:{self._push_port}")

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)

    # ------------------------------------------------------------------
    def _run(self):
        ctx = zmq.Context()

        pull = ctx.socket(zmq.PULL)
        pull.setsockopt(zmq.CONFLATE, 1)    # keep only latest frame
        pull.setsockopt(zmq.RCVHWM, 1)
        pull.bind(f"tcp://*:{self._pull_port}")

        push = ctx.socket(zmq.PUSH)
        push.setsockopt(zmq.CONFLATE, 1)
        push.setsockopt(zmq.SNDHWM, 1)
        push.bind(f"tcp://*:{self._push_port}")

        while self._running:
            # Non-blocking recv — poll so we can check _running
            try:
                data = pull.recv(zmq.NOBLOCK)
            except zmq.Again:
                time.sleep(0.001)
                continue

            recv_ts = time.time()

            # --- Decode timestamp (8 bytes) + JPEG ---
            send_ts = struct.unpack("d", data[:8])[0]
            latency_in = (recv_ts - send_ts) * 1000.0

            arr = np.frombuffer(data[8:], dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None:
                continue

            # --- Face swap ---
            t_proc = time.perf_counter()
            result = self._swapper.swap(frame)
            proc_ms = (time.perf_counter() - t_proc) * 1000.0

            if result is None:
                # No source face loaded or no face detected — send original back
                # so client doesn't freeze on first launch before face is uploaded
                result = frame

            # --- Encode + send ---
            ok, buf = cv2.imencode(".jpg", result, self._quality)
            if not ok:
                continue

            header = struct.pack("d", send_ts)   # preserve original send_ts for round-trip calc
            try:
                push.send(header + buf.tobytes(), zmq.NOBLOCK)
            except zmq.Again:
                pass

            # --- Stats ---
            self._fps_count += 1
            now = time.time()
            if now - self._fps_ts >= 1.0:
                fps = self._fps_count
                self._fps_count = 0
                self._fps_ts = now
                self.stats = (proc_ms, latency_in, fps)
                print(
                    f"[ZMQ] proc={proc_ms:.1f}ms  net_in={latency_in:.1f}ms  fps={fps}  "
                    f"face_ready={self._swapper.is_ready}"
                )

        pull.close()
        push.close()
        ctx.term()
