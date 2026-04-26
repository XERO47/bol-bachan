"""
Run once on the GPU server to download all required models.
    python download_models.py

Downloads:
  - buffalo_l   (face detection + recognition)  ~280MB  via insightface auto-download
  - inswapper_128.onnx                           ~540MB  from HuggingFace
"""
import os
from pathlib import Path

MODEL_DIR = Path(__file__).parent / "models"
MODEL_DIR.mkdir(exist_ok=True)

# ── buffalo_l via insightface ──────────────────────────────────────────
print("[1/2] Downloading buffalo_l (detection + recognition)...")
import insightface
from insightface.app import FaceAnalysis

app = FaceAnalysis(
    name="buffalo_l",
    root=str(MODEL_DIR),
    providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
)
app.prepare(ctx_id=0, det_size=(640, 640))
print("      buffalo_l ready.")

# ── inswapper_128 ──────────────────────────────────────────────────────
inswapper_path = MODEL_DIR / "inswapper_128.onnx"

if inswapper_path.exists():
    print("[2/2] inswapper_128.onnx already present, skipping.")
else:
    print("[2/2] Downloading inswapper_128.onnx (~540MB)...")
    import urllib.request

    url = "https://huggingface.co/ezioruan/inswapper_128.onnx/resolve/main/inswapper_128.onnx"
    tmp = inswapper_path.with_suffix(".tmp")

    def _progress(block_num, block_size, total_size):
        downloaded = block_num * block_size
        pct = min(100, downloaded * 100 // total_size) if total_size > 0 else 0
        print(f"\r      {pct}%  ({downloaded // 1_000_000}MB / {total_size // 1_000_000}MB)", end="", flush=True)

    urllib.request.urlretrieve(url, tmp, reporthook=_progress)
    print()
    tmp.rename(inswapper_path)
    print(f"      Saved to {inswapper_path}")

print("\n[Done] All models ready.")
