import time
import sys
import os
import sx126x

# Initialize Pi Zero (Address 10, Max Power 22, 915MHz)
node = sx126x.sx126x(serial_num="/dev/ttyAMA0", freq=915, addr=10, power=22, rssi=True, air_speed=2400, relay=False)

def remove_first_line(file_path):
    """Safely drops the absolute top line from the physical disk file immediately."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # Overwrite with everything EXCEPT the first line
        with open(file_path, 'w', encoding='utf-8') as f:
            f.writelines(lines[1:])
    except Exception as e:
        print(f"Error updating disk file: {e}")

def send_and_advance(row_string, file_path):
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
    
    try:
        # Transmit the data record directly to the Pi 4B
        node.send(packet)
        print(f"Successfully transmitted row: {clean_row}")
        
        # ATOMIC DISK FIX: The line successfully left the radio. 
        # Delete it from the physical file immediately right now!
        remove_first_line(file_path)
        
        # Deliberate interval window allowing the hardware buffer to clear the airwaves
        time.sleep(1.5)
        return True
    except Exception as e:
        print(f"Hardware channel error: {e}")
        return False

if __name__ == "__main__":
    print("Starting Instant-Clearing CSV Transmission Service...")
    csv_file_path = '/home/growatl/Desktop/soilMoisture/data.csv'
    
    if not os.path.exists(csv_file_path):
        print(f"Error: {csv_file_path} file not found.")
        sys.exit(1)

    try:
        # Read the file loop dynamically
        while True:
            with open(csv_file_path, mode='r', encoding='utf-8') as file:
                lines = file.readlines()
            
            # If the file is completely empty, break out and finish execution cleanly
            if not lines:
                print("Transmission queue completely empty. Local file cleared.")
                break
                
            # Always process the current top line of the file
            current_row = lines[0]
            
            # If transmission fails, break out completely to preserve the remaining backlog 
            # and prevent an infinite loop if the receiver goes offline.
            if not send_and_advance(current_row, csv_file_path):
                print("Uplink failure detected. Preserving remaining backlog for next boot.")
                break
                
    except KeyboardInterrupt:
        print("\nProcess canceled by operator.")
