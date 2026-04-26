import json
import os
from pathlib import Path
from dataclasses import dataclass, asdict, field

APPDATA_DIR = Path(os.environ.get("APPDATA", ".")) / "DeepfakeCam"
CONFIG_FILE = APPDATA_DIR / "config.json"


@dataclass
class Config:
    server_ip: str = ""
    zmq_port_in: int = 5555
    zmq_port_out: int = 5556
    api_port: int = 8000
    process_resolution: str = "480p"
    output_fps: int = 25
    jpeg_quality: int = 85
    source_face_path: str = ""
    auth_token: str = ""
    start_with_windows: bool = False
    webcam_index: int = 0


def load_config() -> Config:
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE) as f:
                data = json.load(f)
            valid = {k: v for k, v in data.items() if k in Config.__dataclass_fields__}
            return Config(**valid)
        except Exception:
            pass
    return Config()


def save_config(cfg: Config):
    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(asdict(cfg), f, indent=2)
