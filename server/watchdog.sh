#!/bin/bash
# DeepfakeCam server watchdog — auto-restarts on crash
# Started by deploy.sh, do not edit TOKEN/DIR manually

DIR=/home/jovyan/deepfakecam
LOG=$DIR/server.log

echo "[watchdog] Started at $(date)" >> $LOG

while true; do
    echo "[watchdog] Launching server at $(date)" >> $LOG
    cd $DIR && python3 -u main.py --token "$DEEPFAKE_TOKEN" >> $LOG 2>&1
    EXIT=$?
    echo "[watchdog] Server exited with code $EXIT at $(date)" >> $LOG
    if [ $EXIT -eq 0 ]; then
        echo "[watchdog] Clean exit, not restarting" >> $LOG
        break
    fi
    echo "[watchdog] Restarting in 5s..." >> $LOG
    sleep 5
done
