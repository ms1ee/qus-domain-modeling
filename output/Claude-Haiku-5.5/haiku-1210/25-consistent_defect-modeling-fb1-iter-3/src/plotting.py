"""Matplotlib figures for every model and the spatial simulation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402


def _finish(figure, path) -> Path:
    """Save a figure to ``path`` (creating folders) and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(target, dpi=120)
    plt.close(figure)
    return target


def _format_r0(value: float) -> str:
    return "inf" if math.isinf(value) else f"{value:.3f}"


def plot_si(result: Dict[str, np.ndarray], path) -> Path:
    """Time series of S and I for the SI model."""
    time = np.asarray(result["time"])
    figure, axis = plt.subplots(figsize=(8, 5))
    axis.plot(time, result["S"], label="Susceptible S")
    axis.plot(time, result["I"], label="Infectious I")
    axis.set_xlabel("Day")
    axis.set_ylabel("Population")
    axis.set_title("SI model time series")
    axis.grid(True, alpha=0.3)
    axis.legend()
    return _finish(figure, path)


def plot_sir(result: Dict[str, np.ndarray], path, basic_reproduction_number: float) -> Path:
    """Time series and S-I phase diagram of the SIR model."""
    time = np.asarray(result["time"])
    figure, axes = plt.subplots(1, 2, figsize=(12, 5))
    axis = axes[0]
    axis.plot(time, result["S"], label="S")
    axis.plot(time, result["I"], label="I")
    axis.plot(time, result["R"], label="R")
    axis.set_xlabel("Day")
    axis.set_ylabel("Population")
    axis.set_title(f"SIR time series (R0={_format_r0(basic_reproduction_number)})")
    axis.grid(True, alpha=0.3)
    axis.legend()

    axis = axes[1]
    axis.plot(result["S"], result["I"], color="tab:purple")
    axis.set_xlabel("Susceptible S")
    axis.set_ylabel("Infectious I")
    axis.set_title("SIR phase diagram (S-I)")
    axis.grid(True, alpha=0.3)
    return _finish(figure, path)


def plot_seir(result: Dict[str, np.ndarray], path) -> Path:
    """Multi-state time series of the SEIR model."""
    time = np.asarray(result["time"])
    figure, axis = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        axis.plot(time, result[key], label=key)
    axis.set_xlabel("Day")
    axis.set_ylabel("Population")
    axis.set_title("SEIR model time series")
    axis.grid(True, alpha=0.3)
    axis.legend()
    return _finish(figure, path)


def plot_isolation_comparison(
    baseline: Dict[str, np.ndarray], isolated: Dict[str, np.ndarray], path
) -> Path:
    """Infectious curves before/after isolation and the isolation-state compartments."""
    time = np.asarray(baseline["time"])
    figure, axes = plt.subplots(1, 2, figsize=(13, 5))
    axis = axes[0]
    axis.plot(time, baseline["I"], label="I without isolation")
    axis.plot(time, isolated["I"], label="I with isolation")
    axis.set_xlabel("Day")
    axis.set_ylabel("Infectious individuals")
    axis.set_title("Effect of isolation measures on transmission")
    axis.grid(True, alpha=0.3)
    axis.legend()

    axis = axes[1]
    for key in ("Sq", "Eq", "H"):
        axis.plot(np.asarray(isolated["time"]), isolated[key], label=key)
    axis.set_xlabel("Day")
    axis.set_ylabel("Individuals")
    axis.set_title("Isolation and hospital compartments")
    axis.grid(True, alpha=0.3)
    axis.legend()
    return _finish(figure, path)


def plot_spatial_timeseries(history: Dict[str, object], path) -> Path:
    """Daily counts of S, E, I, R and isolated individuals in the spatial model."""
    time = np.asarray(history["time"])
    figure, axis = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        axis.plot(time, history[key], label=key)
    axis.plot(time, history["isolated"], linestyle="--", label="isolated")
    axis.set_xlabel("Day")
    axis.set_ylabel("Individuals")
    axis.set_title("Spatial Brownian-motion SEIR time series")
    axis.grid(True, alpha=0.3)
    axis.legend()
    return _finish(figure, path)


def save_spatial_frames(
    frames: Sequence[Dict[str, object]], out_dir, grid_size: float
) -> List[Path]:
    """Save one PNG per snapshot as frame_<index>.png showing positions and states."""
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    saved: List[Path] = []
    for index, frame in enumerate(frames):
        figure, axis = plt.subplots(figsize=(6, 6))
        xs = np.asarray(frame["x"])
        ys = np.asarray(frame["y"])
        states = np.asarray(frame["states"])
        isolated = np.asarray(frame["isolated"], dtype=bool)
        for state, color in colors.items():
            mask = states == state
            if mask.any():
                axis.scatter(xs[mask], ys[mask], s=8, c=color, label=state)
        if isolated.any():
            axis.scatter(
                xs[isolated], ys[isolated], s=30, facecolors="none",
                edgecolors="black", label="isolated",
            )
        axis.set_xlim(0, grid_size)
        axis.set_ylim(0, grid_size)
        axis.set_title(f"Spatial spread, day {frame['day']}")
        axis.legend(loc="upper right", fontsize=8)
        saved.append(_finish(figure, directory / f"frame_{index}.png"))
    return saved
