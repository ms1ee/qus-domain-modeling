"""Matplotlib figure generation for all models and analyses."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DPI = 120
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return str(path)


def plot_si(result: dict, path) -> str:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set(title="SI model simulation", xlabel="Time (days)", ylabel="Individuals")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path) -> str:
    """Time series plus S-I and R-I phase diagrams for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    ax = axes[0]
    for key, label in (("S", "Susceptible"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], label=label)
    ax.set(title="SIR time series", xlabel="Time (days)", ylabel="Individuals")
    ax.legend()
    ax.grid(alpha=0.3)
    axes[1].plot(result["S"], result["I"], color="tab:red")
    axes[1].set(title="Phase diagram S-I", xlabel="Susceptible S", ylabel="Infectious I")
    axes[1].grid(alpha=0.3)
    axes[2].plot(result["R"], result["I"], color="tab:green")
    axes[2].set(title="Phase diagram R-I", xlabel="Recovered R", ylabel="Infectious I")
    axes[2].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path) -> str:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=label)
    ax.set(title="SEIR model simulation", xlabel="Time (days)", ylabel="Individuals")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: Dict[str, np.ndarray],
                              isolated: Dict[str, np.ndarray], path) -> str:
    """Compare transmission curves before (baseline) and after isolation."""
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    panels = (("I", "Infectious I"), ("E", "Exposed E"), ("H", "Hospitalised H"))
    for ax, (key, title) in zip(axes, panels):
        ax.plot(baseline["time"], baseline[key], "--", color="gray", label="Without isolation")
        ax.plot(isolated["time"], isolated[key], color="tab:red", label="With isolation")
        ax.set(title=f"{title}: isolation effect", xlabel="Time (days)", ylabel="Individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path, baseline: Optional[dict] = None) -> str:
    """Compartment counts over time, and infectious counts with/without isolation."""
    t = result["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for key in ("S", "E", "I", "R"):
        ax1.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax1.plot(t, result["isolated"], "k:", label="isolated")
    ax1.set(title="Spatial Brownian SEIR: state counts", xlabel="Time (days)",
            ylabel="Individuals")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["I"], color="tab:red", label="Infectious (with isolation)")
    if baseline is not None:
        ax2.plot(t, baseline["I"], "--", color="gray", label="Infectious (no isolation)")
    ax2.set(title="Isolation inhibition of transmission", xlabel="Time (days)",
            ylabel="Infectious individuals")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots: List[dict], out_dir, grid_size: int) -> List[dict]:
    """Render one PNG per snapshot (frame_<day>.png). Returns frame descriptors."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    frames: List[dict] = []
    for index, snap in enumerate(snapshots):
        day = int(snap["day"])
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        states = np.asarray(snap["state"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        fig, ax = plt.subplots(figsize=(6.5, 6.5))
        for code, color in STATE_COLORS.items():
            mask = states == code
            if mask.any():
                ax.scatter(x[mask], y[mask], s=10, c=color, label=code, edgecolors="none")
            iso_mask = mask & isolated
            if iso_mask.any():
                ax.scatter(x[iso_mask], y[iso_mask], s=26, facecolors="none",
                           edgecolors="k", linewidths=0.6)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {day} (circles = isolated)")
        ax.legend(loc="upper right", markerscale=1.5, fontsize=8)
        path = out_dir / f"frame_{day}.png"
        _save(fig, path)
        frames.append({"frame_index": index, "file_path": str(path), "day": day})
    return frames


def plot_real_data_fit(days, observed_I, fitted_I, observed_R, fitted_R, path) -> str:
    """Observed versus fitted infectious and recovered series."""
    t = np.arange(len(observed_I)) if days is None else np.asarray(days)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, observed_I, "o", ms=3, label="observed I")
    ax1.plot(t, fitted_I, label="fitted I")
    ax1.set(title="Infectious: observed vs fitted", xlabel="Day index", ylabel="Individuals")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, observed_R, "o", ms=3, label="observed R")
    ax2.plot(t, fitted_R, label="fitted R")
    ax2.set(title="Recovered: observed vs fitted", xlabel="Day index", ylabel="Individuals")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)
