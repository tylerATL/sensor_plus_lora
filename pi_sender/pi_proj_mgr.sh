#!/bin/bash

PROJECT_DIR="/home/growatl/Desktop/soilMoisture"
VENV="$PROJECT_DIR/venv/bin/python"
CRON_LOG="$PROJECT_DIR/cron_log.log"
LORA_LOG="$PROJECT_DIR/lora_transmitter.log"

echo "[$(date)] --- New System Boot ---" >> $CRON_LOG

echo "[$(date)] --- Moisture Probe Startup ---" >> $CRON_LOG 2>&1
$VENV $PROJECT_DIR/main.py >> $CRON_LOG 2>&1

echo "[$(date)] --- Launch Send-Receive Transmission Script ---" >> $CRON_LOG 2>&1
$VENV $PROJECT_DIR/send_data.py >> $LORA_LOG 2>&1

wait

echo "[$(date)] Sequential main & send_data scripts complete. Shutting down LoRa RF rails..." >> $CRON_LOG
$VENV $PROJECT_DIR/kill_lora.py >> $LORA_LOG 2>&1
sleep 2


# Force Linux to commit all changes to the disk storage and unmount files safely.
# This eliminates SD card corruption before we drop the physical power.
echo "[$(date)] Flushing RAM caches to storage drive..." >> $CRON_LOG
sync
sleep 2


echo "[$(date)] Scheduling password-free safety backup software shutdown (+2 minutes)..." >> $CRON_LOG
sudo /sbin/shutdown +1 "Hardware pulse bypass fallback mechanism initiated." &

# Hold the script open briefly to let the background command registers commit cleanly
sleep 5
