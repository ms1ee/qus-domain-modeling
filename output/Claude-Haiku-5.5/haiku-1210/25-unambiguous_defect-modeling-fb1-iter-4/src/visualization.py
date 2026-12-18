"""Matplotlib charts for classic models, isolation, spatial spread and frames."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Union

import matplotlib

matplotlib.use("Agg")  # headless rendering; safe on all platforms
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from config import FIGURE_DPI  # noqa: E402

logger = logging.getLogger(__name__)
PathLike = Union[str, Path]

STATE_COLORS: Dict[str, str] = {"S": "tab:blue", "E": "tab:orange",
                                "I": "tab:red", "R": "tab:green"}


@dataclass
class AnimationFrame:
    """A saved frame of the spatial spread animation."""

    frame_index: int
    day: int
    file_path: str


def _save(fig, path: PathLike) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=FIGURE_DPI)
    plt.close(fig)
    logger.info("Saved chart %s", target)
    return target


def _time(result: Mapping[str, object], length: int) -> np.ndarray:
    if "time" in result:
        return np.asarray(result["time"])
    return np.arange(length)


def plot_si(result: Mapping[str, object], path: PathLike) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = _time(result, len(result["S"]))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: Mapping[str, object], path: PathLike) -> Path:
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(result["S"], result["I"], color="purple")
    axes[0].set_xlabel("Susceptible S")
    axes[0].set_ylabel("Infectious I")
    axes[0].set_title("SIR phase diagram (S-I)")
    axes[0].grid(alpha=0.3)
    t = _time(result, len(result["S"]))
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: Mapping[str, object], path: PathLike) -> Path:
    """Multi-state time series of the SEIR model (with a zoom on E and I)."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    t = _time(result, len(result["S"]))
    for key in ("S", "E", "I", "R"):
        axes[0].plot(t, result[key], label=key)
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("SEIR model: all compartments")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    for key in ("E", "I"):
        axes[1].plot(t, result[key], label=key)
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SEIR model: exposed and infectious")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(time: np.ndarray, baseline, isolated, path: PathLike) -> Path:
    """Compare infectious curves with and without isolation, and show isolation states.

    `baseline` and `isolated` are IsolationSEIRModel instances after solve_ode().
    """
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(time, baseline.I, "--", label="Without isolation (I)")
    axes[0].plot(time, isolated.I, label="With isolation (I)")
    axes[0].plot(time, baseline.H, "--", label="Without isolation (H)")
    axes[0].plot(time, isolated.H, label="With isolation (H)")
    axes[0].set_xlabel("Day")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("Effect of isolation on transmission")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(time, isolated.Sq, label="Sq (isolated susceptible)")
    axes[1].plot(time, isolated.Eq, label="Eq (isolated exposed)")
    axes[1].plot(time, isolated.H, label="H (hospitalised)")
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("Isolated and hospital compartments")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result: Mapping[str, object], path: PathLike) -> Path:
    """Time series of S, E, I, R and the number of isolated individuals."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = _time(result, len(result["S"]))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    if "isolated" in result:
        ax.plot(t, result["isolated"], "--", color="black", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(snapshots: Mapping[int, Dict[str, np.ndarray]], grid_size: float,
                        out_dir: PathLike, prefix: str = "frame_") -> List[AnimationFrame]:
    """Save one PNG per snapshot as <prefix><index>.png (pattern frame_%d.png)."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    frames: List[AnimationFrame] = []
    for index, day in enumerate(sorted(snapshots)):
        snap = snapshots[day]
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=10, c=color, label=state)
        isolated = snap["isolated"]
        if np.any(isolated):
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=30,
                       facecolors="none", edgecolors="black", linewidths=0.7,
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        path = directory / f"{prefix}{index}.png"
        fig.savefig(path, dpi=FIGURE_DPI)
        plt.close(fig)
        frames.append(AnimationFrame(index, int(day), str(path)))
    logger.info("Saved %d spatial frames to %s", len(frames), directory)
    return frames
