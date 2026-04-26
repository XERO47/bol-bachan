"""
Entry point for the GPU server.

Usage:
    python main.py
    python main.py --token mysecrettoken
    python main.py --pull-port 5555 --push-port 5556 --api-port 8000
"""
import argparse
import threading
import uvicorn

from face_swap import FaceSwapper
from zmq_server import ZMQServer
import api


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--pull-port", type=int, default=5555)
    p.add_argument("--push-port", type=int, default=5556)
    p.add_argument("--api-port", type=int, default=8000)
    p.add_argument("--jpeg-quality", type=int, default=85)
    p.add_argument("--token", type=str, default="")
    return p.parse_args()


def main():
    args = parse_args()

    print("[Server] Loading models (this takes ~30s on first run)...")
    swapper = FaceSwapper()

    zmq_srv = ZMQServer(
        swapper=swapper,
        pull_port=args.pull_port,
        push_port=args.push_port,
        jpeg_quality=args.jpeg_quality,
        auth_token=args.token,
    )

    api.init(swapper, zmq_srv, args.token)

    zmq_srv.start()
    print("[Server] ZMQ loop running.")
    print(f"[Server] API at http://0.0.0.0:{args.api_port}")
    print("[Server] Waiting for client to connect...")

    uvicorn.run(
        api.app,
        host="0.0.0.0",
        port=args.api_port,
        log_level="warning",
    )


if __name__ == "__main__":
    main()
