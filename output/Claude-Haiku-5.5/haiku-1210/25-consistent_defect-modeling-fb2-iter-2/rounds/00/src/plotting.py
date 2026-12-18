"""Matplotlib figures for every module (PRD 2.1, 2.2, 2.3, 2.4)."""
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> str:
    """Save and close a figure, creating the parent directory if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si(t, S, I, path) -> str:
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, S, label="Susceptible S", color="tab:blue")
    ax.plot(t, I, label="Infectious I", color="tab:red")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(S, I, R, t, path) -> str:
    """SIR phase diagram (S vs I) and time series."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(S, I, color="purple")
    ax1.scatter([S[0]], [I[0]], color="green", label="start")
    ax1.set_xlabel("S")
    ax1.set_ylabel("I")
    ax1.set_title("SIR phase diagram (S-I plane)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, S, label="S", color="tab:blue")
    ax2.plot(t, I, label="I", color="tab:red")
    ax2.plot(t, R, label="R", color="tab:green")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(t, S, E, I, R, path) -> str:
    """Multi-state SEIR time series."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for label, series in (("S", S), ("E", E), ("I", I), ("R", R)):
        ax.plot(t, series, label=label, color=STATE_COLORS[label])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(t, baseline: dict, isolation: dict, path) -> str:
    """Compare infectious curves and isolated populations with/without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, baseline["I"], label="I without isolation", color="tab:red", linestyle="--")
    ax1.plot(t, isolation["I"], label="I with isolation", color="tab:red")
    ax1.plot(t, baseline["E"], label="E without isolation", color="tab:orange", linestyle="--")
    ax1.plot(t, isolation["E"], label="E with isolation", color="tab:orange")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Transmission curves before/after isolation")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, isolation["isolated"], label="Sq+Eq+H (isolated/hospitalized)",
             color="tab:purple")
    ax2.plot(t, isolation["R"], label="R with isolation", color="tab:green")
    ax2.plot(t, baseline["R"], label="R without isolation", color="tab:green", linestyle="--")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("Isolated population and recovered")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(t, history: dict, path) -> str:
    """Spatial model state counts over time."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, history[state], label=state, color=STATE_COLORS[state])
    ax.plot(t, history["isolated"], label="isolated", color="black", linestyle=":")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(snapshot: dict, grid_size: int, path) -> str:
    """Scatter plot of individual positions and infection status for one day."""
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    states = snapshot["state"]
    x = snapshot["x"]
    y = snapshot["y"]
    isolated = snapshot["isolated"]
    for state, color in STATE_COLORS.items():
        mask = states == state
        free = mask & ~isolated
        iso = mask & isolated
        if np.any(free):
            ax.scatter(x[free], y[free], s=8, color=color, label=state)
        if np.any(iso):
            ax.scatter(x[iso], y[iso], s=14, color=color, marker="x")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Day {snapshot['day']} (x = isolated)")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def save_spatial_frames(snapshots: list, directory, grid_size: int) -> list:
    """Save one PNG per snapshot as frame_<day>.png."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        path = directory / f"frame_{snap['day']}.png"
        paths.append(plot_spatial_frame(snap, grid_size, path))
    return paths


def plot_fit(t, observed: dict, predictions: dict, path) -> str:
    """Observed I and R against the fitted model predictions."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, observed["I"], "k.", label="observed I")
    ax2.plot(t, observed["R"], "k.", label="observed R")
    colors = {"SIR": "tab:blue", "SEIR": "tab:red"}
    for name, pred in predictions.items():
        if not pred:
            continue
        ax1.plot(t, pred["I"], color=colors.get(name, "gray"), label=f"{name} fit")
        ax2.plot(t, pred["R"], color=colors.get(name, "gray"), label=f"{name} fit")
    ax1.set_title("Active infected I(t): data vs fit")
    ax2.set_title("Removed R(t): data vs fit")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)
