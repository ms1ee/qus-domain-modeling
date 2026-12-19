"""Matplotlib figures for model results, isolation comparison and spatial spread."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save a figure to disk, creating the directory if needed, and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir(result, path):
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3, label="start")
    ax1.set_xlabel("Susceptible (S)")
    ax1.set_ylabel("Infectious (I)")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], label=state, color=STATE_COLORS[state])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare infectious and hospitalised curves with and without isolation.

    before/after are dictionaries containing arrays "time", "I", "H", "Sq", "Eq".
    """
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = before["time"]
    axes[0].plot(t, before["I"], "--", label="I, no isolation")
    axes[0].plot(after["time"], after["I"], label="I, with isolation")
    axes[0].set_title("Infectious individuals")
    axes[1].plot(t, before["H"], "--", label="H, no isolation")
    axes[1].plot(after["time"], after["H"], label="H, with isolation")
    axes[1].set_title("Hospitalised individuals")
    axes[1].plot(after["time"], after["Sq"], ":", label="Sq, with isolation")
    axes[1].plot(after["time"], after["Eq"], ":", label="Eq, with isolation")
    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures")
    return _finish(fig, path)


def plot_spatial_timeseries(history, path):
    """Counts of S, E, I, R and isolated individuals over time."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, history[state], label=state, color=STATE_COLORS[state])
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size):
    """Save one PNG per day showing positions and infection status (frame_<day>.png)."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        iso = snap["isolated"]
        for state, color in STATE_COLORS.items():
            mask = (snap["state"] == state) & ~iso
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
            mask_iso = (snap["state"] == state) & iso
            if np.any(mask_iso):
                ax.scatter(snap["x"][mask_iso], snap["y"][mask_iso], s=14, c=color,
                           marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']} (x = isolated)")
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{snap['day']}.png")
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths
