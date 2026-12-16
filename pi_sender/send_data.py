import time
import sys
from pathlib import Path
import os
import subprocess
import stat
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import sx126x

# Initialize Pi Zero at Address 10, Max Power 22, 915MHz over /dev/ttyAMA0
node = sx126x.sx126x(serial_num="/dev/ttyAMA0", freq=915, addr=10, power=22, rssi=True, air_speed=2400, relay=False)

def replace_queue(file_path, lines):
    """Atomically replace the sender queue while preserving its file permissions."""
    file_path = Path(file_path)
    temp_path = None
    try:
        file_mode = stat.S_IMODE(file_path.stat().st_mode)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=file_path.parent, delete=False
        ) as temp_file:
            temp_path = temp_file.name
            temp_file.writelines(lines)
            temp_file.flush()
            os.fsync(temp_file.fileno())

        os.chmod(temp_path, file_mode)
        os.replace(temp_path, file_path)
    except OSError:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
        raise


def remove_first_line(file_path):
    """Remove the head of the sender queue after its ACK is received."""
    with open(file_path, "r", encoding="utf-8") as queue_file:
        lines = queue_file.readlines()
    replace_queue(file_path, lines[1:])


def rotate_first_line(file_path):
    """Move a failed row to the tail so later rows get a transmission attempt."""
    with open(file_path, "r", encoding="utf-8") as queue_file:
        lines = queue_file.readlines()
    if lines:
        replace_queue(file_path, lines[1:] + lines[:1])

def normalize_received_text(raw_data):
    """Convert the radio library's byte-string representation to plain text."""
    if raw_data is None:
        return ""

    text = str(raw_data).strip()
    if text.startswith("b'") and text.endswith("'"):
        return text[2:-1]
    if text.startswith('b"') and text.endswith('"'):
        return text[2:-1]
    return text

def send_and_advance(row_string, file_path):
    """
    Attempts transmission of a single data row up to 3 times.
    Waits up to 4 seconds per attempt for an 'ACK' signature from the Pi 4B.
    Drops the row on success. Preserves the row on total failure.
    """
    target_addr = 20
    offset_frequency = 915 - (850 if 915 > 850 else 410)
    clean_row = row_string.strip()

    if not clean_row:
        # If it's a completely empty line, strip it from disk immediately and move on
        remove_first_line(file_path)
        return True

    encoded_payload = clean_row.encode('utf-8')
    packet = (
        bytes([target_addr >> 8, target_addr & 0xff, offset_frequency]) +
        bytes([node.addr >> 8, node.addr & 0xff, node.offset_freq]) +
        encoded_payload
    )

    # Implement Robust Data Transmission Protocol: 3 Attempts Max
    MAX_ATTEMPTS = 3
    ACK_TIMEOUT = 4.0  # Seconds to wait for verifying handshake signal

    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"Transmission Attempt {attempt}/{MAX_ATTEMPTS} for row: {clean_row}")
        
        try:
            # Clear old serial driver noise fragments before blasting output
            if hasattr(node, 'serial_n') and hasattr(node.serial_n, 'flushInput'):
                node.serial_n.flushInput()
                
            node.send(packet)
            
            # Listen actively for the incoming ACK signal within the 2-second threshold
            start_wait = time.time()
            while time.time() - start_wait < ACK_TIMEOUT:
                # Trigger library read routine
                raw_data = node.receive()
                
                # Only delete this row when the receiver echoes it exactly.
                expected_ack = f"ACK:{clean_row}"
                received_text = normalize_received_text(raw_data)
                packet_text = normalize_received_text(getattr(node, 'packet_string', ''))

                if received_text == expected_ack or packet_text == expected_ack:
                    print(f"--> ACK RECEIVED on attempt {attempt}. Row transmitted successfully.")
                    remove_first_line(file_path)
                    time.sleep(1.0)
                    return True
                
                time.sleep(0.05)  # Quick slice pause to yield CPU load
                
            print(f"Attempt {attempt} timed out waiting for ACK.")
            
        except Exception as hardware_err:
            print(f"Hardware channel error on attempt {attempt}: {hardware_err}")
            
        # Short airwave stabilization break before trying again
        time.sleep(1.0)

    # If the code reaches here, all 3 attempts failed completely
    print(f"CRITICAL: 3 unsuccessful attempts reached. Preserving row in data.csv for next boot cycle.")
    return False

