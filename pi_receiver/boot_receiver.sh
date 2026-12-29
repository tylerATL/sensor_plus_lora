#!/bin/bash

PROJ_DIR="/home/growatl/nm_project/pi_receiver"
VENV="$PROJ_DIR/venv/bin/python"
LOG_FILE="$PROJ_DIR/boot_debug.log"

echo "[$(date)] --New Boot--" >> $LOG_FILE

echo "[$(date)] --Receiver Intializing--"
$VENV $PROJ_DIR/receive_data.py >> $LOG_FILE 2>&1

wait


