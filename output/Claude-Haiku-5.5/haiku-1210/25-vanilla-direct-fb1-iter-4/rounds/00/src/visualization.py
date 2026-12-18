"""Matplotlib figures for model results, isolation comparison, spatial
time series and spatial animation frames."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path) -> str:
    """Save a figure to ``path`` (creating folders) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si(result: dict, path) -> str:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set(xlabel="Day", ylabel="Individuals", title="SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir(result: dict, path, basic_reproduction_number: Optional[float] = None) -> str:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram")
    ax1.grid(alpha=0.3)
    for key in ("S", "I", "R"):
        ax2.plot(t, result[key], label=key)
    title = "SIR time series"
    if basic_reproduction_number is not None:
        title += f" (R0 = {basic_reproduction_number:.3f})"
    ax2.set(xlabel="Day", ylabel="Individuals", title=title)
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir(result: dict, path) -> str:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set(xlabel="Day", ylabel="Individuals",
           title=f"SEIR model (R0 = {result['R0_basic']:.3f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path) -> str:
    """Compare infectious and hospitalised curves with and without isolation."""
    t = np.asarray(isolated["time"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, baseline["I"], "--", label="Without isolation (q=0)")
    ax1.plot(t, isolated["I"], label="With isolation")
    ax1.set(xlabel="Day", ylabel="Infectious I", title="Infectious population")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, baseline["H"], "--", label="Without isolation (q=0)")
    ax2.plot(t, isolated["H"], label="With isolation")
    ax2.set(xlabel="Day", ylabel="Hospitalised H", title="Hospital treatment")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_spatial_timeseries(result: dict, path, baseline: Optional[dict] = None) -> str:
    """Time series of S, E, I, R (and isolated count) on the spatial grid."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=f"{key} (isolation)")
    ax.plot(t, result["isolated"], color="black", label="Isolated (isolation)")
    if baseline is not None:
        ax.plot(t, baseline["I"], "--", color="tab:red", label="I (no isolation)")
    ax.set(xlabel="Day", ylabel="Individuals",
           title="Spatial Brownian SEIR model")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frames(frames: List[dict], out_dir, grid_size: float) -> List[str]:
    """Save one PNG per day named frame_<day>.png showing positions and states."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for frame in frames:
        fig, ax = plt.subplots(figsize=(5, 5))
        states = frame["states"]
        isolated = frame["isolated"]
        for state, color in STATE_COLORS.items():
            free = (states == state) & ~isolated
            iso = (states == state) & isolated
            ax.scatter(frame["x"][free], frame["y"][free], s=6, c=color, label=state)
            ax.scatter(frame["x"][iso], frame["y"][iso], s=18, facecolors="none",
                       edgecolors=color, linewidths=0.8)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {frame['day']} (open circles = isolated)")
        ax.legend(loc="upper right", fontsize=7)
        path = out / f"frame_{frame['day']}.png"
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(str(path))
    return paths
