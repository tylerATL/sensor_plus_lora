import time
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import sx126x

# Initialize Pi 4B (Address 20, Max Power 22, 915MHz)
node = sx126x.sx126x(serial_num="/dev/ttyS0", freq=915, addr=20, power=22, rssi=True, air_speed=2400, relay=False)

print("Pi 4B background service active. Listening on 915MHz...")

# Global cache list to safely aggregate metrics in memory
memory_cache = []

# Flush tracking timers (5 minutes = 300 seconds)
FLUSH_INTERVAL = 300
last_flush_time = time.time()

def flush_cache_to_disk():
    global memory_cache, last_flush_time
    if not memory_cache:
        last_flush_time = time.time()
        return

    try:
        with open("data.csv", "a", encoding="utf-8") as f:
            for cached_row in memory_cache:
                f.write(cached_row + "\n")
            f.flush()
            os.fsync(f.fileno()) # Force write to physical SD cells
            
        memory_cache.clear()
        last_flush_time = time.time()
    except Exception as file_err:
        # If running in background, write errors safely to a backup log file
        with open("receiver_errors.log", "a") as err_f:
            err_f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Disk flush error: {file_err}\n")

try:
    while True:
        raw_data = node.receive()
        if raw_data:
            try:
                # Isolate raw text string
                csv_line = str(raw_data).strip()
                
                if csv_line:
                    # Remove literal byte wrappers safely without touching digits
                    if csv_line.startswith("b'"):
                        csv_line = csv_line[2:]
                    if csv_line.endswith("'"):
                        csv_line = csv_line[:-1]
                        
                    csv_line = csv_line.strip()
                    
                    # FILTER & VALIDATION:
                    # Background ports catch power-on clicks or text terminal fragments.
                    # Ensure it contains columns, has length, and does NOT contain system boot garbage.
                    if ',' in csv_line and len(csv_line) > 20 and "message is" not in csv_line:
                        memory_cache.append(csv_line)
                        
            except Exception as parse_err:
                pass # Suppress minor bit errors silently to keep background processing fast
                
        # Timer check: Has 5 minutes passed since the last flush?
        if time.time() - last_flush_time >= FLUSH_INTERVAL:
            flush_cache_to_disk()

        # CRITICAL RE-TIMING FIX: Drop background sleep interval from 0.05s down to 0.01s.
        # This keeps the background python thread tightly locked to the UART buffer speed,
        # preventing data overflows when running completely unattended.
        time.sleep(0.01)

except KeyboardInterrupt:
    pass

finally:
    if memory_cache:
        try:
            with open("data.csv", "a", encoding="utf-8") as f:
                for cached_row in memory_cache:
                    f.write(cached_row + "\n")
                f.flush()
                os.fsync(f.fileno())
        except Exception:
            pass
