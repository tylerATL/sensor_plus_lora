import time
import sys
import os
import sx126x

# Initialize Pi 4B at Address 20, Max Power 22, 915MHz
node = sx126x.sx126x(serial_num="/dev/ttyS0", freq=915, addr=20, power=22, rssi=True, air_speed=2400, relay=False)

def transmit_command(command_string, target_addr=10):
    offset_frequency = 915 - (850 if 915 > 850 else 410)
    encoded_payload = command_string.encode('utf-8')
    packet = (
        bytes([target_addr >> 8, target_addr & 0xff, offset_frequency]) + 
        bytes([node.addr >> 8, node.addr & 0xff, node.offset_freq]) + 
        encoded_payload
    )
    print(f"Transmitting command token [{command_string}] across 915MHz airwaves...")
    for _ in range(3):
        node.send(packet)
        time.sleep(0.5)

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1].lower() not in ['dry', 'wet']:
        print("Usage: python3 send_cmd.py [dry|wet]")
        sys.exit(1)
        
    cmd_type = sys.argv[1].lower()

    # SMART WINDOW CHECK: Check when our local data.csv file was last modified by the incoming stream
    data_file_path = "data.csv"
    if os.path.exists(data_file_path):
        last_packet_time = os.path.getmtime(data_file_path)
        seconds_since_last_packet = time.time() - last_packet_time
        
        # If the receiver logged data rows from the Pi Zero less than 5 minutes (300 seconds) ago,
        # we know for a fact the Pi Zero is still in its uninterrupted transmit window (and is deaf)
        if seconds_since_last_packet < 300:
            print("\n=======================================================")
            print("WARNING: Cannot calibrate sensors while data is being transmitted!")
            print(f"Telemetry stream was active {int(seconds_since_last_packet)}s ago.")
            print("Please wait until the 5-minute data burst wraps up before running.")
            print("=======================================================\n")
            sys.exit(1)

    # If the channel has been silent for more than 5 minutes, proceed cleanly
    if cmd_type == 'dry':
        transmit_command("CMD_CALIBRATE_DRY")
    elif cmd_type == 'wet':
        transmit_command("CMD_CALIBRATE_WET")
        
    print("Action processed successfully.")
