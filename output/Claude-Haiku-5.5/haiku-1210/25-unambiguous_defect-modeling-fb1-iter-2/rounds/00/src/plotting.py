"""Matplotlib figure generation for all model outputs."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

LOGGER = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path: object) -> Path:
    """Save and close a figure."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    LOGGER.info("Saved figure %s", out)
    return out


def plot_si_result(result: Mapping[str, np.ndarray], path: object) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)", color=STATE_COLORS["S"])
    ax.plot(t, result["I"], label="I (infectious)", color=STATE_COLORS["I"])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir_result(result: Mapping[str, np.ndarray], path: object) -> Path:
    """Time series (left) and S-I phase diagram (right) for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, result["S"], label="S", color=STATE_COLORS["S"])
    ax1.plot(t, result["I"], label="I", color=STATE_COLORS["I"])
    ax1.plot(t, result["R"], label="R", color=STATE_COLORS["R"])
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("SIR time series")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(result["S"], result["I"], color="purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax2.scatter([result["S"][-1]], [result["I"][-1]], color="black", label="end")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S-I plane)")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir_result(result: Mapping[str, object], path: object) -> Path:
    """Multi-state time series (left) and S-I phase diagram (right) for SEIR."""
    t = np.asarray(result["time"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for key in ("S", "E", "I", "R"):
        ax1.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("SEIR multi-state time series")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(result["S"], result["I"], color="purple")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SEIR phase diagram (S-I plane)")
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(
    baseline: Mapping[str, np.ndarray], isolated: Mapping[str, np.ndarray], path: object
) -> Path:
    """Compare transmission with and without isolation measures."""
    t = np.asarray(baseline["time"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, baseline["I"], color="tab:red", label="I (no isolation)")
    ax1.plot(t, isolated["I"], color="tab:red", linestyle="--", label="I (with isolation)")
    ax1.plot(t, baseline["E"], color="tab:orange", label="E (no isolation)")
    ax1.plot(t, isolated["E"], color="tab:orange", linestyle="--", label="E (with isolation)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Transmission with vs. without isolation")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)
    ax2.plot(t, isolated["Sq"], label="Sq (isolated susceptible)")
    ax2.plot(t, isolated["Eq"], label="Eq (isolated exposed)")
    ax2.plot(t, isolated["H"], label="H (hospital)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Isolation and hospital compartments")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_spatial_timeseries(result: Mapping[str, np.ndarray], path: object,
                            title: str = "Spatial SEIR with Brownian motion") -> Path:
    """Compartment counts over time for the spatial model."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], label="isolated", color="black", linestyle=":")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def draw_spatial_frame(individuals: Sequence[object], grid_size: float, day: int, path: object) -> Path:
    """Render positions and infection states of all individuals for one day."""
    fig, ax = plt.subplots(figsize=(6, 6))
    xs = np.array([ind.x for ind in individuals], dtype=float)
    ys = np.array([ind.y for ind in individuals], dtype=float)
    states = np.array([ind.state for ind in individuals])
    isolated = np.array([ind.is_isolated for ind in individuals], dtype=bool)
    for state in ("S", "E", "I", "R"):
        mask = states == state
        free = mask & ~isolated
        locked = mask & isolated
        if free.any():
            ax.scatter(xs[free], ys[free], s=8, c=STATE_COLORS[state], label=state)
        if locked.any():
            ax.scatter(xs[locked], ys[locked], s=16, c=STATE_COLORS[state], marker="x")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread - day {day} (x = isolated)")
    ax.set_xlabel("x (grid units)")
    ax.set_ylabel("y (grid units)")
    ax.legend(loc="upper right", fontsize=8, markerscale=2)
    return _finish(fig, path)


def make_frame_callback(out_dir: object, grid_size: float, interval: int) -> Callable:
    """Create a callback that saves frame_<k>.png every ``interval`` days.

    The returned callable has an attribute ``saved_paths`` listing the frames.
    """
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    counter = {"index": 0}
    saved: List[Path] = []

    def callback(day: int, individuals: Sequence[object]) -> None:
        if day % interval != 0:
            return
        path = directory / f"frame_{counter['index']}.png"
        draw_spatial_frame(individuals, grid_size, day, path)
        saved.append(path)
        counter["index"] += 1

    callback.saved_paths = saved  # type: ignore[attr-defined]
    return callback
