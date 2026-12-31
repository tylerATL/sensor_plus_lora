#!/usr/bin/env python3
from datetime import datetime
import os
import sys
import pandas as pd
import matplotlib.pyplot as plt


def update_chart(ax):
    """Reads data.csv and redraws the existing axes."""
    filename = "./data.csv"
    col_names = [
        "datetime", "chan0_value", "chan0_voltage", "chan0_percent",
        "chan1_value", "chan1_voltage", "chan1_percent",
        "chan2_value", "chan2_voltage", "chan2_percent",
        "chan3_value", "chan3_voltage", "chan3_percent"
    ]
    
    if not os.path.exists(filename):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Waiting for file... {filename} not found.")
        return
        
    try:
        df = pd.read_csv(filename, sep=",", names=col_names)
        if df.empty:
            return

        df['datetime'] = pd.to_datetime(df['datetime'], dayfirst=True)

        numeric_cols = [
            "chan0_percent", "chan1_percent", "chan2_percent", "chan3_percent"
        ]

        for col in numeric_cols:
            df[col] = df[col].astype(str).str.replace(r'[^\d\.]', '', regex=True)
            df[col] = pd.to_numeric(df[col], errors='coerce')

        grouped = df.groupby(df['datetime'].dt.floor('h'))
        df_hourly = grouped[numeric_cols].mean().reset_index()

        # Clear previous points and bands before redrawing
        ax.clear()

        x = df_hourly['datetime']
        ax.scatter(x, df_hourly['chan0_percent'], color="blue", label="NP1-1")
        ax.scatter(x, df_hourly['chan1_percent'], color="red", label="NP1-2")
        ax.scatter(x, df_hourly['chan2_percent'], color="green", label="NP1-3")
        ax.scatter(x, df_hourly['chan3_percent'], color="black", label="NP1-4")

        # Re-apply static horizontal threshold bands (0–100 scale)
        ax.axhspan(70, 100, color="green", alpha=0.15, edgecolor="none", zorder=0, label="Optimal, Well Watered")
        ax.axhspan(60, 70, color="gold", alpha=0.2, edgecolor="none", zorder=0, label="Plan Watering")
        ax.axhspan(0, 60, color="red", alpha=0.15, edgecolor="none", zorder=0, label="Critical, Drydown Exceeded")
        
        ax.set_title(f"Live Data Status (Updated: {datetime.now().strftime('%H:%M:%S')})")
        ax.set_xlabel("Time")
        ax.set_ylabel("Moisture (%)")
        ax.set_ylim(0, 100)
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        ax.legend(loc="upper right")
        ax.grid(True)
        
        plt.tight_layout()
        
    except Exception as e:
        print(f"Error updating chart: {e}")


if __name__ == "__main__":
    print("Starting live reporting loop (Press Ctrl+C or close window to exit)...")
    
    # Enable interactive mode and create the figure once
    plt.ion()
    fig, ax = plt.subplots(figsize=(10, 5))
    
    try:
        while plt.fignum_exists(fig.number):  # Stops loop if you manually close the window
            update_chart(ax)
            fig.canvas.draw_idle()
            plt.pause(60)  # Waits 60s while keeping the GUI responsive
            
    except KeyboardInterrupt:
        print("\nExiting program.")
    finally:
        plt.close('all')
        sys.exit(0)
