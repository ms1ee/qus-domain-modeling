"""Matplotlib figures for all models (saved as PNG files)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig: plt.Figure, path: Union[str, Path]) -> Path:
    """Save a figure to disk, creating parent directories and closing it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result: Dict[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Time series of S and I for the SI model."""
    s, i = np.asarray(result["S"]), np.asarray(result["I"])
    t = np.arange(len(i))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, s, label="Susceptible (S)")
    ax.plot(t, i, label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model simulation")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: Dict[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Time series (left) and S-I phase diagram (right) for the SIR model."""
    s, i, r = (np.asarray(result[k]) for k in ("S", "I", "R"))
    t = np.arange(len(i))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, s, label="S")
    ax1.plot(t, i, label="I")
    ax1.plot(t, r, label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(s, i, color="tab:purple")
    ax2.scatter([s[0]], [i[0]], color="green", label="start")
    ax2.scatter([s[-1]], [i[-1]], color="red", label="end")
    ax2.set_xlabel("Susceptible (S)")
    ax2.set_ylabel("Infectious (I)")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result: Dict[str, Any], path: Union[str, Path]) -> Path:
    """Multi-state time series for the SEIR model."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, np.asarray(result[key]), label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model simulation")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(
    baseline: Dict[str, np.ndarray], isolated: Dict[str, np.ndarray], path: Union[str, Path]
) -> Path:
    """Compare transmission curves without isolation (baseline) and with isolation."""
    t = np.arange(len(isolated["I"]))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    infectious_base = np.asarray(baseline["I"]) + np.asarray(baseline["H"])
    infectious_iso = np.asarray(isolated["I"]) + np.asarray(isolated["H"])
    axes[0].plot(t, infectious_base, "--", label="without isolation")
    axes[0].plot(t, infectious_iso, label="with isolation")
    axes[0].set_title("Infectious (I + H)")
    exposed_base = np.asarray(baseline["E"]) + np.asarray(baseline["Eq"])
    exposed_iso = np.asarray(isolated["E"]) + np.asarray(isolated["Eq"])
    axes[1].plot(t, exposed_base, "--", label="without isolation")
    axes[1].plot(t, exposed_iso, label="with isolation")
    axes[1].set_title("Exposed (E + Eq)")
    axes[2].plot(t, np.asarray(baseline["R"]), "--", label="without isolation")
    axes[2].plot(t, np.asarray(isolated["R"]), label="with isolation")
    axes[2].set_title("Recovered (R)")
    isolated_total = np.asarray(isolated["Sq"]) + np.asarray(isolated["Eq"])
    axes[2].plot(t, isolated_total, ":", label="isolated (Sq + Eq), with isolation")
    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Isolation measures: transmission before and after isolation")
    return _save(fig, path)


def plot_spatial_timeseries(
    result: Dict[str, Any],
    path: Union[str, Path],
    comparison: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Path:
    """Spatial model time series: state counts and infectious counts per strategy."""
    t = np.asarray(result["time"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax1.plot(t, np.asarray(result[key]), label=label, color=STATE_COLORS[key])
    ax1.plot(t, np.asarray(result["isolated"]), "k:", label="Isolated")
    ax1.set_title("Spatial SEIR: population states (with isolation)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)
    if comparison:
        for label, series in comparison.items():
            ax2.plot(np.asarray(series["time"]), np.asarray(series["I"]), label=label)
    else:
        ax2.plot(t, np.asarray(result["I"]), label="infectious")
    ax2.set_title("Infectious individuals by isolation strategy")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Infectious individuals")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def save_spatial_frames(
    snapshots: List[Dict[str, Any]], grid_size: float, frames_dir: Union[str, Path]
) -> List[Path]:
    """Save one PNG per snapshot as frame_<day>.png showing positions and states."""
    frames_dir = Path(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(snap["states"])
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        for state, color in STATE_COLORS.items():
            mask = states == state
            free = mask & ~isolated
            iso = mask & isolated
            if free.any():
                ax.scatter(x[free], y[free], s=8, color=color, label=state, alpha=0.8)
            if iso.any():
                ax.scatter(x[iso], y[iso], s=14, color=color, edgecolors="black", linewidths=0.6)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']} (black edge = isolated)")
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        if ax.get_legend_handles_labels()[0]:
            ax.legend(loc="upper right", fontsize=7, markerscale=2)
        path = frames_dir / f"frame_{int(snap['day'])}.png"
        fig.tight_layout()
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_real_data_fit(
    days: np.ndarray,
    observed_i: np.ndarray,
    observed_r: np.ndarray,
    predictions: Dict[str, Dict[str, np.ndarray]],
    path: Union[str, Path],
) -> Path:
    """Overlay model predictions for I and R on the observed Hubei data."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    ax1.plot(days, observed_i, "ko", ms=3, label="observed I")
    ax2.plot(days, observed_r, "ko", ms=3, label="observed R")
    for name, pred in predictions.items():
        if not pred:
            continue
        if "I" in pred:
            ax1.plot(days, pred["I"], label=name)
        if "R" in pred:
            ax2.plot(days, pred["R"], label=name)
    ax1.set_title("Active infected: observed vs fitted")
    ax2.set_title("Removed (deaths + discharges): observed vs fitted")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day index")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _save(fig, path)
