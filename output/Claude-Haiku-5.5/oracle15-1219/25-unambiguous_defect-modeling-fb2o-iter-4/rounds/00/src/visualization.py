"""Matplotlib figures for the epidemic models (written as PNG files)."""

import logging
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {0: "tab:blue", 1: "tab:orange", 2: "tab:red", 3: "tab:green"}
STATE_NAMES = {0: "S", 1: "E", 2: "I", 3: "R"}


def _save(fig, path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("saved figure %s", path)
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
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax1.scatter([result["S"][-1]], [result["I"][-1]], color="red", label="end")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram")
    ax1.legend()
    ax1.grid(alpha=0.3)

    t = result["time"]
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(time, before_I, after_I, before_cum, after_cum, path):
    """Infectious curves and cumulative infections before/after isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(time, before_I, label="without isolation (SEIR)")
    ax1.plot(time, after_I, label="with isolation (7-state model)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals I")
    ax1.set_title("Effect of isolation on infectious curve")
    ax1.grid(alpha=0.3)
    ax1.legend()

    ax2.plot(time, before_cum, label="without isolation (SEIR)")
    ax2.plot(time, after_cum, label="with isolation (7-state model)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Cumulative infections")
    ax2.set_title("Cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Counts of S, E, I, R and isolated individuals over time (spatial model)."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.plot(t, result["isolated"], linestyle="--", color="black", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(frames, grid_size, out_dir, stride=5):
    """Save snapshots of individual positions as frame_<day>.png; returns the paths."""
    os.makedirs(out_dir, exist_ok=True)
    stride = max(1, int(stride))
    paths = []
    for day in range(0, len(frames), stride):
        frame = np.asarray(frames[day])
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        for code, color in STATE_COLORS.items():
            mask = frame[:, 2] == code
            ax.scatter(frame[mask, 0], frame[mask, 1], s=8, c=color,
                       label=STATE_NAMES[code], alpha=0.8)
        isolated = frame[:, 3] > 0.5
        if isolated.any():
            ax.scatter(frame[isolated, 0], frame[isolated, 1], s=22, facecolors="none",
                       edgecolors="black", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{day}.png")
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    logger.info("saved %d spatial frames to %s", len(paths), out_dir)
    return paths


def plot_fit(observed, predictions, path, ylabel="Active infections I(t)"):
    """Observed data against model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    x = np.arange(len(observed))
    ax.plot(x, observed, "o", markersize=3, label="observed")
    for name, pred in predictions.items():
        ax.plot(x, pred, label=f"{name} fit")
    ax.set_xlabel("Day index since first record")
    ax.set_ylabel(ylabel)
    ax.set_title("Model fit to observed data")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
