"""Matplotlib figure generation for all model outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: Union[str, Path]) -> Path:
    """Save a figure, creating the parent directory, and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def plot_si(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    time = result.get("time", np.arange(len(result["S"])))
    ax.plot(time, result["S"], label="Susceptible S")
    ax.plot(time, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(12, 5))
    time = result.get("time", np.arange(len(result["S"])))
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.set_xlabel("Susceptible S")
    ax_phase.set_ylabel("Infectious I")
    ax_phase.set_title("SIR phase diagram")
    ax_phase.grid(alpha=0.3)
    ax_time.plot(time, result["S"], label="S")
    ax_time.plot(time, result["I"], label="I")
    ax_time.plot(time, result["R"], label="R")
    ax_time.set_xlabel("Time (days)")
    ax_time.set_ylabel("Individuals")
    ax_time.set_title("SIR time series")
    ax_time.grid(alpha=0.3)
    ax_time.legend()
    return _save(fig, path)


def plot_seir(result: Mapping[str, object], path: Union[str, Path]) -> Path:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_isolation, without_isolation, path: Union[str, Path]) -> Path:
    """Compare infectious and removed curves with and without isolation."""
    fig, (ax_i, ax_r) = plt.subplots(1, 2, figsize=(12, 5))
    ax_i.plot(with_isolation.time, with_isolation.I, label="With isolation")
    ax_i.plot(without_isolation.time, without_isolation.I, "--", label="Without isolation")
    ax_i.set_xlabel("Time (days)")
    ax_i.set_ylabel("Infectious I")
    ax_i.set_title("Infectious population")
    ax_i.grid(alpha=0.3)
    ax_i.legend()
    ax_r.plot(with_isolation.time, with_isolation.R, label="With isolation")
    ax_r.plot(without_isolation.time, without_isolation.R, "--", label="Without isolation")
    ax_r.set_xlabel("Time (days)")
    ax_r.set_ylabel("Recovered R")
    ax_r.set_title("Recovered population")
    ax_r.grid(alpha=0.3)
    ax_r.legend()
    return _save(fig, path)


def plot_real_data_fit(
    days: np.ndarray,
    observed: np.ndarray,
    predictions: Mapping[str, np.ndarray],
    path: Union[str, Path],
) -> Path:
    """Observed cumulative cases against fitted model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.scatter(days, observed, s=12, color="black", label="Observed (cumulative confirmed)")
    for name, prediction in predictions.items():
        ax.plot(days, prediction, label=f"{name} fit")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Cumulative cases")
    ax.set_title("Hubei COVID-19 data: model fits")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: Mapping[str, object], path: Union[str, Path]) -> Path:
    """Daily counts of S, E, I, R and isolated individuals."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(time, result[state], label=state)
    ax.plot(time, result["isolated"], "--", color="gray", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(
    snapshots: Sequence[Dict[str, object]],
    grid_size: int,
    out_dir: Union[str, Path],
    every: int = 5,
) -> list:
    """Save one frame every ``every`` days as frame_<day>.png."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    saved = []
    for snapshot in snapshots:
        day = int(snapshot["day"])
        if day % every != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        x = np.asarray(snapshot["x"])
        y = np.asarray(snapshot["y"])
        states = np.asarray(snapshot["state"])
        isolated = np.asarray(snapshot["isolated"], dtype=bool)
        for state, color in STATE_COLORS.items():
            mask = states == state
            ax.scatter(x[mask & ~isolated], y[mask & ~isolated], s=8, color=color, label=state)
            ax.scatter(x[mask & isolated], y[mask & isolated], s=14, color=color,
                       marker="x", label=f"{state} (isolated)")
        ax.set_xlim(-0.5, grid_size - 0.5)
        ax.set_ylim(-0.5, grid_size - 0.5)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=6)
        saved.append(_save(fig, directory / f"frame_{day}.png"))
    return saved
