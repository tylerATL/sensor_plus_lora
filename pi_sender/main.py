#!/usr/bin/env python3

import time
from datetime import datetime
import csv
import os
import board
import busio
import adafruit_ads1x15
from adafruit_ads1x15 import ADS1115, ads1x15
from adafruit_ads1x15.analog_in import AnalogIn
from dotenv import load_dotenv

import send_data

def collect_readings(roll_len, roll_pause, **kwargs):
    """Collects readings and correctly averages them over roll_len iterations.
    param roll_len: int
    param roll_pause: float
    param **kwargs: dict{object}
    """
    moist_roll_dict = {key: {"value": 0.0, "voltage": 0.0} for key in kwargs}


    for _ in range(roll_len):
        for id, obj in kwargs.items():
            moist_roll_dict[id]["value"] += obj.value
            moist_roll_dict[id]["voltage"] += obj.voltage
        time.sleep(roll_pause)

    # Divide by roll_len to get average
    for id in kwargs:
        moist_roll_dict[id]["value"] = round(moist_roll_dict[id]["value"] / roll_len, 3)
        moist_roll_dict[id]["voltage"] = round(moist_roll_dict[id]["voltage"] / roll_len, 3)

    return moist_roll_dict

def convert_volt_to_percent(sensor_data):
    """Converts raw analog voltages into soil moisture percentages based on .env bounds."""
    for id in sensor_data:
        dry_volt = float(os.getenv(f"{id}_dry", 1.1))
        wet_volt = float(os.getenv(f"{id}_wet", 0.4))

        # Avoid division by zero if .env is missing or incorrect
        if dry_volt == wet_volt:
            sensor_data[id]["percent"] = 0.0
            continue

        # Standard calibration formula
        pct = ((dry_volt - sensor_data[id]["voltage"]) / (dry_volt - wet_volt))
	# Restrict be 0-100%
        sensor_data[id]["percent"] = round(max(0.0, min(pct, 1.0)), 2) * 100

    return sensor_data

def create_csv(filepath, columns):
    """Safely initializes the CSV file with headers if it doesn't exist."""
    if not os.path.exists(filepath):
        with open(filepath, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(columns)
    return filepath



columns = [
    "dt",
    "ch0_val", "ch0_volt", "ch0_pct",
    "ch1_val", "ch1_volt", "ch1_pct",
    "ch2_val", "ch2_volt", "ch2_pct",
    "ch3_val", "ch3_volt", "ch3_pct"
]
collection_limit=3

if __name__ == "__main__":
    load_dotenv()

    # Establish local file path without risking root directory writes
    csv_path = os.path.join(os.getcwd(), "data.csv")
    create_csv(csv_path, columns)

    # Setup hardware communication
    i2c_bus = board.I2C()
    ads = ADS1115(i2c_bus)

    # Modern CircuitPython syntax for ADS1115 pins
    chan0 = AnalogIn(ads, ads1x15.Pin.A0)
    chan1 = AnalogIn(ads, ads1x15.Pin.A1)
    chan2 = AnalogIn(ads, ads1x15.Pin.A2)
    chan3 = AnalogIn(ads, ads1x15.Pin.A3)

    print("Soil Moisture Logger Started. Press Ctrl+C to stop.")
    total_collection_count=0
    print("Sensors Warming")
    time.sleep(60)

    while total_collection_count<=collection_limit:
        try:
            #Collect and process metrics
            sensor_data = collect_readings(10, 2, chan0=chan0, chan1=chan1, chan2=chan2, chan3=chan3)
            sensor_data = convert_volt_to_percent(sensor_data)

            # Print status to terminal
            print(f"[{datetime.now().strftime('%H:%M:%S')}] " + 
                  ", ".join([f"{k}: {v['percent']}%" for k, v in sensor_data.items()]))

            # Extract nested metrics directly into a single array row
            row_data = [datetime.now().strftime("%d/%m/%Y %H:%M:%S")]
            for ch in ["chan0", "chan1", "chan2", "chan3"]:
                row_data.append(sensor_data[ch]["value"])
                row_data.append(sensor_data[ch]["voltage"])
                row_data.append(sensor_data[ch]["percent"])

            # Micro-footprint append via native CSV writer
            with open(csv_path, 'a', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(row_data)

            total_collection_count+=1

        except KeyboardInterrupt:
            print("\nMonitoring stopped by user.")
            break
        except Exception as e:
            print(f"Error encountered: {e}")
            time.sleep(10)

