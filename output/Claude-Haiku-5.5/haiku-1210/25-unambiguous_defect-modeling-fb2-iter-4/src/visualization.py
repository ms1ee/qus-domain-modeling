"""Matplotlib figures: model curves, isolation comparison, spatial time series and frames."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the directory if needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S", color=STATE_COLORS["S"])
    ax.plot(t, result["I"], label="Infectious I", color=STATE_COLORS["I"])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model: time series")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result, path):
    """Phase diagrams (S-I and I-R) and time series for the SIR model."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("Phase diagram S-I")
    axes[1].plot(result["I"], result["R"], color="tab:brown")
    axes[1].set_xlabel("I")
    axes[1].set_ylabel("R")
    axes[1].set_title("Phase diagram I-R")
    t = result["time"]
    axes[2].plot(t, result["S"], label="S", color=STATE_COLORS["S"])
    axes[2].plot(t, result["I"], label="I", color=STATE_COLORS["I"])
    axes[2].plot(t, result["R"], label="R", color=STATE_COLORS["R"])
    axes[2].set_xlabel("Time (days)")
    axes[2].set_ylabel("Individuals")
    axes[2].set_title("SIR time series")
    axes[2].legend()
    for ax in axes:
        ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model: multi-state time series")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare infectious, exposed (incl. isolated) and hospitalised curves before/after isolation.

    ``before`` and ``after`` are dictionaries with "time", "I", "E", "Eq", "H" arrays.
    """
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    panels = [
        ("I", "Infectious I", lambda d: d["I"]),
        ("E", "Exposed E (+ isolated Eq)", lambda d: d["E"] + d["Eq"]),
        ("H", "Hospitalised H", lambda d: d["H"]),
    ]
    for ax, (_, title, getter) in zip(axes, panels):
        ax.plot(before["time"], getter(before), "--", label="without isolation")
        ax.plot(after["time"], getter(after), "-", label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(True, alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures on transmission (seven-state SEIR)")
    return _save(fig, path)


def plot_spatial_timeseries(series, path):
    """State counts over time for the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = series["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, series[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, series["isolated"], label="isolated", color="black", linestyle="--")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR: time series")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(history, grid_size, directory):
    """Save one scatter-plot frame per recorded step as frame_<index>.png.

    Isolated individuals are drawn with hollow markers. Returns the number of frames.
    """
    os.makedirs(directory, exist_ok=True)
    for index, snap in enumerate(history):
        fig, ax = plt.subplots(figsize=(6, 6), dpi=100)
        states = snap["state"]
        isolated = snap["isolated"]
        for key in ("S", "E", "I", "R"):
            free = (states == key) & ~isolated
            ax.scatter(snap["x"][free], snap["y"][free], s=8,
                       color=STATE_COLORS[key], label=key)
            held = (states == key) & isolated
            if held.any():
                ax.scatter(snap["x"][held], snap["y"][held], s=18, facecolors="none",
                           edgecolors=STATE_COLORS[key], marker="s")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, time = {snap['time']:g} day(s)")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        fig.tight_layout()
        fig.savefig(os.path.join(directory, f"frame_{index}.png"))
        plt.close(fig)
    return len(history)
