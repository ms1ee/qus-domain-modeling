"""Matplotlib figures for the epidemic models, the isolation comparison and spatial spread."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

PathLike = Union[str, Path]
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save_figure(fig: Any, path: PathLike) -> Path:
    """Save and close a figure, creating parent directories as needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def _decorate(ax: Any, xlabel: str, ylabel: str, title: str) -> None:
    """Apply common axis decorations."""
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, alpha=0.3)
    ax.legend()


def plot_si_result(result: Mapping[str, np.ndarray], path: PathLike,
                   title: str = "SI model") -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    _decorate(ax, "Time (days)", "Number of people", title)
    return _save_figure(fig, path)


def plot_sir_result(result: Mapping[str, np.ndarray], path: PathLike,
                    title: str = "SIR model") -> Path:
    """Phase diagram (S versus I) and time series for the SIR model."""
    s, i, r = result["S"], result["I"], result["R"]
    t = np.arange(len(s))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(s, i, color="tab:purple", label="Trajectory")
    axes[0].scatter([s[0]], [i[0]], color="green", zorder=3, label="Start")
    axes[0].scatter([s[-1]], [i[-1]], color="black", zorder=3, label="End")
    _decorate(axes[0], "Susceptible S", "Infectious I", "Phase diagram (S-I plane)")
    axes[1].plot(t, s, label="S")
    axes[1].plot(t, i, label="I")
    axes[1].plot(t, r, label="R")
    _decorate(axes[1], "Time (days)", "Number of people", "Time series")
    fig.suptitle(title)
    return _save_figure(fig, path)


def plot_seir_result(result: Mapping[str, np.ndarray], path: PathLike,
                     title: str = "SEIR model") -> Path:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible S"), ("E", "Exposed E"),
                       ("I", "Infectious I"), ("R", "Recovered R")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    _decorate(ax, "Time (days)", "Number of people", title)
    return _save_figure(fig, path)


def plot_isolation_comparison(time: np.ndarray, baseline: Mapping[str, np.ndarray],
                              treated: Mapping[str, np.ndarray], population: float,
                              path: PathLike) -> Path:
    """Compare transmission with and without isolation.

    Panels: infectious counts, cumulative infections and isolation/hospital states.
    """
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    axes[0].plot(time, baseline["I"], "--", label="Without isolation (q = 0)")
    axes[0].plot(time, treated["I"], label="With isolation")
    _decorate(axes[0], "Time (days)", "Infectious I", "Infectious population")

    axes[1].plot(time, population - baseline["S"], "--", label="Without isolation (q = 0)")
    axes[1].plot(time, population - treated["S"], label="With isolation")
    _decorate(axes[1], "Time (days)", "Cumulative infections", "Cumulative infections")

    for key, label in (("Sq", "Isolated susceptible Sq"), ("Eq", "Isolated exposed Eq"),
                       ("H", "Hospitalised H")):
        axes[2].plot(time, treated[key], label=label)
    _decorate(axes[2], "Time (days)", "Number of people", "Isolation and hospital states")
    return _save_figure(fig, path)


def plot_spatial_timeseries(result: Mapping[str, np.ndarray], path: PathLike) -> Path:
    """Time series of S, E, I, R and the number of isolated individuals."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state, label in (("S", "Susceptible"), ("E", "Exposed"),
                         ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=label)
    ax.plot(t, result["isolated"], "k--", label="Isolated")
    _decorate(ax, "Time (days)", "Number of individuals",
              "Spatial Brownian SEIR model: state counts")
    return _save_figure(fig, path)


def save_spatial_frames(snapshots: Sequence[Mapping[str, Any]], frame_dir: PathLike,
                        grid_size: float) -> List[Path]:
    """Save one scatter-plot frame per snapshot as frame_<day>.png.

    Isolated individuals are drawn with crosses.
    """
    directory = Path(frame_dir)
    directory.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            is_state = snap["state"] == state
            free = is_state & ~snap["isolated"]
            held = is_state & snap["isolated"]
            ax.scatter(snap["x"][free], snap["y"][free], s=8, c=color, label=state)
            if np.any(held):
                ax.scatter(snap["x"][held], snap["y"][held], s=14, c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']} (crosses = isolated)")
        ax.legend(loc="upper right", fontsize=8)
        target = directory / f"frame_{int(snap['day'])}.png"
        fig.savefig(target, dpi=80)
        plt.close(fig)
        paths.append(target)
    return paths
