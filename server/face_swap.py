"""
InsightFace pipeline — loads once, stays in GPU memory permanently.
Thread-safe: swap() can be called from the ZMQ loop.
"""
import threading
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import insightface
from insightface.app import FaceAnalysis

MODEL_DIR = Path(__file__).parent / "models"
INSWAPPER_PATH = MODEL_DIR / "inswapper_128.onnx"


class FaceSwapper:
    def __init__(self):
        self._lock = threading.Lock()
        self._source_embedding = None   # insightface Face object from source image
        self._ready = False

        # FaceAnalysis: detector + recogniser (buffalo_l runs on GPU via CUDA EP)
        self._app = FaceAnalysis(
            name="buffalo_l",
            root=str(MODEL_DIR),
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        self._app.prepare(ctx_id=0, det_size=(640, 640))

        # inswapper_128 — loaded once into GPU memory
        self._swapper = insightface.model_zoo.get_model(
            str(INSWAPPER_PATH),
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )

        print("[FaceSwapper] Models loaded.")

    # ------------------------------------------------------------------
    def set_source_face(self, image_bytes: bytes) -> tuple[bool, str]:
        """
        Called by FastAPI when user uploads a source face image.
        Extracts the largest face embedding and caches it.
        """
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return False, "Could not decode image"

        faces = self._app.get(img)
        if not faces:
            return False, "No face detected in source image"

        # Pick largest face by bounding box area
        source = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))

        with self._lock:
            self._source_embedding = source
            self._ready = True

        print(f"[FaceSwapper] Source face set. Detected {len(faces)} face(s).")
        return True, "Source face loaded"

    # ------------------------------------------------------------------
    def swap(self, frame: np.ndarray) -> Optional[np.ndarray]:
        """
        Detect faces in frame, swap each one with source face.
        Returns result frame, or None if no source face loaded or no face detected.
        """
        with self._lock:
            if not self._ready:
                return None
            source = self._source_embedding

        faces = self._app.get(frame)
        if not faces:
            return None

        result = frame.copy()
        for face in faces:
            result = self._swapper.get(result, face, source, paste_back=True)

        return result

    @property
    def is_ready(self) -> bool:
        with self._lock:
            return self._ready
