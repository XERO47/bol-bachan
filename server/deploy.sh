#!/bin/bash
# ============================================================
#  DeepfakeCam — One-shot GPU server deploy + start
#  Usage:  bash deploy.sh <SERVER_IP> [TOKEN]
#
#  Examples:
#    bash deploy.sh 216.48.185.35
#    bash deploy.sh 216.48.185.35 mysecrettoken
# ============================================================

set -e

SERVER_IP="${1}"
TOKEN="${2:-deepfake123}"
REMOTE_DIR="/home/jovyan/deepfakecam"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Validate ────────────────────────────────────────────────
if [[ -z "$SERVER_IP" ]]; then
    echo "Usage: bash deploy.sh <SERVER_IP> [TOKEN]"
    exit 1
fi

SSH="ssh -o StrictHostKeyChecking=no -o ConnectTimeout=15 root@${SERVER_IP}"
SCP="scp -o StrictHostKeyChecking=no"

echo ""
echo "============================================================"
echo "  DeepfakeCam Server Deploy"
echo "  Target : root@${SERVER_IP}"
echo "  Token  : ${TOKEN}"
echo "  Remote : ${REMOTE_DIR}"
echo "============================================================"
echo ""

# ── 1. Test connectivity ────────────────────────────────────
echo "[1/7] Testing SSH connection..."
$SSH "echo '  OK: connected to remote server'"

# ── 2. Upload server files ──────────────────────────────────
echo ""
echo "[2/7] Uploading server files..."
$SSH "mkdir -p ${REMOTE_DIR}"
$SCP \
    "${SCRIPT_DIR}/requirements.txt" \
    "${SCRIPT_DIR}/face_swap.py" \
    "${SCRIPT_DIR}/zmq_server.py" \
    "${SCRIPT_DIR}/api.py" \
    "${SCRIPT_DIR}/main.py" \
    "${SCRIPT_DIR}/download_models.py" \
    "${SCRIPT_DIR}/watchdog.sh" \
    "root@${SERVER_IP}:${REMOTE_DIR}/"
$SSH "chmod +x ${REMOTE_DIR}/watchdog.sh"
echo "  OK: files uploaded"

# ── 3. System dependencies ──────────────────────────────────
echo ""
echo "[3/7] Installing system dependencies..."
$SSH "bash -s" << 'SYSDEPS'
    apt-get install -y -q libgl1 libglib2.0-0 2>&1 | tail -1

    if ldconfig -p | grep -q libcudnn.so.9; then
        echo "  cuDNN 9 already installed"
    else
        echo "  Adding NVIDIA repo and installing cuDNN 9..."
        # Try direct install first (repo may already be configured)
        apt-get update -q 2>&1 | tail -1
        apt-get install -y -q libcudnn9-cuda-12 2>&1 | tail -1 || {
            # Add NVIDIA keyring and retry
            wget -q https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2204/x86_64/cuda-keyring_1.1-1_all.deb -O /tmp/cuda-keyring.deb
            dpkg -i /tmp/cuda-keyring.deb
            apt-get update -q 2>&1 | tail -1
            apt-get install -y -q libcudnn9-cuda-12 2>&1 | tail -1
        }
        ldconfig -p | grep -q libcudnn.so.9 && echo "  cuDNN 9 installed" || echo "  WARNING: cuDNN 9 install failed"
    fi
SYSDEPS
echo "  OK: system deps done"

# ── 4. Python packages ──────────────────────────────────────
echo ""
echo "[4/7] Installing Python packages..."
$SSH "pip install -q -r ${REMOTE_DIR}/requirements.txt 2>&1 | grep -E 'Successfully|already|ERROR' | head -5"
echo "  OK: Python packages ready"

# ── 5. Download models ──────────────────────────────────────
echo ""
echo "[5/7] Checking / downloading models (~800MB on first run)..."
$SSH "bash -s" << MODELS
    INSWAPPER="${REMOTE_DIR}/models/inswapper_128.onnx"
    BUFFALO="${REMOTE_DIR}/models/models/buffalo_l/w600k_r50.onnx"
    if [ -f "\$INSWAPPER" ] && [ -f "\$BUFFALO" ]; then
        echo "  Models already present, skipping download"
    else
        echo "  Downloading models (~2 min)..."
        cd ${REMOTE_DIR} && python3 download_models.py 2>&1 | grep -E "\[|Done|Error|Traceback" | head -10
    fi
MODELS
echo "  OK: models ready"

# ── 6. Kill any existing instance ───────────────────────────
echo ""
echo "[6/7] Stopping any existing server instance..."
$SSH "ps aux | grep -E 'watchdog|python3 main' | grep -v grep | awk '{print \$2}' | xargs kill -9 2>/dev/null; sleep 1; echo '  Done'"

# ── 7. Start watchdog ────────────────────────────────────────
echo ""
echo "[7/7] Starting server with watchdog..."
$SSH "bash -s" << STARTSERVER
    > /home/jovyan/deepfakecam/server.log
    export DEEPFAKE_TOKEN="${TOKEN}"
    nohup env DEEPFAKE_TOKEN="${TOKEN}" /home/jovyan/deepfakecam/watchdog.sh > /dev/null 2>&1 &
    echo \$! > /home/jovyan/deepfakecam/watchdog.pid
    echo "  Watchdog PID: \$(cat /home/jovyan/deepfakecam/watchdog.pid)"
STARTSERVER

# ── Wait for API ─────────────────────────────────────────────
echo ""
echo "  Waiting for server to load models (~20s)..."
for i in $(seq 1 24); do
    sleep 5
    STATUS=$(curl -s --max-time 3 "http://${SERVER_IP}:8000/health" -H "x-token: ${TOKEN}" 2>/dev/null || echo "")
    if echo "$STATUS" | grep -q "ok"; then
        FACE=$(echo "$STATUS" | python3 -c 'import sys,json; print(json.load(sys.stdin)["face_loaded"])' 2>/dev/null || echo "unknown")
        echo ""
        echo "============================================================"
        echo "  SERVER IS LIVE"
        echo ""
        echo "  IP    : ${SERVER_IP}"
        echo "  Token : ${TOKEN}"
        echo "  Ports : ZMQ 5555/5556   API 8000"
        echo "  Face  : ${FACE}"
        echo ""
        echo "  Health : http://${SERVER_IP}:8000/health"
        echo "  Logs   : ssh root@${SERVER_IP} 'tail -f ${REMOTE_DIR}/server.log'"
        echo "============================================================"
        exit 0
    fi
    echo "  Still loading... (${i}/24)"
done

echo ""
echo "  Timed out. Checking logs..."
$SSH "tail -20 ${REMOTE_DIR}/server.log"
exit 1
