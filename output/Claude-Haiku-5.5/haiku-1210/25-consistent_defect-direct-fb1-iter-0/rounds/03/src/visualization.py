"""Plotting utilities built on matplotlib (non-interactive Agg backend)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: dict, path: str) -> str:
    """Time series of S and I for the SI model."""
    time = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="S (susceptible)")
    ax.plot(time, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path: str) -> str:
    """Phase diagram (S versus I) and time series of the SIR model."""
    time = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(time, result["S"], label="S")
    ax2.plot(time, result["I"], label="I")
    ax2.plot(time, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path: str) -> str:
    """Multi-state time series of the SEIR model."""
    time = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before: dict, after: dict, path: str) -> str:
    """Compare infectious and hospitalised curves with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(before["time"], before["I"], "--", label="I without isolation")
    ax1.plot(after["time"], after["I"], "-", label="I with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Effect of isolation on infectious curve")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(before["time"], before["E"], "--", label="E without isolation")
    ax2.plot(after["time"], after["E"], "-", label="E with isolation")
    ax2.plot(after["time"], after["Eq"], ":", label="Eq (isolated exposed)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Exposed individuals")
    ax2.set_title("Exposed compartments")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history: dict, path: str) -> str:
    """Counts of each compartment over time for the spatial model."""
    time = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, history[key], label=key, color=STATE_COLORS[key])
    ax.plot(time, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, threshold, out_dir) -> list:
    """Save one PNG per snapshot as frame_<index>.png showing positions and states."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for idx, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        for v in np.arange(0, grid_size + 1e-9, threshold):
            ax.axvline(v, color="0.85", lw=0.5)
            ax.axhline(v, color="0.85", lw=0.5)
        x, y = snap["x"], snap["y"]
        states = np.array(snap["state"])
        iso = snap["isolated"]
        for st, color in STATE_COLORS.items():
            mask = (states == st) & (~iso)
            ax.scatter(x[mask], y[mask], s=10, c=color, label=st)
            mask_iso = (states == st) & iso
            ax.scatter(x[mask_iso], y[mask_iso], s=18, c=color, marker="x")
        ax.set_title(f"t = {snap['time']:.1f} days (x = isolated)")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, "frame_%d.png" % idx)
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths
