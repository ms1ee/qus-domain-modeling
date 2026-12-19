"""Matplotlib figures for every model and analysis stage."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: Path | str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def plot_si_result(result: Dict[str, np.ndarray], path: Path | str) -> Path:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible (S)")
    ax.plot(days, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: Dict[str, np.ndarray], path: Path | str) -> Path:
    """Time series (left) and S-I phase diagram (right) for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax_time, ax_phase) = plt.subplots(1, 2, figsize=(12, 5))
    ax_time.plot(days, result["S"], label="S")
    ax_time.plot(days, result["I"], label="I")
    ax_time.plot(days, result["R"], label="R")
    ax_time.set_xlabel("Time (days)")
    ax_time.set_ylabel("Individuals")
    ax_time.set_title("SIR time series")
    ax_time.grid(alpha=0.3)
    ax_time.legend()

    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.set_xlabel("Susceptible S")
    ax_phase.set_ylabel("Infectious I")
    ax_phase.set_title("SIR phase diagram (S-I)")
    ax_phase.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result: Dict[str, np.ndarray], path: Path | str) -> Path:
    """Multi-state time series for the SEIR model."""
    days = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(days, result[state], label=state)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(
    before: Dict[str, np.ndarray],
    after: Dict[str, np.ndarray],
    population: float,
    path: Path | str,
) -> Path:
    """Compare infectious counts and cumulative infections with and without isolation."""
    days = np.arange(len(before["I"]))
    fig, (ax_i, ax_cum) = plt.subplots(1, 2, figsize=(12, 5))
    ax_i.plot(days, before["I"], "--", label="Without isolation")
    ax_i.plot(days, after["I"], label="With isolation")
    ax_i.set_xlabel("Time (days)")
    ax_i.set_ylabel("Infectious I")
    ax_i.set_title("Infectious population")
    ax_i.grid(alpha=0.3)
    ax_i.legend()

    ax_cum.plot(days, population - before["S"], "--", label="Without isolation")
    ax_cum.plot(days, population - after["S"], label="With isolation")
    ax_cum.set_xlabel("Time (days)")
    ax_cum.set_ylabel("Cumulative infected (N - S)")
    ax_cum.set_title("Cumulative infections")
    ax_cum.grid(alpha=0.3)
    ax_cum.legend()
    return _save(fig, path)


def plot_spatial_timeseries(series: Dict[str, np.ndarray], path: Path | str) -> Path:
    """Counts of each state and isolated individuals over time."""
    days = np.arange(len(series["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(days, series[state], color=STATE_COLORS[state], label=state)
    ax.plot(days, series["isolated"], color="black", linestyle="--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frame(individuals: Sequence, grid_size: float, day: int, path: Path | str) -> Path:
    """Scatter plot of individual positions colored by infection state."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        points = [(ind.x, ind.y) for ind in individuals if ind.state == state]
        if points:
            arr = np.array(points)
            ax.scatter(arr[:, 0], arr[:, 1], s=8, c=color, label=f"{state} ({len(points)})")
    isolated = [(ind.x, ind.y) for ind in individuals if ind.is_isolated]
    if isolated:
        arr = np.array(isolated)
        ax.scatter(arr[:, 0], arr[:, 1], s=30, facecolors="none",
                   edgecolors="black", linewidths=0.6, label=f"isolated ({len(isolated)})")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {day}")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)
