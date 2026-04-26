#!/bin/bash
# Run once on the GPU server (Ubuntu 22.04, Python 3.10, CUDA 12.1)
# chmod +x setup.sh && ./setup.sh

set -e

echo "==> Installing system deps..."
apt-get update -q && apt-get install -y -q libgl1 libglib2.0-0

echo "==> Installing Python packages..."
pip install --upgrade pip
pip install -r requirements.txt

echo "==> Downloading models..."
python download_models.py

echo ""
echo "==> Setup complete. Start server with:"
echo "    python main.py --token YOUR_SECRET_TOKEN"
