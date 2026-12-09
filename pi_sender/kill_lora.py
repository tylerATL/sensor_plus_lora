import time
import sys
import serial

print("Terminating LoRa Receiver Transmitter Functions")

if __name__=="__main__":

    try:
        ser=serial.Serial("/dev/ttyAMA0", baudrate=9600, timeout=1)
        print("Forcing sleep state")

        # Apparently this is a Waveshare shutdown hex.
        ser.write(b'\xC1\xC1\xC1')
        time.sleep(1)

        sys.exit(0)

    except Exception as e:

        print(f"Error trigger low-power state to LoRa: {e}")

        sys.exit(1)
