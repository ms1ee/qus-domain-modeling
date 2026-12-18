"""Matplotlib figures for every model. All figures are saved as PNG files."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: works on servers and headless systems

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the folder if necessary."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path, title="SI model: susceptible and infectious over time"):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path, title="SIR model"):
    """Phase diagram (S vs I) and time series of S, I and R."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title(f"{title}: phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title(f"{title}: time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path, title="SEIR model"):
    """Time series of all four SEIR compartments."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(with_isolation, without_isolation, path):
    """Compare infectious counts and cumulative infections with and without isolation."""
    t = np.arange(len(with_isolation["I"]))
    keys = ("S", "E", "I", "Sq", "Eq", "H", "R")
    total = sum(float(with_isolation[k][0]) for k in keys)
    cum_with = total - with_isolation["S"] - with_isolation["Sq"]
    cum_without = total - without_isolation["S"] - without_isolation["Sq"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, without_isolation["I"], "--", label="Infectious I (no isolation)")
    ax1.plot(t, with_isolation["I"], label="Infectious I (with isolation)")
    ax1.plot(t, with_isolation["Eq"], ":", label="Exposed in isolation Eq (with isolation)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Infectious population with and without isolation")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, cum_without, "--", label="Cumulative infected (no isolation)")
    ax2.plot(t, cum_with, label="Cumulative infected (with isolation)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Cumulative infections")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result, path, title="Spatial Brownian SEIR model"):
    """Daily counts of each state and of isolated individuals."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one PNG per snapshot (frame_0.png, frame_1.png, ...) showing positions and states."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        states = np.asarray(snap["state"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        fig, ax = plt.subplots(figsize=(6.5, 6.5))
        for state, color in STATE_COLORS.items():
            mask = states == state
            if mask.any():
                ax.scatter(x[mask], y[mask], s=10, c=color, label=state)
        if isolated.any():
            ax.scatter(x[isolated], y[isolated], s=30, facecolors="none",
                       edgecolors="k", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save(fig, out_dir / f"frame_{index}.png"))
    return paths
