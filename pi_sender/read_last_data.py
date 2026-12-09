#!/usr/bin/env python3
import time
from datetime import datetime
import csv
import os
from collections import deque

filename = "./data.csv"
num_lines = 3

with open(filename, mode="r", newline="", encoding="utf-8") as file:
    reader = csv.reader(file)


    headers = [
        "datetime",
        "chan0_value", "chan0_voltage", "chan0_percent",
        "chan1_value", "chan1_voltage", "chan1_percent",
        "chan2_value", "chan2_voltage", "chan2_percent",
        "chan3_value", "chan3_voltage", "chan3_percent"
    ]


    last_rows = deque(reader, maxlen=num_lines)

#Map raw suffix strings to short display strings
metric_mapping = {
    "value": "Val",
    "voltage": "Volt",
    "percent": "Pct%"
}

#Get the actual width of your terminal window
try:
    term_width = os.get_terminal_size().columns
except OSError:
    term_width = 120  # Fallback size if run outside interactive terminal

#Calculate minimum widths required for the actual content
col_widths = []
for idx, h in enumerate(headers):
    # Parse what the text label will actually display
    if idx == 0:
        label_len = len("Datetime")
    else:
        parts = h.split("_")
        label_len = len(metric_mapping.get(parts[-1], parts[-1]))

    # Check max length among data values for this specific column
    max_data_len = max((len(str(row[idx])) for row in last_rows), default=0)

    # Base size is the larger of the label or the data plus padding
    col_widths.append(max(label_len, max_data_len) + 2)

#Shrink columns proportionally if they exceed your screen width
total_needed = sum(col_widths) + (3 * (len(headers) - 1))
if total_needed > term_width:
    excess = total_needed - term_width
    # Deduct excess space from the metrics columns (index 1+) to protect Datetime
    shrink_amount = max(1, excess // (len(headers) - 1))
    for i in range(1, len(col_widths)):
        col_widths[i] = max(6, col_widths[i] - shrink_amount)

#Build hierarchical headers
top_row = ["Datetime".center(col_widths[0])]
sub_row = ["".center(col_widths[0])]

for idx, h in enumerate(headers[1:], start=1):
    parts = h.split("_")
    chan_label = parts[0].upper().replace("CHAN", "CH")  # "CH0" instead of "CH 0"
    metric_label = metric_mapping.get(parts[-1], parts[-1].capitalize())

    top_row.append(chan_label.center(col_widths[idx]))
    sub_row.append(metric_label.center(col_widths[idx]))

#Render the dashboard layout
total_width = sum(col_widths) + (3 * (len(headers) - 1))
title_text = " SOIL MOISTURE MONITOR "
side_bars = max(2, (total_width - len(title_text)) // 2)

print("\n" + "=" * side_bars + title_text + "=" * side_bars)
print("|".join(top_row))
print("|".join(sub_row))
print("-" * total_width)

for row in last_rows:
    row_line = [
        str(val).center(col_widths[col_idx]) 
        for col_idx, val in enumerate(row)
    ]
    print("|".join(row_line))
print("=" * total_width)
