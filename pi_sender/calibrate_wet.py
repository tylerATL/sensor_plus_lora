#!/usr/bin/env python3

import time 
from datetime import datetime 
import os 
import board 
import busio 
from adafruit_ads1x15 import ADS1115, ads1x15 
from adafruit_ads1x15.analog_in import AnalogIn 
from dotenv import load_dotenv, set_key 
from main import collect_readings # (roll_len, roll_pause, **kwargs)
import logging



if __name__ == "__main__":

    load_dotenv(override=True)

    # Setup hardware communication
    i2c_bus = board.I2C()
    ads = ADS1115(i2c_bus)

    chan0 = AnalogIn(ads, ads1x15.Pin.A0)
    chan1 = AnalogIn(ads, ads1x15.Pin.A1)
    chan2 = AnalogIn(ads, ads1x15.Pin.A2)
    chan3 = AnalogIn(ads, ads1x15.Pin.A3)

    logging.basicConfig(
        filename=r'/home/growatl/Desktop/soilMoisture/cron_log.log/',
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    try:

        sensor_data = collect_readings(10, 1.0, chan0=chan0, chan1=chan1, chan2=chan2, chan3=chan3)


        for ch in ["chan0", "chan1", "chan2", "chan3"]:

            if (sensor_data[ch]["voltage"] > 0.6):
                set_key(".env",f"{ch}_wet",str(sensor_data[ch]["voltage"]))
                logging.log(logging.INFO, f"\nNew Wet Calibration value: {ch} from {os.getenv(f'{ch}_wet')} to {sensor_data[ch]['voltage']}")

    except KeyboardInterrupt:
        print("\nCalibration stopped by user.")

    except Exception as e:
        print(f"Error encountered: {e}")
        time.sleep(10)