def transmit_status_feedback(status_string):
    """Flips back to TX briefly to report script outcome directly to the base station."""
    target_addr = 20
    offset_frequency = 915 - (850 if 915 > 850 else 410)
    encoded_payload = status_string.encode('utf-8')
    packet = (
        bytes([target_addr >> 8, target_addr & 0xff, offset_frequency]) +
        bytes([node.addr >> 8, node.addr & 0xff, node.offset_freq]) +
        encoded_payload
    )
    print(f"Sending feedback token to Pi 4B: {status_string}")
    # Broadcast multiple bursts to ensure base station catches it across air gaps
    for _ in range(4):
        node.send(packet)
        time.sleep(0.3)

if __name__ == "__main__":
    print("======================================================")
    print("Starting Dual-Phase Solar Telemetry & Calibration Daemon...")
    csv_file_path = '/home/growatl/Desktop/soilMoisture/pi_sender/data.csv'

    if not os.path.exists(csv_file_path):
        print(f"Error: {csv_file_path} file not found.")
        sys.exit(1)

    # Track absolute script initiation timestamp
    script_start_time = time.time()

    # Timing Intervals
    FIVE_MINUTES = 300       # Phase 1 transmission runtime length (seconds)
    TOTAL_RUN_TIME = 1200    # Total script runtime window: 5 min TX + 15 min RX = 20 min (seconds)

    # ----------------------------------------------------
    # PHASE 1: UNINTERRUPTED TRANSMISSION TIME (FIRST 5 MIN)
    # ----------------------------------------------------
    print("PHASE 1: Entering 5-minute uninterrupted transmission window...")

    while time.time() - script_start_time < FIVE_MINUTES:
        with open(csv_file_path, mode='r', encoding='utf-8') as file:
            lines = file.readlines()

        if not lines:
            print("Telemetry queue completely empty. Waiting out transmission window...")
            time.sleep(5)
            continue

        # Try the queue head; failed rows are rotated so others get a turn.
        current_row = lines[0]

        # Process the row across the 3-attempt interlock protocol.
        if not send_and_advance(current_row, csv_file_path):
            print("No ACK after 3 attempts. Preserving row and trying the next queued row.")
            rotate_first_line(csv_file_path)

    # ----------------------------------------------------
    # PHASE 2: EXCLUSIVE COMMAND LISTENING STATE (NEXT 15 MIN)
    # ----------------------------------------------------
    print("PHASE 1 Complete. Switching radio registers to exclusive RX Listening Mode.")
    print("Monitoring for remote configuration flags from Pi 4B Base Station...")

    while time.time() - script_start_time < TOTAL_RUN_TIME:
        serial_has_data = False
        try:
            if hasattr(node, 'serial_n') and node.serial_n.in_waiting > 0:
                serial_has_data = True
        except Exception:
            serial_has_data = True

        if serial_has_data:
            # HARDWARE UART FIX: Wait 150ms for the over-the-air multi-burst packet to fully compile.
            time.sleep(0.15)

            try:
                # Trigger the library read routine safely
                raw_data = node.receive()

                # Universal interception block catches string outcomes cleanly
                combined_inspect = (str(raw_data) + " " + str(getattr(node, 'packet_string', ''))).upper()

                if "DRY" in combined_inspect or "CALIBRATE_DRY" in combined_inspect:
                    print("--> MATCH FOUND: Intercepted remote DRY sensor calibration request!")
                    print("CRITICAL: Executing remote DRY sensor calibration routine...")

                    result = subprocess.run(["/home/growatl/Desktop/soilMoisture/venv/bin/python",
                                             "/home/growatl/Desktop/soilMoisture/calibrate_dry.py"])

                    if result.returncode == 0:
                        transmit_status_feedback("STATUS_DRY_SUCCESS")
                    else:
                        transmit_status_feedback(f"STATUS_DRY_FAIL_CODE_{result.returncode}")

                    print("Reverting back to RX command listening mode...")

                elif "WET" in combined_inspect or "CALIBRATE_WET" in combined_inspect:
                    print("--> MATCH FOUND: Intercepted remote WET sensor calibration request!")
                    print("CRITICAL: Executing remote WET sensor calibration routine...")

                    result = subprocess.run(["/home/growatl/Desktop/soilMoisture/venv/bin/python",
                                             "/home/growatl/Desktop/soilMoisture/calibrate_wet.py"])

                    if result.returncode == 0:
                        transmit_status_feedback("STATUS_WET_SUCCESS")
                    else:
                        transmit_status_feedback(f"STATUS_WET_FAIL_CODE_{result.returncode}")

                    print("Reverting back to RX command listening mode...")

            except Exception as parse_err:
                print(f"Command execution block error: {parse_err}")

        time.sleep(0.1) # Rapid sampling check loop

    print("20-Minute wake cycle expired safely. Relinquishing ports for hardware shutdown system.")
