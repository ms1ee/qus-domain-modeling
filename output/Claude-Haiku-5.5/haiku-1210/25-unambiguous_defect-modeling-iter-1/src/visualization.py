"""Matplotlib figures for every model, comparison and animation frame."""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: figures are only written to disk
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLOURS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("Saved figure %s", path)
    return path


def plot_si_result(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible S")
    ax.plot(days, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: dict, path) -> Path:
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S-I plane)")
    ax1.grid(alpha=0.3)
    ax2.plot(days, result["S"], label="S")
    ax2.plot(days, result["I"], label="I")
    ax2.plot(days, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result: dict, path) -> Path:
    """Multi-state time series of the SEIR model."""
    days = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(days, result[key], label=label, color=STATE_COLOURS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_isolation: dict, without_isolation: dict, path) -> Path:
    """Compare transmission curves with and without isolation measures."""
    days = with_isolation["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(days, without_isolation["I"], "--", label="Infectious, no isolation")
    ax1.plot(days, with_isolation["I"], label="Infectious, with isolation")
    ax1.plot(days, without_isolation["H"], "--", label="Hospitalised, no isolation")
    ax1.plot(days, with_isolation["H"], label="Hospitalised, with isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Infectious and hospitalised populations")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)

    cum_without = without_isolation["S"][0] - without_isolation["S"] - without_isolation["Sq"]
    cum_with = with_isolation["S"][0] - with_isolation["S"] - with_isolation["Sq"]
    ax2.plot(days, cum_without, "--", label="No isolation")
    ax2.plot(days, cum_with, label="With isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals ever infected")
    ax2.set_title("Cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(history: dict, path) -> Path:
    """Time series of state counts of the spatial Brownian model."""
    days = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(days, history[key], label=key, color=STATE_COLOURS[key])
    ax.plot(days, history["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frame(individuals, day: int, grid_size: float, path) -> Path:
    """Draw individual positions coloured by health state; isolated ones are hollow squares."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, colour in STATE_COLOURS.items():
        points = np.array(
            [(ind.x, ind.y, float(ind.is_isolated)) for ind in individuals if ind.state == state],
            dtype=float,
        )
        if points.size == 0:
            continue
        free = points[points[:, 2] == 0.0]
        isolated = points[points[:, 2] == 1.0]
        if free.size:
            ax.scatter(free[:, 0], free[:, 1], s=8, c=colour, label=state)
        if isolated.size:
            ax.scatter(isolated[:, 0], isolated[:, 1], s=16, facecolors="none",
                       edgecolors=colour, marker="s", label=f"{state} (isolated)")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {day}")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path)


def make_frame_callback(output_dir, interval: int = 5, grid_size: float = 50):
    """Create a snapshot callback that saves frame_<index>.png every ``interval`` days.

    Returns:
        (callback, saved_frames): the callback to pass to run_simulation and a
        list that is filled with dicts (frame_index, day, file_path).
    """
    if interval < 1:
        raise ValueError("frame interval must be at least 1")
    out = Path(output_dir)
    saved: list[dict] = []

    def callback(day, individuals):
        if day % interval != 0:
            return
        index = day // interval
        path = out / f"frame_{index}.png"
        save_spatial_frame(individuals, day, grid_size, path)
        saved.append({"frame_index": index, "day": day, "file_path": str(path)})

    return callback, saved
