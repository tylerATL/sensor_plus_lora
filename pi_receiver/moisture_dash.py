#!/usr/bin/env python3
import time
from datetime import datetime
import os
import sys
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import matplotlib.dates as mdates
from matplotlib.widgets import SpanSelector
from mpl_toolkits.axes_grid1.inset_locator import inset_axes


LEGACY_COL_NAMES = [
    "datetime",
    "chan0_value", "chan0_voltage", "chan0_percent",
    "chan1_value", "chan1_voltage", "chan1_percent",
    "chan2_value", "chan2_voltage", "chan2_percent",
    "chan3_value", "chan3_voltage", "chan3_percent",
]

CHANNEL_COLORS = ["blue", "red", "green", "black"]
MUTED_ALPHA = 0.14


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


def refresh_zoom_window(ax, zoom_ax, x_range):
    """Render visible data from the selected time range in the inset."""
    zoom_ax.clear()
    zoom_ax.set_visible(x_range is not None)
    if x_range is None:
        return

    low, high = sorted(x_range)
    values = []
    for line in ax.lines:
        if not line.get_visible() or not hasattr(line, "_dashboard_station"):
            continue

        x_values = mdates.date2num(pd.to_datetime(line.get_xdata()))
        y_values = line.get_ydata()
        mask = (x_values >= low) & (x_values <= high)
        if not mask.any():
            continue

        selected_x = x_values[mask]
        selected_y = y_values[mask]
        zoom_ax.plot(
            selected_x,
            selected_y,
            color=line.get_color(),
            marker="o",
            markersize=3,
            linewidth=1,
            alpha=line.get_alpha() if line.get_alpha() is not None else 1.0,
        )
        values.extend(selected_y)

    zoom_ax.axhspan(70, 100, facecolor="green", alpha=0.15, edgecolor="none", zorder=0)
    zoom_ax.axhspan(60, 70, facecolor="gold", alpha=0.2, edgecolor="none", zorder=0)
    zoom_ax.axhspan(0, 60, facecolor="red", alpha=0.15, edgecolor="none", zorder=0)
    zoom_ax.set_xlim(low, high)
    if values:
        padding = max(2, (max(values) - min(values)) * 0.12)
        zoom_ax.set_ylim(max(0, min(values) - padding), min(100, max(values) + padding))
    else:
        zoom_ax.set_ylim(0, 100)
    zoom_ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M"))
    zoom_ax.tick_params(axis="x", labelrotation=30, labelsize=7)
    zoom_ax.tick_params(axis="y", labelsize=7)
    zoom_ax.set_title("Selected time range", fontsize=9)
    zoom_ax.grid(True, alpha=0.3)


def update_series_emphasis(fig, station_lines, channel_lines, zoom_ax, ax):
    """Apply station focus and channel visibility to chart and inset."""
    selected_station = getattr(fig, "_dashboard_selected_station", None)
    for proxy, station_name in station_lines:
        proxy.set_alpha(
            MUTED_ALPHA if selected_station and station_name != selected_station else 1.0
        )

    for proxy, line, _ in channel_lines:
        is_muted = selected_station and line._dashboard_station != selected_station
        line.set_alpha(MUTED_ALPHA if is_muted else 1.0)
        proxy.set_alpha(
            0.2 if not line.get_visible()
            else MUTED_ALPHA if is_muted
            else 1.0
        )

    refresh_zoom_window(ax, zoom_ax, getattr(fig, "_dashboard_zoom_range", None))


def make_clickable_legend(fig, ax, station_lines, channel_lines, zoom_ax):
    """Let users focus stations and toggle individual station channels."""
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

    station_handles = station_legend.get_lines()
    channel_handles = channel_legend.get_lines()
    for handle, (_, station_name) in zip(station_handles, station_lines):
        handle.set_picker(True)
        handle.set_pickradius(5)
        handle._dashboard_station = station_name

    for handle, (_, line, _) in zip(channel_handles, channel_lines):
        handle.set_picker(True)
        handle.set_pickradius(5)
        handle._dashboard_line = line

    def on_pick(event):
        handle = event.artist
        if hasattr(handle, "_dashboard_station"):
            station_name = handle._dashboard_station
            selected = getattr(fig, "_dashboard_selected_station", None)
            fig._dashboard_selected_station = (
                None if selected == station_name else station_name
            )
        elif hasattr(handle, "_dashboard_line"):
            line = handle._dashboard_line
            line.set_visible(not line.get_visible())

        update_series_emphasis(fig, station_lines, channel_lines, zoom_ax, ax)
        fig.canvas.draw_idle()

    fig._dashboard_pick_cid = fig.canvas.mpl_connect("pick_event", on_pick)
    update_series_emphasis(fig, station_lines, channel_lines, zoom_ax, ax)
    return station_legend, channel_legend


def configure_range_zoom(fig, ax, zoom_ax):
    """Allow dragging over the chart to select and zoom a time range."""
    previous_selector = getattr(fig, "_dashboard_span_selector", None)
    if previous_selector is not None:
        previous_selector.set_active(False)
        previous_selector.disconnect_events()

    selected_range = getattr(fig, "_dashboard_zoom_range", None)
    if selected_range is not None:
        low, high = sorted(selected_range)
        ax.axvspan(low, high, color="tab:blue", alpha=0.12, zorder=1)

    def on_select(xmin, xmax):
        if xmin is None or xmax is None or xmin == xmax:
            return
        fig._dashboard_zoom_range = tuple(sorted((xmin, xmax)))
        refresh_zoom_window(ax, zoom_ax, fig._dashboard_zoom_range)
        fig.canvas.draw_idle()

    fig._dashboard_span_selector = SpanSelector(
        ax,
        on_select,
        "horizontal",
        useblit=True,
        props={"facecolor": "tab:blue", "alpha": 0.2},
        interactive=True,
        drag_from_anywhere=True,
    )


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

        zoom_ax = getattr(fig, "_dashboard_zoom_ax", None)
        if zoom_ax is None:
            zoom_ax = inset_axes(
                ax, width="42%", height="34%", loc="lower right", borderpad=1.2
            )
            zoom_ax.set_visible(False)
            fig._dashboard_zoom_ax = zoom_ax

        ax.clear()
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
        ax.axhspan(70, 100, facecolor="green", alpha=0.15, edgecolor="none", zorder=0, label="Optimal, Well Watered")
        ax.axhspan(60, 70, facecolor="gold", alpha=0.2, edgecolor="none", zorder=0, label="Plan Watering")
        ax.axhspan(0, 60, facecolor="red", alpha=0.15, edgecolor="none", zorder=0, label="Critical, Drydown Exceeded")

        ax.set_title("Live Soil Moisture Status")
        ax.set_xlabel("Time")
        ax.set_ylabel("Moisture (%)")
        ax.set_ylim(0, 100)
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        ax.grid(True)
        configure_range_zoom(fig, ax, zoom_ax)
        make_clickable_legend(
            fig, ax, station_proxy_lines, channel_lines, zoom_ax
        )
        
        fig.subplots_adjust(left=0.08, right=0.97, bottom=0.2, top=0.92)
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

