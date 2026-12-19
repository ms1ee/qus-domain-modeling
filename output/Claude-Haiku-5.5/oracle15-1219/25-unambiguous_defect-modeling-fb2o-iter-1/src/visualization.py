"""Matplotlib figure generation for all models and analyses."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")  # headless rendering
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLOURS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path) -> Path:
    """Save a figure to disk, close it and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("Saved figure %s", path)
    return path


def plot_si_model(result: Mapping[str, np.ndarray], path, title: str = "SI model") -> Path:
    """Time series of S and I."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible (S)", color="tab:blue")
    ax.plot(t, result["I"], label="Infectious (I)", color="tab:red")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir_model(result: Mapping[str, np.ndarray], path) -> Path:
    """Phase diagram (S versus I) and time series of S, I, R."""
    s, i, r = result["S"], result["I"], result["R"]
    t = np.arange(len(s))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(s, i, color="tab:purple")
    ax1.scatter([s[0]], [i[0]], color="black", zorder=3, label="start")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, s, label="S", color="tab:blue")
    ax2.plot(t, i, label="I", color="tab:red")
    ax2.plot(t, r, label="R", color="tab:green")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _finish(fig, path)


def plot_seir_model(result: Mapping[str, object], path) -> Path:
    """Multi-state time series of S, E, I, R."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLOURS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(f"SEIR model (R0 = {float(result['R0_basic']):.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(baseline: Mapping[str, np.ndarray],
                              isolated: Mapping[str, np.ndarray], path) -> Path:
    """Compare transmission with and without isolation measures."""
    t = np.asarray(baseline["time"])
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    ax = axes[0, 0]
    ax.plot(t, baseline["I"], label="I without isolation", color="tab:red", ls="--")
    ax.plot(t, isolated["I"], label="I with isolation", color="tab:red")
    ax.set_title("Infectious population")
    ax = axes[0, 1]
    ax.plot(t, baseline["E"], label="E without isolation", color="tab:orange", ls="--")
    ax.plot(t, isolated["E"], label="E with isolation", color="tab:orange")
    ax.set_title("Exposed population")
    ax = axes[1, 0]
    ax.plot(t, isolated["Sq"], label="Sq (isolated susceptible)")
    ax.plot(t, isolated["Eq"], label="Eq (isolated exposed)")
    ax.plot(t, isolated["H"], label="H (hospitalised)")
    ax.set_title("Isolation and hospital states (with isolation)")
    ax = axes[1, 1]
    ax.plot(t, baseline["R"], label="R without isolation", color="tab:green", ls="--")
    ax.plot(t, isolated["R"], label="R with isolation", color="tab:green")
    ax.set_title("Removed population")
    for ax in axes.ravel():
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend()
    return _finish(fig, path)


def plot_spatial_frames(frames: Sequence[Mapping[str, object]], output_dir,
                        grid_size: float) -> List[Path]:
    """Save one PNG per stored frame as frame_<k>.png."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for k, frame in enumerate(frames):
        x = np.asarray(frame["x"])
        y = np.asarray(frame["y"])
        states = np.asarray(frame["state"])
        isolated = np.asarray(frame["isolated"], dtype=bool)
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, colour in STATE_COLOURS.items():
            mask = (states == state) & ~isolated
            ax.scatter(x[mask], y[mask], s=10, c=colour, label=state)
        if np.any(isolated):
            ax.scatter(x[isolated], y[isolated], s=18, marker="x", c="black",
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Spatial spread, day {float(frame['time']):.0f}")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_finish(fig, out / f"frame_{k}.png"))
    return paths


def plot_spatial_timeseries(history: Mapping[str, np.ndarray], path) -> Path:
    """Counts of S, E, I, R and isolated individuals over time."""
    t = np.asarray(history["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key, color=STATE_COLOURS[key])
    ax.plot(t, history["isolated"], label="isolated", color="black", ls=":")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)
