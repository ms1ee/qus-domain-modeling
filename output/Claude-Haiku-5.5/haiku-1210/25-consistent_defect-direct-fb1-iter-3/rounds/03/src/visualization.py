"""Matplotlib figures for all models and analyses (headless, Agg backend)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:gray", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save the figure to path, close it and return the path."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir(result, path):
    """Time series and phase diagram (S versus I) of the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.set_xlabel("S")
    ax2.set_ylabel("I")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(with_isolation, without_isolation, path):
    """Compare infectious and exposed curves with and without isolation."""
    t = np.arange(len(with_isolation["I"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, without_isolation["I"], "--", label="without isolation")
    ax1.plot(t, with_isolation["I"], label="with isolation")
    ax1.set_title("Infectious cases I")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, without_isolation["E"], "--", label="without isolation")
    ax2.plot(t, with_isolation["E"], label="with isolation")
    ax2.set_title("Exposed cases E")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.grid(alpha=0.3)
    ax2.legend()
    fig.suptitle("Effect of isolation measures")
    return _finish(fig, path)


def plot_spatial_timeseries(results, path):
    """Infectious counts and isolated counts per isolation strategy."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for name, res in results.items():
        ax1.plot(res["time"], res["I"], label=name)
        ax2.plot(res["time"], res["isolated"], label=name)
    ax1.set_title("Infectious individuals (spatial model)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Count")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)
    ax2.set_title("Isolated individuals")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Count")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _finish(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one PNG per snapshot as frame_<day>.png; returns the list of paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(snap["state"])
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        for state, color in STATE_COLORS.items():
            mask = states == state
            if mask.any():
                ax.scatter(x[mask], y[mask], s=8, c=color, label=state)
        iso = np.asarray(snap["isolated"], dtype=bool)
        if iso.any():
            ax.scatter(x[iso], y[iso], s=24, facecolors="none",
                       edgecolors="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {snap['day']}")
        ax.legend(loc="upper right", fontsize=8)
        path = os.path.join(out_dir, f"frame_{snap['day']}.png")
        paths.append(_finish(fig, path))
    return paths
