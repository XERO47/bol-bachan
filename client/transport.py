import struct
import threading
import time
from typing import Callable, Optional

import cv2
import numpy as np
import zmq

from config import Config
from frame_buffer import FrameBuffer


class ZMQTransport:
    """
    Two threads:
      send  — reads capture_buffer at target FPS, JPEG-encodes, pushes to server
      recv  — pulls processed frames from server, decodes, writes to output_buffer

    ZMQ_CONFLATE=1 on both sockets ensures only the latest message is kept.
    NOBLOCK on sends means we never stall if server is slow.
    """

    def __init__(
        self,
        capture_buffer: FrameBuffer,
        output_buffer: FrameBuffer,
        cfg: Config,
    ):
        self.capture_buffer = capture_buffer
        self.output_buffer = output_buffer
        self.cfg = cfg

        self._running = False
        self._send_thread: threading.Thread | None = None
        self._recv_thread: threading.Thread | None = None

        self._ctx: zmq.Context | None = None
        self._push: zmq.Socket | None = None
        self._pull: zmq.Socket | None = None

        # Live stats — written by recv thread, read by tray timer (GIL-safe tuple swap)
        self.stats: tuple[float, int] = (0.0, 0)   # (latency_ms, fps)
        self.on_stats: Optional[Callable[[float, int], None]] = None

        self._fps_count = 0
        self._fps_ts = 0.0

    # ------------------------------------------------------------------
    def start(self):
        self._running = True
        self._fps_ts = time.time()

        self._ctx = zmq.Context()

        self._push = self._ctx.socket(zmq.PUSH)
        self._push.setsockopt(zmq.CONFLATE, 1)
        self._push.setsockopt(zmq.SNDHWM, 1)
        self._push.connect(f"tcp://{self.cfg.server_ip}:{self.cfg.zmq_port_in}")

        self._pull = self._ctx.socket(zmq.PULL)
        self._pull.setsockopt(zmq.CONFLATE, 1)
        self._pull.setsockopt(zmq.RCVHWM, 1)
        self._pull.connect(f"tcp://{self.cfg.server_ip}:{self.cfg.zmq_port_out}")

        self._send_thread = threading.Thread(target=self._send_loop, daemon=True, name="zmq-send")
        self._recv_thread = threading.Thread(target=self._recv_loop, daemon=True, name="zmq-recv")
        self._send_thread.start()
        self._recv_thread.start()

    def stop(self):
        self._running = False
        if self._push:
            self._push.close(linger=0)
        if self._pull:
            self._pull.close(linger=0)
        if self._ctx:
            self._ctx.term()
        self._push = self._pull = self._ctx = None

    # ------------------------------------------------------------------
    def _send_loop(self):
        interval = 1.0 / self.cfg.output_fps
        quality = [cv2.IMWRITE_JPEG_QUALITY, self.cfg.jpeg_quality]

        while self._running:
            t = time.perf_counter()
            frame = self.capture_buffer.get()

            if frame is not None:
                ok, buf = cv2.imencode(".jpg", frame, quality)
                if ok:
                    # 8-byte timestamp prefix so recv can measure round-trip latency
                    header = struct.pack("d", time.time())
                    try:
                        self._push.send(header + buf.tobytes(), zmq.NOBLOCK)
                    except zmq.Again:
                        pass

            elapsed = time.perf_counter() - t
            time.sleep(max(0.0, interval - elapsed))

    def _recv_loop(self):
        recv_count = 0
        while self._running:
            try:
                data = self._pull.recv(zmq.NOBLOCK)
            except zmq.Again:
                time.sleep(0.001)
                continue

            recv_count += 1
            if recv_count == 1:
                print("[transport] First frame received from server!", flush=True)

            # Decode timestamp
            send_ts = struct.unpack("d", data[:8])[0]
            latency = (time.time() - send_ts) * 1000.0

            # Decode frame
            arr = np.frombuffer(data[8:], dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None:
                print(f"[transport] WARNING: failed to decode frame #{recv_count}", flush=True)
                continue

            # Convert BGR→RGB for pyvirtualcam
            self.output_buffer.update(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

            # FPS counter
            self._fps_count += 1
            now = time.time()
            if now - self._fps_ts >= 1.0:
                fps = self._fps_count
                self._fps_count = 0
                self._fps_ts = now
                self.stats = (latency, fps)
                if self.on_stats:
                    self.on_stats(latency, fps)
