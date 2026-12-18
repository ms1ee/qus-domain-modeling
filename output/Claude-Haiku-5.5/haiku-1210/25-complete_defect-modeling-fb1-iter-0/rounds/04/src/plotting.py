"""Matplotlib figure generation for models, isolation comparison and spatial spread."""

from __future__ import annotations

import os
from typing import Any, Dict, Mapping, Optional, Sequence, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

PathLike = Union[str, os.PathLike]

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: PathLike) -> str:
    """Save a figure (creating its directory) and close it."""
    path = str(path)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: Mapping[str, np.ndarray], path: PathLike) -> str:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set(xlabel="Day", ylabel="Individuals", title="SI model: time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: Mapping[str, np.ndarray], path: PathLike, r0: Optional[float] = None) -> str:
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram (S vs I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    title = "SIR model: time series"
    if r0 is not None:
        title += f" (R0 = {r0:.2f})"
    ax2.set(xlabel="Day", ylabel="Individuals", title=title)
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result: Mapping[str, Any], path: PathLike) -> str:
    """Multi-state time series of S, E, I, R for the SEIR model."""
    t = np.asarray(result["time"]) if "time" in result else np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "S (susceptible)"), ("E", "E (exposed)"), ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax.plot(t, result[key], label=label)
    ax.set(xlabel="Day", ylabel="Individuals", title="SEIR model: multi-state time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(
    time: np.ndarray,
    baseline: Mapping[str, np.ndarray],
    isolation: Mapping[str, np.ndarray],
    path: PathLike,
) -> str:
    """Compare infectious curves with and without isolation, plus isolation compartments."""
    t = np.asarray(time)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, baseline["I"], "--", label="infectious, no isolation")
    ax1.plot(t, isolation["I"], label="infectious, with isolation")
    ax1.set(xlabel="Day", ylabel="Individuals", title="Effect of isolation on infectious population")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, isolation["Sq"], label="Sq (isolated susceptible)")
    ax2.plot(t, isolation["Eq"], label="Eq (isolated exposed)")
    ax2.plot(t, isolation["H"], label="H (hospitalised)")
    ax2.set(xlabel="Day", ylabel="Individuals", title="Isolation compartments (with isolation)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result: Mapping[str, np.ndarray], path: PathLike) -> str:
    """Time series of S, E, I, R and isolated individuals for the spatial model."""
    t = np.asarray(result["time"]) if "time" in result else np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=key)
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set(xlabel="Day", ylabel="Individuals", title="Spatial Brownian SEIR: time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(snapshots: Sequence[Mapping[str, Any]], grid_size: int, directory: PathLike) -> list:
    """Save one PNG per snapshot as frame_<index>.png inside directory."""
    os.makedirs(str(directory), exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        states = np.asarray(snap["states"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        for state, color in STATE_COLORS.items():
            mask = (states == state) & ~isolated
            ax.scatter(x[mask], y[mask], s=8, c=color, label=state)
        if np.any(isolated):
            ax.scatter(x[isolated], y[isolated], s=16, facecolors="none", edgecolors="k", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.set_xlabel("x")
        ax.set_ylabel("y")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, os.path.join(str(directory), f"frame_{index}.png")))
    return paths
