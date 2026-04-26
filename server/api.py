"""
FastAPI REST — management endpoints only.
- POST /source-face   upload source face image
- GET  /health        connection test + stats
- GET  /status        detailed status
"""
from fastapi import FastAPI, File, Header, HTTPException, UploadFile

app = FastAPI(title="DeepfakeCam Server", docs_url=None, redoc_url=None)

# Injected at startup by main.py
_swapper = None
_zmq_server = None
_auth_token = ""


def init(swapper, zmq_server, auth_token: str):
    global _swapper, _zmq_server, _auth_token
    _swapper = swapper
    _zmq_server = zmq_server
    _auth_token = auth_token


# ------------------------------------------------------------------
def _check_auth(x_token: str = ""):
    if _auth_token and x_token != _auth_token:
        raise HTTPException(status_code=401, detail="Unauthorized")


# ------------------------------------------------------------------
@app.get("/health")
async def health(x_token: str = Header(default="")):
    _check_auth(x_token)
    return {"status": "ok", "face_loaded": _swapper.is_ready if _swapper else False}


@app.get("/status")
async def status(x_token: str = Header(default="")):
    _check_auth(x_token)
    proc_ms, latency_ms, fps = _zmq_server.stats if _zmq_server else (0, 0, 0)
    return {
        "face_loaded": _swapper.is_ready if _swapper else False,
        "proc_ms": round(proc_ms, 1),
        "net_latency_ms": round(latency_ms, 1),
        "fps": fps,
    }


@app.post("/source-face")
async def upload_source_face(
    file: UploadFile = File(...),
    x_token: str = Header(default=""),
):
    _check_auth(x_token)

    try:
        image_bytes = await file.read()
        ok, msg = _swapper.set_source_face(image_bytes)
    except Exception:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="Internal error — check server logs")

    if not ok:
        raise HTTPException(status_code=422, detail=msg)

    return {"status": "ok", "message": msg}
