"""Matplotlib figures for all models and the spatial simulation."""

import logging
import os

import matplotlib

matplotlib.use("Agg")  # headless rendering for local runs and servers
import matplotlib.pyplot as plt  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {
    "S": "tab:blue",
    "E": "tab:orange",
    "I": "tab:red",
    "R": "tab:green",
}


def _save(fig, path):
    """Save a figure to ``path`` (creating folders) and close it."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("Figure saved: %s", path)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S", color="tab:blue")
    ax.plot(t, result["I"], label="Infectious I", color="tab:red")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of S, I, R."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)

    t = result["time"]
    ax2.plot(t, result["S"], label="S", color="tab:blue")
    ax2.plot(t, result["I"], label="I", color="tab:red")
    ax2.plot(t, result["R"], label="R", color="tab:green")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Time series of all four SEIR compartments."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves without and with isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = baseline["time"]
    ax1.plot(t, baseline["I"], "--", color="tab:red", label="I (no isolation)")
    ax1.plot(t, isolated["I"], color="darkred", label="I (with isolation)")
    ax1.plot(t, baseline["E"], "--", color="tab:orange", label="E (no isolation)")
    ax1.plot(t, isolated["E"], color="darkorange", label="E (with isolation)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("Exposed and infectious curves")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)

    ax2.plot(t, baseline["R"], "--", color="tab:green", label="R (no isolation)")
    ax2.plot(t, isolated["R"], color="darkgreen", label="R (with isolation)")
    ax2.plot(t, isolated["Sq"] + isolated["Eq"], color="tab:gray",
             label="Sq + Eq (isolated, with isolation)")
    ax2.plot(t, isolated["H"], color="tab:purple", label="H (hospitalised)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Recovered, isolated and hospitalised")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """Time series of exposed and infectious counts in the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    ax.plot(t, result["E"], color="tab:orange", label="E (with isolation)")
    ax.plot(t, result["I"], color="tab:red", label="I (with isolation)")
    ax.plot(t, result["isolated"], color="tab:gray", label="Isolated (with isolation)")
    if baseline is not None:
        ax.plot(t, baseline["I"], "--", color="black", label="I (no isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian transmission")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return _save(fig, path)


def _draw_frame(snapshot, grid_size, path):
    """Draw one spatial snapshot coloured by infection status."""
    fig, ax = plt.subplots(figsize=(6, 6))
    states = snapshot["states"]
    x, y = snapshot["x"], snapshot["y"]
    for state, color in STATE_COLORS.items():
        mask = states == state
        ax.scatter(x[mask], y[mask], s=8, c=color, label=state)
    iso = snapshot["isolated"]
    if np.any(iso):
        ax.scatter(x[iso], y[iso], s=30, facecolors="none",
                   edgecolors="black", linewidths=0.6, label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir, interval=5):
    """Save animation frames named frame_<day>.png every ``interval`` days."""
    os.makedirs(out_dir, exist_ok=True)
    interval = max(1, int(interval))
    paths = []
    for snapshot in snapshots:
        if snapshot["day"] % interval != 0:
            continue
        path = os.path.join(out_dir, f"frame_{snapshot['day']}.png")
        paths.append(_draw_frame(snapshot, grid_size, path))
    return paths


import numpy as np  # noqa: E402  (placed after the plotting helpers for clarity)
