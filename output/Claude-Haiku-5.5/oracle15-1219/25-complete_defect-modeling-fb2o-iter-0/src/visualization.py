"""Matplotlib figures for the epidemic models, model fits and spatial simulations."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Union

import matplotlib

matplotlib.use("Agg")  # headless rendering
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_DPI = 150
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def save_figure(fig, path: Union[str, Path], dpi: int = DEFAULT_DPI) -> Path:
    """Save a figure (format from the file suffix) and close it."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = out_path.suffix.lstrip(".") or "png"
    fig.tight_layout()
    fig.savefig(out_path, dpi=dpi, format=fmt)
    plt.close(fig)
    logger.info("saved figure %s", out_path)
    return out_path


def plot_si_model(result: Mapping[str, np.ndarray], time: Sequence[float], path: Union[str, Path]) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="Susceptible (S)")
    ax.plot(time, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return save_figure(fig, path)


def plot_sir_model(result: Mapping[str, np.ndarray], time: Sequence[float], path: Union[str, Path]) -> Path:
    """Time series (left) and S-I phase diagram (right) for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(time, result["S"], label="S")
    axes[0].plot(time, result["I"], label="I")
    axes[0].plot(time, result["R"], label="R")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Number of individuals")
    axes[0].set_title("SIR time series")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].scatter([result["S"][0]], [result["I"][0]], color="black", s=20, label="start")
    axes[1].set_xlabel("Susceptible (S)")
    axes[1].set_ylabel("Infectious (I)")
    axes[1].set_title("SIR phase diagram")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return save_figure(fig, path)


def plot_seir_model(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = result["time"]
    for key, label in (("S", "Susceptible (S)"), ("E", "Exposed (E)"),
                       ("I", "Infectious (I)"), ("R", "Recovered (R)")):
        ax.plot(time, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return save_figure(fig, path)


def plot_isolation_comparison(
    time: Sequence[float],
    baseline: Mapping[str, np.ndarray],
    isolated: Mapping[str, np.ndarray],
    total_isolated_with: np.ndarray,
    path: Union[str, Path],
) -> Path:
    """Compare infectious curves with and without isolation, and the isolated population."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(time, baseline["I"], label="I without isolation (q=0)", color="tab:red")
    axes[0].plot(time, isolated["I"], label="I with isolation", color="tab:blue")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Effect of isolation on infectious curve")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(time, total_isolated_with, label="Sq + Eq + H (with isolation)", color="tab:purple")
    axes[1].plot(time, isolated["R"], label="R (with isolation)", color="tab:green")
    axes[1].plot(time, baseline["R"], label="R (without isolation)", color="tab:gray", linestyle="--")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("Isolated population and recovered")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return save_figure(fig, path)


def plot_spatial_timeseries(result: Mapping[str, Any], path: Union[str, Path]) -> Path:
    """Time series of S, E, I, R and isolated individuals in the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(time, result["isolated"], label="Isolated", color="black", linestyle="--")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return save_figure(fig, path)


def save_spatial_frames(
    frames: Sequence[Mapping[str, Any]],
    directory: Union[str, Path],
    grid_size: float,
    dpi: int = 80,
) -> List[Path]:
    """Save one PNG per snapshot as frame_<index>.png inside ``directory``."""
    out_dir = Path(directory)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for index, frame in enumerate(frames):
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        states = np.asarray(frame["state"])
        isolated = np.asarray(frame["isolated"], dtype=bool)
        x = np.asarray(frame["x"])
        y = np.asarray(frame["y"])
        for state in ("S", "E", "I", "R"):
            mask = (states == state) & ~isolated
            ax.scatter(x[mask], y[mask], s=8, color=STATE_COLORS[state], label=state)
        if np.any(isolated):
            ax.scatter(x[isolated], y[isolated], s=22, facecolors="none",
                       edgecolors="black", linewidths=0.8, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {frame['day']}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.0)
        paths.append(save_figure(fig, out_dir / f"frame_{index}.png", dpi=dpi))
    return paths


def plot_model_fit(
    observed_i: Sequence[float],
    observed_r: Sequence[float],
    fits: Mapping[str, Mapping[str, Sequence[float]]],
    path: Union[str, Path],
) -> Path:
    """Observed I and R against fitted model predictions."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    days = np.arange(len(observed_i))
    axes[0].scatter(days, observed_i, s=12, color="black", label="observed I")
    axes[1].scatter(days, observed_r, s=12, color="black", label="observed R")
    for name, pred in fits.items():
        axes[0].plot(days, pred["I"], label=f"{name} fit")
        axes[1].plot(days, pred["R"], label=f"{name} fit")
    for ax, title in zip(axes, ("Infectious (I)", "Recovered (R)")):
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.set_title(f"Observed vs fitted: {title}")
        ax.legend()
        ax.grid(alpha=0.3)
    return save_figure(fig, path)
