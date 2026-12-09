#!/bin/bash

cd /home/growatl/Desktop/soilMoisture

echo "=== System Boot: $(date) ==="

source venv/bin/activate

# Run python script using the activated environment
python main.py
