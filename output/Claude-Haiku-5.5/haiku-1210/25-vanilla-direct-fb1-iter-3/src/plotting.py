"""Matplotlib figure generation for all model outputs (headless, Agg backend)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLOURS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:gray"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("saved figure %s", path)
    return path


def plot_si_result(result: Dict[str, Any], path) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S", color="tab:blue")
    ax.plot(t, result["I"], label="Infectious I", color="tab:red")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result: Dict[str, Any], path, R0: Optional[float] = None) -> Path:
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    S, I, R, t = result["S"], result["I"], result["R"], result["time"]
    ax1.plot(S, I, color="tab:purple")
    ax1.scatter([S[0]], [I[0]], color="green", zorder=3, label="start")
    ax1.scatter([S[-1]], [I[-1]], color="red", zorder=3, label="end")
    title = "SIR phase diagram (S-I)"
    if R0 is not None:
        title += f", R0 = {R0:.2f}"
    ax1.set_title(title)
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, S, label="S", color="tab:blue")
    ax2.plot(t, I, label="I", color="tab:red")
    ax2.plot(t, R, label="R", color="tab:gray")
    ax2.set_title("SIR time series")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result: Dict[str, Any], path) -> Path:
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLOURS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: Dict[str, Any], isolated: Dict[str, Any],
                              population: float, path) -> Path:
    """Compare transmission curves without (dashed) and with isolation."""
    panels = [
        ("Infectious individuals I", lambda d: d["I"]),
        ("Hospitalised H", lambda d: d["H"]),
        ("Cumulative infections (N - S - Sq)", lambda d: population - d["S"] - d["Sq"]),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    t = baseline["time"]
    for ax, (title, getter) in zip(axes, panels):
        ax.plot(t, getter(baseline), "--", label="without isolation (q = 0)")
        ax.plot(t, getter(isolated), label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Time (days)")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures on the seven-state SEIR model")
    return _save(fig, path)


def plot_spatial_timeseries(result: Dict[str, Any], path) -> Path:
    """Time series of state counts from the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLOURS[key])
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(frames: Sequence[Dict[str, Any]], out_dir, grid_size: float) -> list:
    """Save one scatter plot per snapshot as frame_<day>.png in ``out_dir``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for frame in frames:
        fig, ax = plt.subplots(figsize=(6, 6))
        x, y = np.asarray(frame["x"]), np.asarray(frame["y"])
        states = np.asarray(frame["state"])
        isolated = np.asarray(frame["isolated"], dtype=bool)
        for state, colour in STATE_COLOURS.items():
            mask = states == state
            if mask.any():
                ax.scatter(x[mask], y[mask], s=8, color=colour, label=state)
        if isolated.any():
            ax.scatter(x[isolated], y[isolated], s=30, facecolors="none",
                       edgecolors="black", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {frame['day']}")
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.legend(loc="upper right", fontsize=7)
        path = out / f"frame_{int(frame['day'])}.png"
        paths.append(_save(fig, path))
    return paths
