# BOL BACHAN

Real-time deepfake/face-swap virtual camera. Client (tray app) + Server (ZMQ + face_swap model).

## Setup

### Server
```bash
cd server
pip install -r requirements.txt
python download_models.py
python main.py
```

### Client
```bash
cd client
pip install -r requirements.txt
python main.py
```

Client creates a virtual camera that feeds deepfaked video from server.
