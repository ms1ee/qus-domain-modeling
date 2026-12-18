"""Matplotlib figures for every simulation and analysis module (non-interactive backend)."""

import logging
from pathlib import Path
from typing import Dict, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    """Save a figure (creating the folder if needed) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("saved figure %s", path)
    return path


def plot_si_result(result: Dict, path, title: str = "SI model") -> Path:
    """Time series of S and I."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], color="tab:blue", label="Susceptible S")
    ax.plot(t, result["I"], color="tab:red", label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: Dict, path, R0_basic: Optional[float] = None) -> Path:
    """Time series of S, I, R (left) and the S-I phase diagram (right)."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, result["S"], color="tab:blue", label="S")
    ax1.plot(t, result["I"], color="tab:red", label="I")
    ax1.plot(t, result["R"], color="tab:green", label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()

    ax2.plot(result["S"], result["I"], color="purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="green", zorder=3, label="start")
    ax2.scatter([result["S"][-1]], [result["I"][-1]], color="black", zorder=3, label="end")
    ax2.set_xlabel("Susceptible S")
    ax2.set_ylabel("Infectious I")
    title = "SIR phase diagram (S-I)"
    if R0_basic is not None:
        title += f", R0={R0_basic:.3g}"
    ax2.set_title(title)
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result: Dict, path) -> Path:
    """Multi-state time series of S, E, I, R."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (basic R0={result.get('R0_basic', float('nan')):.3g})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(time, baseline: Dict, isolated: Dict, population: float, path) -> Path:
    """Infectious curves and cumulative infections before and after isolation measures."""
    t = np.asarray(time, dtype=float)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, baseline["I"], "--", color="tab:red", label="Without isolation")
    ax1.plot(t, isolated["I"], color="tab:blue", label="With isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals I")
    ax1.set_title("Infectious population")
    ax1.grid(alpha=0.3)
    ax1.legend()

    cum_base = population - baseline["S"] - baseline["Sq"]
    cum_iso = population - isolated["S"] - isolated["Sq"]
    ax2.plot(t, cum_base, "--", color="tab:red", label="Without isolation")
    ax2.plot(t, cum_iso, color="tab:blue", label="With isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Cumulative infected")
    ax2.set_title("Cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: Dict, path) -> Path:
    """Counts of S, E, I, R (solid) and isolated individuals (dashed) over time."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    if "isolated" in result:
        ax.plot(t, result["isolated"], "--", color="black", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots: Sequence[Dict], grid_size: float, out_dir) -> list:
    """Save one scatter-plot frame per snapshot as frame_<day>.png in ``out_dir``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["states"]
        isolated = snap["isolated"]
        for state, color in STATE_COLORS.items():
            mask = states == state
            free = mask & ~isolated
            held = mask & isolated
            ax.scatter(snap["x"][free], snap["y"][free], s=10, color=color, label=state)
            if np.any(held):
                ax.scatter(snap["x"][held], snap["y"][held], s=22, facecolors="none",
                           edgecolors=color, marker="s")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {int(snap['day'])} (squares = isolated)")
        ax.legend(loc="upper right", markerscale=1.5)
        paths.append(_save(fig, out_dir / f"frame_{int(snap['day'])}.png"))
    return paths
