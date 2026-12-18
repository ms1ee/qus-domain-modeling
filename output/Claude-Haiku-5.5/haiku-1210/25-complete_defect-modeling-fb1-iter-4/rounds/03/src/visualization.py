"""Matplotlib figures for the models, isolation comparison and spatial animation frames."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Union

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: works on servers and all platforms
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


@dataclass
class AnimationFrame:
    """One saved spatial animation frame (domain model AnimationFrame)."""

    frame_index: int
    day: int
    file_name: str


def _save(fig, path: Union[str, Path]) -> Path:
    """Save and close a figure.

    Raises:
        OSError: if the image cannot be written.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    try:
        fig.savefig(target, dpi=120)
    except OSError as exc:
        plt.close(fig)
        raise OSError(f"cannot save figure {target}: {exc}") from exc
    plt.close(fig)
    return target


def plot_si_model(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible S")
    ax.plot(days, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Phase diagram (S versus I) and time series of the SIR model."""
    days = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("Susceptible S")
    axes[0].set_ylabel("Infectious I")
    axes[0].set_title("SIR phase diagram")
    axes[0].grid(alpha=0.3)
    axes[1].plot(days, result["S"], label="S")
    axes[1].plot(days, result["I"], label="I")
    axes[1].plot(days, result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Number of individuals")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_seir_model(result: Mapping[str, np.ndarray], path: Union[str, Path]) -> Path:
    """Multi-state time series of the SEIR model."""
    time = np.asarray(result["time"], dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(time, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(
    time: np.ndarray,
    baseline: Mapping[str, np.ndarray],
    isolated: Mapping[str, np.ndarray],
    path: Union[str, Path],
) -> Path:
    """Compare transmission curves without and with isolation measures."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    panels = (("I", "Infectious I"), ("E", "Exposed E"), ("H", "Hospitalised H"))
    for ax, (key, title) in zip(axes, panels):
        ax.plot(time, baseline[key], "--", label="without isolation")
        ax.plot(time, isolated[key], "-", label="with isolation")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.set_title(title)
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(result: Mapping[str, Any], path: Union[str, Path]) -> Path:
    """Time series of the spatial model compartments and isolated individuals."""
    time = np.asarray(result["time"], dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(time, result[key], label=label)
    ax.plot(time, result["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Brownian motion spatial SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(
    result: Mapping[str, Any],
    frames_dir: Union[str, Path],
    grid_size: float,
    interval: int = 5,
) -> List[AnimationFrame]:
    """Save position/status frames as frame_0.png, frame_1.png, ...

    Args:
        result: output of SpatialBrownianModel.run_simulation().
        frames_dir: target directory.
        grid_size: side length of the grid.
        interval: save one frame every ``interval`` steps.

    Raises:
        ValueError: if the result has no snapshots or interval is invalid.
        OSError: if a frame cannot be written.
    """
    snapshots = result.get("snapshots")
    if not snapshots:
        raise ValueError("result contains no snapshots")
    if interval < 1:
        raise ValueError("interval must be at least 1")
    directory = Path(frames_dir)
    directory.mkdir(parents=True, exist_ok=True)
    frames: List[AnimationFrame] = []
    for step, snap in enumerate(snapshots):
        if step % interval != 0:
            continue
        frame_index = len(frames)
        file_path = directory / f"frame_{frame_index}.png"
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["states"]
        isolated = snap["isolated"]
        for state, color in STATE_COLORS.items():
            free = (states == state) & ~isolated
            held = (states == state) & isolated
            ax.scatter(snap["x"][free], snap["y"][free], s=10, c=color, label=state)
            if np.any(held):
                ax.scatter(snap["x"][held], snap["y"][held], s=18, c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['time']:g}  (x = isolated)")
        ax.legend(loc="upper right", fontsize=7)
        try:
            fig.savefig(file_path, dpi=90)
        except OSError as exc:
            plt.close(fig)
            raise OSError(f"cannot save frame {file_path}: {exc}") from exc
        plt.close(fig)
        frames.append(AnimationFrame(frame_index, int(round(snap["time"])), str(file_path)))
    return frames
