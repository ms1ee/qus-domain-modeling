"""Plotting utilities built on matplotlib (non-interactive Agg backend)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

FRAME_COLORS = {0: "tab:blue", 1: "tab:orange", 2: "tab:red", 3: "tab:green"}
FRAME_LABELS = {0: "Susceptible", 1: "Exposed", 2: "Infectious", 3: "Recovered"}


def _save(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = result["time"]
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("SIR time series")
    ax1.grid(True, alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(True, alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(scenarios, N, path):
    """Compare infectious curves and cumulative infections across isolation scenarios.

    ``scenarios`` maps a label to a result dict containing ``time``, ``I`` and ``S``.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for label, res in scenarios.items():
        ax1.plot(res["time"], res["I"], label=label)
        ax2.plot(res["time"], N - res["S"], label=label)
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious I(t)")
    ax1.set_title("Infectious population")
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=8)
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Cumulative infected N - S(t)")
    ax2.set_title("Cumulative infections")
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of agent counts in the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = history["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key)
    ax.plot(t, history["isolated"], linestyle="--", color="black", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian transmission")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(frames, grid_size, out_dir):
    """Save one PNG per snapshot as ``frame_<index>.png``.  Returns the paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for idx, frame in enumerate(frames):
        fig, ax = plt.subplots(figsize=(6, 6), dpi=80)
        x, y = frame["x"], frame["y"]
        state, iso = frame["state"], frame["isolated"]
        for code, color in FRAME_COLORS.items():
            mask = (state == code) & (~iso)
            ax.scatter(x[mask], y[mask], s=8, c=color, label=FRAME_LABELS[code])
        if np.any(iso):
            ax.scatter(x[iso], y[iso], s=18, facecolors="none", edgecolors="black",
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {idx}")
        ax.legend(loc="upper right", fontsize=7)
        path = out_dir / f"frame_{idx}.png"
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths
