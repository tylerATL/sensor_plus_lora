#!/bin/bash

# Define the log file path
LOG_FILE="/home/growatl/Desktop/soilMoisture/lora_transmitter.log"

# Ensure the log directory exists
mkdir -p "$(dirname "$LOG_FILE")"

# Redirect standard output and standard error to append to the log file
exec >> "$LOG_FILE" 2>&1

echo "========================================="
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Script triggered."

# Navigate to directory and activate virtual environment
cd /home/growatl/Desktop/soilMoisture && source venv/bin/activate

# Strict 20 minutes (1200 seconds) of LoRa usage...
python send_data.py &
PY_PID=$!

TIMER=0
while [ $TIMER -lt 1200 ]; do
    if ! kill -0 $PY_PID 2>/dev/null; then
        echo "send_data.py finished processing cleanly."
        break
    fi
    sleep 5
    TIMER=$((TIMER + 5))
done

# Safety kill if the Python script hangs past 20 minutes
if kill -0 $PY_PID 2>/dev/null; then
    echo "WARNING: send_data.py timed out after 20 minutes. Forcing closure."
    kill -9 $PY_PID
fi

# Software first shutdown of the Lora HAT
python kill_lora.py

# Deactivate virtual environment safely
deactivate 2>/dev/null

# Schedule immediate shutdown to preserve battery (delayed by 1 minute for log flushing)
echo "Scheduling system shutdown in 1 minute to preserve battery."
sudo /sbin/shutdown +1 "Process loop complete. Shutting down."
