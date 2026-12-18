"""Plotting functions for model results, isolation comparison and spatial frames."""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result: Mapping, path) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model: time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result: Mapping, path) -> Path:
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    S, I, R = result["S"], result["I"], result["R"]
    t = np.arange(len(S))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(S, I, color="tab:purple")
    axes[0].scatter([S[0]], [I[0]], color="black", zorder=3, label="start")
    axes[0].set_xlabel("S (susceptible)")
    axes[0].set_ylabel("I (infectious)")
    axes[0].set_title("SIR phase diagram")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(t, S, label="S")
    axes[1].plot(t, I, label="I")
    axes[1].plot(t, R, label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result: Mapping, path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "S"), ("E", "E (exposed)"), ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(f"SEIR model (R0 = {result.get('R0_basic', float('nan')):.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: Mapping, isolated: Mapping, path) -> Path:
    """Compare transmission curves before (baseline) and after isolation measures."""
    t = baseline["time"]
    panels = [
        ("I", "Infectious I"),
        ("H", "Hospitalised H"),
        ("E", "Exposed E"),
        ("R", "Recovered R"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    for ax, (key, title) in zip(axes.ravel(), panels):
        ax.plot(t, baseline[key], label="without isolation", linestyle="--")
        ax.plot(t, isolated[key], label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(result: Mapping, path) -> Path:
    """Time series of compartment counts and isolated individuals for the spatial model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], label="isolated", color="black", linestyle="--")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion model: time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(snapshot: Mapping, grid_size: int, path) -> Path:
    """Scatter plot of individual positions coloured by infection status."""
    x, y = snapshot["x"], snapshot["y"]
    states = snapshot["state"]
    isolated = snapshot["isolated"]
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        mask = states == state
        ax.scatter(x[mask], y[mask], s=8, color=color, label=state)
    if np.any(isolated):
        ax.scatter(
            x[isolated],
            y[isolated],
            s=30,
            facecolors="none",
            edgecolors="black",
            linewidths=0.6,
            label="isolated",
        )
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path)
