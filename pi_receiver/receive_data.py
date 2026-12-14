"""
Pi 4B LoRa receiver for telemetry rows sent by the Pi Zero.

Responsibilities:
- Receive LoRa packets.
- Validate and normalize telemetry text.
- Append valid data to data.csv.
- Send ACK back to the Pi Zero after receiving a payload.
- Prevent duplicate telemetry within a short time window.
"""

import os
import sys
import time
from pathlib import Path

# Add the repository's common directory so sx126x.py can be imported.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import sx126x


# Initialize the LoRa radio attached to the Pi 4B.
# Address 20 identifies this receiver. The sender uses address 10.
node = sx126x.sx126x(
    serial_num="/dev/ttyS0",
    freq=915,
    addr=20,
    power=22,
    rssi=True,
    air_speed=2400,
    relay=False
)

print("Pi 4B background service active. Listening on 915MHz...")


# Payloads waiting to be written to disk.
# Using memory_cache reduces SD-card writes.
memory_cache = []

# Flush this cache every five minutes.
FLUSH_INTERVAL = 300
last_flush_time = time.time()

# Resolve file locations relative to this Python file.
DATA_FILE = Path(__file__).resolve().with_name("data.csv")
ERROR_FILE = Path(__file__).resolve().with_name("receiver_errors.log")

# Dictionary format:
# { "payload text": unix_timestamp_when_received }
# This is used to ignore immediate duplicate retransmissions.
recent_payloads = {}
DEDUPLICATION_WINDOW = 30  # Seconds


def normalize_payload(raw_data):
    """
    Convert the radio library's return value into plain CSV text.

    The library can return a value such as:
        "b'dt,ch0_val,ch0_volt'"

    This function removes the surrounding byte-string syntax and whitespace.
    """
    if raw_data is None:
        return ""

    text = str(raw_data).strip()

    # Remove Python byte-string wrappers.
    if text.startswith("b'") and text.endswith("'"):
        text = text[2:-1]
    elif text.startswith('b"') and text.endswith('"'):
        text = text[2:-1]

    # Strip newline representations and surrounding whitespace.
    text = text.replace("\\r", "").replace("\\n", "").strip()

    return text


def valid_payload(payload):
    """
    Confirm that the packet looks like a telemetry row or telemetry header.

    A valid row/header must contain 13 comma-separated fields.

    Header:
        dt,ch0_val,ch0_volt,...,ch3_pct

    Data row:
        date,time,value,voltage,percent,...
    """
    if not payload:
        return False

    # A CSV split turns "a,b,c" into ["a", "b", "c"].
    fields = payload.split(",")

    if len(fields) != 13:
        return False

    # A system terminal fragment might contain a comma but would not
    # contain the expected "dt" or timestamp field structure.
    if "message is" in payload.lower():
        return False

    return True


def send_ack(payload):
    """
    Send the acknowledged telemetry row back to the Pi Zero.

    Multiple short transmissions reduce the chance that an ACK is lost
    due to radio timing or interference.
    """
    target_addr = 10

    # Convert 915MHz into the offset expected by this radio library.
    offset_frequency = 915 - (850 if 915 > 850 else 410)

    # Build the target-addressed radio packet.
    packet = (
        bytes([target_addr >> 8, target_addr & 0xff, offset_frequency])
        + bytes([node.addr >> 8, node.addr & 0xff, node.offset_freq])
        + b"ACK:" + payload.encode("utf-8")
    )

    try:
        # Clear stale bytes before changing from receive mode to transmit mode.
        if hasattr(node, "ser"):
            node.ser.flushInput()

        # Send the ACK three times.
        for _ in range(3):
            node.send(packet)
            time.sleep(0.15)

        print(f"ACK sent to Pi Zero for row: {payload}")

    except Exception as error:
        print(f"Failed to send ACK: {error}")


def flush_cache_to_disk():
    """
    Write cached telemetry rows to data.csv and clear the cache.

    os.fsync() requests that the operating system physically flush
    the file contents instead of leaving them only in memory.
    """
    global memory_cache, last_flush_time

    # Reset the timer even when there is no data to write.
    if not memory_cache:
        last_flush_time = time.time()
        return

    try:
        with DATA_FILE.open("a", encoding="utf-8") as data_file:
            for cached_row in memory_cache:
                data_file.write(cached_row + "\n")

            data_file.flush()
            os.fsync(data_file.fileno())

        memory_cache.clear()
        last_flush_time = time.time()

    except Exception as file_error:
        # Avoid crashing the background receiver if disk writing fails.
        with ERROR_FILE.open("a", encoding="utf-8") as error_file:
            error_file.write(
                f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                f"Disk flush error: {file_error}\n"
            )


try:
    while True:
        # node.receive() waits by checking the radio UART buffer.
        raw_data = node.receive()

        if raw_data:
            payload = normalize_payload(raw_data)

            if valid_payload(payload):
                now = time.time()

                # Remove duplicates from the dictionary after the window expires.
                # A dictionary comprehension creates a new dictionary containing
                # only entries younger than DEDUPLICATION_WINDOW.
                recent_payloads = {
                    row: timestamp
                    for row, timestamp in recent_payloads.items()
                    if now - timestamp < DEDUPLICATION_WINDOW
                }

                if payload not in recent_payloads:
                    fields = payload.split(",")

                    # Do not cache repeated CSV headers.
                    if fields[0].strip().lower() != "dt":
                        memory_cache.append(payload)

                    recent_payloads[payload] = now
                    print(f"Received telemetry: {payload}")
                else:
                    print("Duplicate telemetry packet received.")

                # ACK valid telemetry and retransmitted duplicates.
                # This tells the sender it can remove the row from data.csv.
                send_ack(payload)

        # Periodically flush cached telemetry instead of writing every row
        # to the SD card immediately.
        if time.time() - last_flush_time >= FLUSH_INTERVAL:
            flush_cache_to_disk()

        # Yield the CPU briefly and keep UART polling responsive.
        time.sleep(0.01)

except KeyboardInterrupt:
    # Allow a normal Ctrl+C shutdown without a traceback.
    pass

finally:
    # A final disk flush ensures cached telemetry is not lost during
    # a service shutdown or KeyboardInterrupt.
    if memory_cache:
        try:
            with DATA_FILE.open("a", encoding="utf-8") as data_file:
                for cached_row in memory_cache:
                    data_file.write(cached_row + "\n")

                data_file.flush()
                os.fsync(data_file.fileno())

        except Exception:
            pass
