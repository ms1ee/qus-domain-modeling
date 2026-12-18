"""Matplotlib figures for all models. Uses the non-interactive Agg backend."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping, Union

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: Union[str, Path]) -> Path:
    """Save and close a figure, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("SIR time series")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.set_xlabel("Susceptible S")
    ax2.set_ylabel("Infectious I")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result: Mapping[str, Any], path: Union[str, Path]) -> Path:
    """Multi-state time series of S, E, I, R for the SEIR model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], label=state, color=STATE_COLORS[state])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(f"SEIR model (R0 = {result.get('R0_basic', float('nan')):.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(time: np.ndarray, baseline: Mapping[str, np.ndarray],
                              isolation: Mapping[str, np.ndarray],
                              path: Union[str, Path]) -> Path:
    """Compare transmission curves with and without isolation measures."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    ax = axes[0, 0]
    ax.plot(time, baseline["I"], "--", label="I without isolation")
    ax.plot(time, isolation["I"], label="I with isolation")
    ax.set_title("Infectious individuals")
    ax = axes[0, 1]
    ax.plot(time, baseline["E"], "--", label="E without isolation")
    ax.plot(time, isolation["E"], label="E with isolation")
    ax.set_title("Exposed individuals")
    ax = axes[1, 0]
    ax.plot(time, isolation["Sq"], label="Sq (susceptible isolated)")
    ax.plot(time, isolation["Eq"], label="Eq (exposed isolated)")
    ax.plot(time, isolation["H"], label="H (hospitalised)")
    ax.set_title("Isolated and hospitalised compartments")
    ax = axes[1, 1]
    ax.plot(time, baseline["R"], "--", label="R without isolation")
    ax.plot(time, isolation["R"], label="R with isolation")
    ax.set_title("Recovered individuals")
    for ax in axes.ravel():
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures on the seven-state SEIR model")
    return _save(fig, path)


def plot_spatial_timeseries(history: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Time series of state counts and isolated individuals in the spatial model."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, history[state], label=state, color=STATE_COLORS[state])
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Brownian motion spatial transmission")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(snapshot: Mapping[str, np.ndarray], grid_size: float,
                       path: Union[str, Path], day: int) -> Path:
    """Scatter plot of individual positions colored by infection status."""
    fig, ax = plt.subplots(figsize=(6, 6))
    states = snapshot["state"]
    isolated = snapshot["isolated"]
    for state in ("S", "E", "I", "R"):
        mask = (states == state) & ~isolated
        ax.scatter(snapshot["x"][mask], snapshot["y"][mask], s=8,
                   color=STATE_COLORS[state], label=state)
    mask = isolated
    if mask.any():
        ax.scatter(snapshot["x"][mask], snapshot["y"][mask], s=14, marker="x",
                   color="black", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {day}")
    ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
    return _save(fig, path)
