"""Matplotlib figures for the models, real-data fit and spatial simulation."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:gray"}


def _save_figure(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_model(result: Mapping, path) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_sir_model(result: Mapping, path) -> Path:
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)
    t = result["time"]
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_seir_model(result: Mapping, path) -> Path:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_isolation_comparison(baseline: Mapping, isolated: Mapping, path) -> Path:
    """Compare transmission curves without and with isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = baseline["time"]
    ax1.plot(t, baseline["I"], "--", label="Without isolation")
    ax1.plot(t, isolated["I"], label="With isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Infectious population")
    ax1.legend()
    ax1.grid(alpha=0.3)

    total_b = sum(np.asarray(baseline[k]) for k in ("S", "E", "I", "Sq", "Eq", "H", "R"))
    total_i = sum(np.asarray(isolated[k]) for k in ("S", "E", "I", "Sq", "Eq", "H", "R"))
    ever_b = total_b - np.asarray(baseline["S"]) - np.asarray(baseline["Sq"])
    ever_i = total_i - np.asarray(isolated["S"]) - np.asarray(isolated["Sq"])
    ax2.plot(t, ever_b, "--", label="Without isolation")
    ax2.plot(t, ever_i, label="With isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Cumulative infected")
    ax2.set_title("Cumulative infections")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_spatial_timeseries(history: Mapping, path) -> Path:
    """Time series of the population states in the spatial simulation."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = history["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key)
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian transmission")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def save_spatial_frames(snapshots: Sequence[Mapping], grid_size: float, frames_dir) -> List[Path]:
    """Save one PNG per snapshot as frame_<day>.png showing positions and states."""
    frames_dir = Path(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["states"]
        x = snap["x"]
        y = snap["y"]
        for state, color in STATE_COLORS.items():
            mask = states == state
            ax.scatter(x[mask], y[mask], s=8, c=color, label=state)
        isolated = snap["isolated"]
        if isolated.any():
            ax.scatter(
                x[isolated], y[isolated], s=22, facecolors="none",
                edgecolors="black", linewidths=0.6, label="isolated",
            )
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = frames_dir / f"frame_{int(snap['day'])}.png"
        paths.append(_save_figure(fig, path))
    return paths


def plot_real_data_fit(time, observed, predictions: Mapping[str, Sequence[float]], path) -> Path:
    """Observed active cases against model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(time, observed, "k.", label="Observed I")
    for name, predicted in predictions.items():
        ax.plot(time, predicted, label=name)
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infectious cases")
    ax.set_title("Model fit to Hubei COVID-19 data")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)
