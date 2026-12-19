"""Matplotlib figures for classic models, isolation comparison and spatial spread."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

PathLike = Union[str, Path]
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:gray"}


def _save_figure(fig, path: PathLike, dpi: int) -> Path:
    """Save and close a figure, creating parent folders if needed."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(file_path, dpi=dpi)
    plt.close(fig)
    return file_path


def plot_si_model(result: Mapping[str, np.ndarray], path: PathLike, dpi: int = 150) -> Path:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], color="tab:blue", label="Susceptible S")
    ax.plot(days, result["I"], color="tab:red", label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path, dpi)


def plot_sir_model(result: Mapping[str, np.ndarray], r0: float, path: PathLike, dpi: int = 150) -> Path:
    """Phase diagram (S versus I) and time series of the SIR model."""
    days = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title(f"SIR phase diagram (R0 = {r0:.3f})")
    axes[0].grid(alpha=0.3)
    axes[1].plot(days, result["S"], color="tab:blue", label="S")
    axes[1].plot(days, result["I"], color="tab:red", label="I")
    axes[1].plot(days, result["R"], color="tab:green", label="R")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Number of individuals")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save_figure(fig, path, dpi)


def plot_seir_model(result: Mapping[str, np.ndarray], path: PathLike, dpi: int = 150) -> Path:
    """Multi-state time series of the SEIR model."""
    days = np.asarray(result["time"]) if "time" in result else np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(days, result[key], color=STATE_COLORS[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path, dpi)


def plot_isolation_comparison(
    baseline: Mapping[str, np.ndarray],
    isolated: Mapping[str, np.ndarray],
    population: float,
    path: PathLike,
    dpi: int = 150,
) -> Path:
    """Compare infectious, exposed and cumulative-infection curves before and after isolation."""
    days = np.arange(len(baseline["I"]))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    panels = [
        ("Infectious I", "I"),
        ("Exposed E", "E"),
    ]
    for ax, (title, key) in zip(axes[:2], panels):
        ax.plot(days, baseline[key], "--", color="tab:red", label="without isolation")
        ax.plot(days, isolated[key], "-", color="tab:red", label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Day")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    cum_base = population - np.asarray(baseline["S"], dtype=float)
    cum_iso = population - np.asarray(isolated["S"], dtype=float)
    axes[2].plot(days, cum_base, "--", color="tab:purple", label="without isolation")
    axes[2].plot(days, cum_iso, "-", color="tab:purple", label="with isolation")
    axes[2].set_title("Cumulative infections (N - S)")
    axes[2].set_xlabel("Day")
    axes[2].grid(alpha=0.3)
    axes[2].legend()
    fig.suptitle("Effect of isolation measures")
    return _save_figure(fig, path, dpi)


def plot_spatial_timeseries(result: Mapping[str, np.ndarray], path: PathLike, dpi: int = 150) -> Path:
    """Time series of compartment counts and isolated individuals for the spatial model."""
    days = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(days, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(days, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path, dpi)


def save_spatial_frame(
    snapshot: Mapping[str, np.ndarray],
    grid_size: float,
    path: PathLike,
    dpi: int = 100,
) -> Path:
    """Scatter plot of individual positions coloured by infection status."""
    x = np.asarray(snapshot["x"])
    y = np.asarray(snapshot["y"])
    states = np.asarray(snapshot["state"])
    isolated = np.asarray(snapshot["isolated"], dtype=bool)
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        mask = (states == state) & ~isolated
        ax.scatter(x[mask], y[mask], s=8, c=color, label=state)
        mask_iso = (states == state) & isolated
        if np.any(mask_iso):
            ax.scatter(x[mask_iso], y[mask_iso], s=16, c=color, marker="x")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {snapshot['day']} (x = isolated)")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend(loc="upper right", fontsize=8)
    return _save_figure(fig, path, dpi)
