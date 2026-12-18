"""Matplotlib figure generation for all model modules (non-interactive Agg backend)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    """Save a figure to disk, creating directories, and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def plot_si_result(result: Mapping[str, Any], path) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: Mapping[str, Any], path) -> Path:
    """Time series and S-I phase diagram for the SIR model."""
    t = np.asarray(result.get("time", np.arange(len(result["S"]))))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for key in ("S", "I", "R"):
        ax1.plot(t, result[key], label=key)
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Number of individuals")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S-I)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result: Mapping[str, Any], path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = np.asarray(result.get("time", np.arange(len(result["S"]))))
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: Mapping[str, Any], isolated: Mapping[str, Any],
                              path) -> Path:
    """Compare transmission curves without and with isolation measures."""
    t = np.asarray(baseline["time"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, baseline["I"], label="I without isolation (q=0)")
    ax1.plot(t, isolated["I"], label="I with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Effect of isolation on infectious population")
    ax1.grid(alpha=0.3)
    ax1.legend()
    base_cum = baseline["E"] + baseline["I"] + baseline["Eq"] + baseline["H"] + baseline["R"]
    iso_cum = isolated["E"] + isolated["I"] + isolated["Eq"] + isolated["H"] + isolated["R"]
    ax2.plot(t, base_cum, label="ever infected without isolation (q=0)")
    ax2.plot(t, iso_cum, label="ever infected with isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Cumulative infections (E+I+Eq+H+R)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def save_spatial_frame(individuals: Sequence[Any], day: int, grid_size: float, path) -> Path:
    """Scatter plot of individual positions coloured by infection status."""
    fig, ax = plt.subplots(figsize=(5, 5))
    for state, color in STATE_COLORS.items():
        pts = [(ind.x, ind.y) for ind in individuals if ind.state == state]
        if pts:
            xs, ys = zip(*pts)
            ax.scatter(xs, ys, s=8, c=color, label=state)
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Spatial spread - day {day}")
    ax.set_xlabel("x (grid units)")
    ax.set_ylabel("y (grid units)")
    ax.legend(loc="upper right", fontsize=7, markerscale=2)
    return _save(fig, path)


def plot_spatial_timeseries(histories: Mapping[str, Mapping[str, Any]], path) -> Path:
    """Compare S, E, I, R counts over time for one or more spatial simulation runs."""
    fig, axes = plt.subplots(1, len(histories), figsize=(6 * len(histories), 5), squeeze=False)
    for ax, (label, hist) in zip(axes[0], histories.items()):
        for state in ("S", "E", "I", "R"):
            ax.plot(hist["day"], hist[state], label=state, color=STATE_COLORS[state])
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.set_title(f"Spatial Brownian model: {label}")
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def plot_prediction_fit(time: Sequence[float], observed: Sequence[float],
                        predictions: Mapping[str, Sequence[float]], path) -> Path:
    """Overlay observed active infections with model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(time, observed, "k.", label="observed I (Hubei data)")
    for name, pred in predictions.items():
        ax.plot(time[:len(pred)], pred, label=f"{name} prediction")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infections")
    ax.set_title("Model fit to observed data")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


__all__: List[str] = [
    "plot_si_result", "plot_sir_result", "plot_seir_result", "plot_isolation_comparison",
    "save_spatial_frame", "plot_spatial_timeseries", "plot_prediction_fit",
]
