"""Matplotlib figures for the models and analyses."""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
                "R": "tab:green"}


def _save(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    logger.info("saved figure %s", path)
    return path


def _time(result, reference="S"):
    if "time" in result:
        return np.asarray(result["time"], dtype=float)
    return np.arange(len(result[reference]), dtype=float)


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    t = _time(result)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result, path, beta=None, gamma=None):
    """Phase diagram (S versus I) and time series for the SIR model."""
    t = _time(result)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    title = "SIR time series"
    if beta is not None and gamma is not None:
        title += f" (beta={beta:g}, gamma={gamma:g})"
    ax2.set_title(title)
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_model(result, path):
    """Time series of S, E, I and R for the SEIR model."""
    t = _time(result)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare key compartments with and without isolation."""
    t = np.asarray(isolated["time"], dtype=float)
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = [("I", "Infectious I"), ("E", "Exposed E"),
              ("H", "Hospitalized H"), ("R", "Recovered R")]
    for ax, (key, title) in zip(axes.flat, panels):
        ax.plot(t, baseline[key], "--", label="without isolation (q = 0)")
        ax.plot(t, isolated[key], "-", label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Daily counts of each state and isolated individuals (spatial model)."""
    t = _time(result)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(snapshots, grid_size, out_dir, interval=5):
    """Save one PNG per ``interval`` days as frame_<day>.png.

    Each frame shows individual positions coloured by infection status;
    isolated individuals are drawn with black rings.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    interval = max(1, int(interval))
    paths = []
    for day, snap in enumerate(snapshots):
        if day % interval != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        x = np.asarray(snap["x"], dtype=float)
        y = np.asarray(snap["y"], dtype=float)
        states = np.asarray(snap["state"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        for code, color in STATE_COLORS.items():
            mask = states == code
            if mask.any():
                ax.scatter(x[mask], y[mask], s=10, c=color, label=code,
                           edgecolors="none")
        if isolated.any():
            ax.scatter(x[isolated], y[isolated], s=30, facecolors="none",
                       edgecolors="black", linewidths=0.8, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        paths.append(_save(fig, out / f"frame_{day}.png"))
    logger.info("saved %d spatial frames to %s", len(paths), out)
    return paths
