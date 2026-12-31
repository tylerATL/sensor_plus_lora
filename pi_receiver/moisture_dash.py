#!/usr/bin/env python3
import time
from datetime import datetime
import os
import sys
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


LEGACY_COL_NAMES = [
    "datetime",
    "chan0_value", "chan0_voltage", "chan0_percent",
    "chan1_value", "chan1_voltage", "chan1_percent",
    "chan2_value", "chan2_voltage", "chan2_percent",
    "chan3_value", "chan3_voltage", "chan3_percent",
]

CHANNEL_COLORS = ["blue", "red", "green", "black"]


def load_sensor_data(filename):
    """Load a legacy 13-column CSV or a 14-column CSV with a station column."""
    raw = pd.read_csv(filename, sep=",", header=None)
    if raw.empty:
        return pd.DataFrame()

    first_row = raw.iloc[0].astype(str).str.strip().str.lower()
    station_first = len(raw.columns) == 14 and first_row.iloc[0] in {"station", "station_id", "station name"}
    station_last = len(raw.columns) == 14 and first_row.iloc[-1] in {"station", "station_id", "station name"}

    if first_row.iloc[0] == "dt" or station_first or station_last:
        raw = raw.iloc[1:].reset_index(drop=True)

    if len(raw.columns) == 13:
        df = raw.copy()
        df.columns = LEGACY_COL_NAMES
        df["station"] = os.getenv("STATION_NAME", "NP1").strip() or "NP1"
    elif len(raw.columns) == 14:
        df = raw.copy()
        if station_first:
            df.columns = ["station"] + LEGACY_COL_NAMES
        elif station_last:
            df.columns = LEGACY_COL_NAMES + ["station"]
        else:
            # Accept an unheaded station-first or station-last CSV.
            station = os.getenv("STATION_COLUMN", "first").strip().lower()
            if station == "last":
                df.columns = LEGACY_COL_NAMES + ["station"]
            else:
                df.columns = ["station"] + LEGACY_COL_NAMES
    else:
        raise ValueError(
            f"Expected 13 telemetry columns or 14 columns with a station column; found {len(raw.columns)}."
        )

    df["datetime"] = pd.to_datetime(df["datetime"], dayfirst=True, errors="coerce")
    df["station"] = df["station"].astype(str).str.strip()
    df.loc[df["station"].isin(["", "nan", "None"]), "station"] = (
        os.getenv("STATION_NAME", "NP1").strip() or "NP1"
    )

    numeric_cols = [
        "chan0_percent", "chan1_percent", "chan2_percent", "chan3_percent"
    ]
    for col in numeric_cols:
        df[col] = df[col].astype(str).str.replace(r"[^\d\.]", "", regex=True)
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def make_clickable_legend(fig, ax, station_lines, channel_lines):
    """Allow users to toggle individual channels or an entire station."""
    if hasattr(fig, "_dashboard_pick_cid"):
        fig.canvas.mpl_disconnect(fig._dashboard_pick_cid)

    station_legend = ax.legend(
        [proxy for proxy, _ in station_lines],
        [name for _, name in station_lines],
        title="Stations",
        loc="upper left",
    )
    ax.add_artist(station_legend)

    channel_legend = ax.legend(
        [proxy for proxy, _, _ in channel_lines],
        [label for _, _, label in channel_lines],
        title="Channels",
        loc="upper right",
    )

    for proxy, station_name in station_lines:
        proxy.set_picker(True)
        proxy.set_pickradius(5)

    for proxy, line, _ in channel_lines:
        proxy.set_picker(True)
        proxy.set_pickradius(5)
        proxy._dashboard_line = line

    def on_pick(event):
        proxy = event.artist
        if proxy in [item[0] for item in station_lines]:
            station_name = next(
                name for item, name in station_lines if item is proxy
            )
            station_group = getattr(proxy, "_dashboard_station_lines", [])
            if not station_group:
                station_group = [
                    line
                    for line in ax.lines
                    if getattr(line, "_dashboard_station", None) == station_name
                ]
                proxy._dashboard_station_lines = station_group

            visible = any(line.get_visible() for line in station_group)
            for line in station_group:
                line.set_visible(not visible)
            proxy.set_alpha(0.2 if visible else 1.0)
        elif hasattr(proxy, "_dashboard_line"):
            line = proxy._dashboard_line
            visible = not line.get_visible()
            line.set_visible(visible)
            proxy.set_alpha(1.0 if visible else 0.2)

        fig.canvas.draw_idle()

    fig._dashboard_pick_cid = fig.canvas.mpl_connect("pick_event", on_pick)
    return station_legend, channel_legend


def generate_report(fig, ax):
    """Reads data and displays a live chart on screen."""
    filename = os.getenv("DATA_FILE", "./data.csv")
    
    if not os.path.exists(filename):
        print(f"[{datetime.now()}] Waiting for file... {filename} not found.")
        return
        
    try:
        df = load_sensor_data(filename)
        pd.set_option('display.max_columns',None)
        print(df.tail(10))

        numeric_cols = [
            "chan0_percent","chan1_percent","chan2_percent","chan3_percent"
        ]

        if df.empty:
            return

        df = df.dropna(subset=["datetime"]).copy()
        df["hour"] = df["datetime"].dt.floor("h")
        df_hourly = (
            df.groupby(["station", "hour"], as_index=False, observed=True)[numeric_cols]
            .mean()
        )

        if df_hourly.empty:
            return

        ax.clear()
        station_lines = []
        channel_lines = []

        stations = sorted(df_hourly["station"].unique())
        station_proxy_lines = []
        for station_name in stations:
            station_proxy = Line2D(
                [0], [0], color="black", marker="o", markersize=5,
                linewidth=1, alpha=1.0,
            )
            station_proxy_lines.append((station_proxy, station_name))

        for station_name in stations:
            station_data = df_hourly[df_hourly["station"] == station_name].sort_values("hour")
            for channel_index, numeric_col in enumerate(numeric_cols):
                channel_number = channel_index + 1
                label = f"{station_name}-{channel_number}"
                line, = ax.plot(
                    station_data["hour"],
                    station_data[numeric_col],
                    color=CHANNEL_COLORS[channel_index],
                    marker="o",
                    markersize=4,
                    linewidth=1,
                    label=label,
                )
                line._dashboard_station = station_name
                line._dashboard_channel = channel_number

                proxy = Line2D(
                    [0], [0],
                    color=CHANNEL_COLORS[channel_index],
                    marker="o",
                    markersize=4,
                    linewidth=1,
                )
                channel_lines.append((proxy, line, label))
        
        # Add static horizontal threshold bands (0–100 scale)
        ax.axhspan(70, 100, color="green", alpha=0.15, edgecolor="none", zorder=0, label="Optimal, Well Watered")
        ax.axhspan(60, 70, color="gold", alpha=0.2, edgecolor="none", zorder=0, label="Plan Watering")
        ax.axhspan(0, 60, color="red", alpha=0.15, edgecolor="none", zorder=0, label="Critical, Drydown Exceeded")

        ax.set_title("Live Soil Moisture Status")
        ax.set_xlabel("Time")
        ax.set_ylabel("Moisture (%)")
        ax.set_ylim(0, 100)
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        ax.grid(True)
        make_clickable_legend(fig, ax, station_proxy_lines, channel_lines)
        
        plt.tight_layout()
        fig.canvas.draw()
        fig.canvas.flush_events()
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    print("Starting live reporting loop (Press Ctrl+C to exit)...")
    plt.ion()
    fig, ax = plt.subplots(figsize=(12, 7))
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

