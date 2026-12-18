"""Matplotlib figure generation for all models and analyses."""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si(result: Mapping[str, np.ndarray], path) -> str:
    """Time series of S and I."""
    time = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(time, result["S"], label="Susceptible S(t)")
    ax.plot(time, result["I"], label="Infectious I(t)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: Mapping[str, np.ndarray], path) -> str:
    """Time series of S, I, R plus the S-I phase diagram."""
    time = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(time, result["S"], label="S(t)")
    ax1.plot(time, result["I"], label="I(t)")
    ax1.plot(time, result["R"], label="R(t)")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("SIR time series")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax2.scatter([result["S"][-1]], [result["I"][-1]], color="red", label="end")
    ax2.set_xlabel("S")
    ax2.set_ylabel("I")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: Mapping[str, np.ndarray], path) -> str:
    """Multi-state time series of S, E, I, R."""
    time = np.asarray(result.get("time", np.arange(len(result["S"]))))
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in ("S", "E", "I", "R"):
        ax.plot(time, result[state], color=STATE_COLORS[state], label=state)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before: Mapping[str, np.ndarray],
                              after: Mapping[str, np.ndarray], path) -> str:
    """Compare infectious and removed curves without and with isolation measures."""
    time = np.asarray(before["time"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(time, before["I"], "--", color="tab:red", label="Without isolation")
    ax1.plot(time, after["I"], color="tab:green", label="With isolation")
    ax1.set_title("Infectious cases I(t)")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(time, before["R"], "--", color="tab:red", label="R, without isolation")
    ax2.plot(time, after["R"], color="tab:green", label="R, with isolation")
    ax2.plot(time, before["H"], ":", color="tab:purple", label="H, without isolation")
    ax2.plot(time, after["H"], "-.", color="tab:olive", label="H, with isolation")
    ax2.set_title("Removed R(t) and hospitalized H(t)")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(runs: Mapping[str, Mapping[str, np.ndarray]], path) -> str:
    """Infectious and removed counts of the spatial model for several scenarios."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for label, result in runs.items():
        time = np.asarray(result["time"])
        ax1.plot(time, result["I"], label=label)
        ax2.plot(time, result["R"], label=label)
    ax1.set_title("Spatial model: infectious individuals I(t)")
    ax2.set_title("Spatial model: recovered individuals R(t)")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots: Sequence[Mapping[str, np.ndarray]], grid_size: float,
                        output_dir, every: int = 5) -> list[str]:
    """Save one scatter plot per selected day as frame_<day>.png."""
    if every < 1:
        raise ValueError("frame interval must be >= 1")
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    for day, snap in enumerate(snapshots):
        if day % every != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {day}")
        ax.legend(loc="upper right", markerscale=2)
        path = out / f"frame_{day}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(str(path))
    return paths
