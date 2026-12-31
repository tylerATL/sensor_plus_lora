#!/usr/bin/env python3
import time
from datetime import datetime
import os
import sys
import pandas as pd
import matplotlib.pyplot as plt  # Standard import without the 'Agg' backend


def date_format_handler(element):
    formatted_date=''

    try:
        formatted_date  = datetime.datetime.strptime(element,'%d/%m/%Y %H:%M:%S.%f')
    except:
        formatted_date  = datetime.datetime.strptime(element,'%d/%m/%Y %H:%M:%S') 
    finally:
        return formatted_date


def generate_report(fig, ax):
    """Reads data and displays a live chart on screen."""
    filename = "./data.csv"
    col_names = [
        "datetime", "chan0_value", "chan0_voltage", "chan0_percent",
        "chan1_value", "chan1_voltage", "chan1_percent",
        "chan2_value", "chan2_voltage", "chan2_percent",
        "chan3_value", "chan3_voltage", "chan3_percent"
    ]
    
    if not os.path.exists(filename):
        print(f"[{datetime.now()}] Waiting for file... {filename} not found.")
        return
        
    try:
        df = pd.read_csv(filename, sep=",", names=col_names)
        pd.set_option('display.max_columns',None)
        print(df.tail(10))
        df['datetime'] = pd.to_datetime(df['datetime'], dayfirst=True)

        numeric_cols = [
            "chan0_percent","chan1_percent","chan2_percent","chan3_percent"
        ]

        for col in numeric_cols:
            df[col] = df[col].astype(str).str.replace(r'[^\d\.]', '', regex=True)
            df[col] = pd.to_numeric(df[col], errors='coerce')

        grouped = df.groupby(df['datetime'].dt.floor('h'))
        df_hourly = grouped[numeric_cols].mean().reset_index()

        if df.empty:
            return
            
        x = df_hourly['datetime']
        y1 = df_hourly['chan0_percent']
        y2 = df_hourly['chan1_percent']
        y3 = df_hourly['chan2_percent'] 
        y4 = df_hourly['chan3_percent'] 

        ax.clear()
        ax.scatter(x, y1, color="blue", label="NP1-1")
        ax.scatter(x, y2, color="red", label="NP1-2")
        ax.scatter(x, y3, color="green", label="NP1-3")
        ax.scatter(x, y4, color="black", label="NP1-4")

        # Add static horizontal threshold bands
        ax.axhspan(70, 100, color="green", alpha=0.15, edgecolor="none", zorder=0, label="Optimal, Well Watered")
        ax.axhspan(60, 70, color="gold", alpha=0.2, edgecolor="none", zorder=0, label="Plan Watering")
        ax.axhspan(0, 60, color="red", alpha=0.15, edgecolor="none", zorder=0, label="Critical, Drydown Exceeded")
        
        ax.set_title(f"Live Data Status")
        ax.set_xlabel("X Axis")
        ax.set_ylabel("Y Axis")
        ax.set_ylim(0,100)
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        ax.legend(loc="upper right")
        ax.grid(True)
        
        plt.tight_layout()
        fig.canvas.draw()
        fig.canvas.flush_events()
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    print("Starting live reporting loop (Press Ctrl+C to exit)...")
    plt.ion()
    fig, ax = plt.subplots()
    try:
        while plt.fignum_exists(fig.number):
            generate_report(fig, ax)
            # Pause for 1 minute (60 seconds) while keeping the plot window responsive
            plt.pause(60)
    except KeyboardInterrupt:
        print("\nExiting program.")
    finally:
        plt.close(fig)
        sys.exit(0)
