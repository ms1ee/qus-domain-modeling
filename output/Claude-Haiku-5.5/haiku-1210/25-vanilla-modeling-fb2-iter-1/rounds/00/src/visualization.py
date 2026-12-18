"""Matplotlib figures for all model outputs (non-interactive Agg backend)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path) -> Path:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(str(file_path), dpi=120)
    plt.close(fig)
    return file_path


def _time(result: Dict[str, Any]) -> np.ndarray:
    if "time" in result:
        return np.asarray(result["time"], dtype=float)
    return np.arange(len(result["S"]), dtype=float)


def plot_si(result: Dict[str, Any], path) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = _time(result)
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: Dict[str, Any], path) -> Path:
    """Time series (left) and S-I phase diagram (right) for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = _time(result)
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()

    ax2.plot(result["S"], result["I"], color="tab:red")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3, label="start")
    ax2.set_xlabel("Susceptible S")
    ax2.set_ylabel("Infectious I")
    ax2.set_title("SIR phase diagram (S-I plane)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result: Dict[str, Any], path) -> Path:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = _time(result)
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: Dict[str, Any], isolated: Dict[str, Any], path) -> Path:
    """Compare infectious curves and ever-infected proxy with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(_time(baseline), baseline["I"], "--", label="Without isolation (q=0)")
    ax1.plot(_time(isolated), isolated["I"], "-", label="With isolation (PRD parameters)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals I")
    ax1.set_title("Effect of isolation on infectious curve")
    ax1.grid(alpha=0.3)
    ax1.legend()

    def ever_infected(res):
        return res["E"] + res["Eq"] + res["I"] + res["H"] + res["R"]

    ax2.plot(_time(baseline), ever_infected(baseline), "--", label="Without isolation (q=0)")
    ax2.plot(_time(isolated), ever_infected(isolated), "-", label="With isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Ever-infected proxy (E+Eq+I+H+R)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: Dict[str, np.ndarray], path) -> Path:
    """Time series of state counts and isolated individuals for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = np.asarray(result["time"], dtype=float)
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.plot(t, result["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frame(frame: Dict[str, Any], grid_size: float, path) -> Path:
    """Scatter plot of individual positions coloured by health state."""
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    fig, ax = plt.subplots(figsize=(6, 6))
    x = np.asarray(frame["x"])
    y = np.asarray(frame["y"])
    states = np.asarray(frame["state"])
    isolated = np.asarray(frame["isolated"], dtype=bool)
    for state, color in colors.items():
        mask = states == state
        ax.scatter(x[mask], y[mask], s=8, c=color, label=state)
    if isolated.any():
        ax.scatter(x[isolated], y[isolated], s=40, facecolors="none",
                   edgecolors="k", linewidths=0.7, label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread, day {frame['day']}")
    ax.set_xlabel("x (grid units)")
    ax.set_ylabel("y (grid units)")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def save_spatial_frames(frames: Sequence[Dict[str, Any]], grid_size: float,
                        out_dir) -> List[str]:
    """Save animation frames as frame_0.png, frame_1.png, ... in ``out_dir``."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    paths: List[str] = []
    for index, frame in enumerate(frames):
        path = directory / ("frame_%d.png" % index)
        plot_spatial_frame(frame, grid_size, path)
        paths.append(str(path))
    return paths
