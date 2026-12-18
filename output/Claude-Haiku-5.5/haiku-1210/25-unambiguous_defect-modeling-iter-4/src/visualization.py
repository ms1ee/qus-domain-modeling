"""Matplotlib figures for all models. Uses the non-interactive Agg backend."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

COLORS = {
    "S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green",
    "Sq": "tab:cyan", "Eq": "tab:olive", "H": "tab:purple",
}


def _finish(fig, path, dpi: int = 120) -> str:
    """Save and close a figure, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return str(path)


def plot_si(result: dict, path) -> str:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S", color=COLORS["S"])
    ax.plot(t, result["I"], label="Infectious I", color=COLORS["I"])
    ax.set(xlabel="Day", ylabel="Individuals", title="SI model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir(result: dict, path) -> str:
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram")
    axes[0].grid(alpha=0.3)
    for key in ("S", "I", "R"):
        axes[1].plot(t, result[key], label=key, color=COLORS[key])
    axes[1].set(xlabel="Day", ylabel="Individuals", title="SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _finish(fig, path)


def plot_seir(result: dict, path) -> str:
    """Multi-state time series of S, E, I, R for the SEIR model."""
    t = result["time"] if "time" in result else np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=COLORS[key])
    ax.set(xlabel="Day", ylabel="Individuals", title="SEIR model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(with_iso: dict, without_iso: dict, path) -> str:
    """Compare infectious, hospitalised and isolated compartments with and without isolation."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    t_with = np.arange(len(with_iso["I"]))
    t_without = np.arange(len(without_iso["I"]))
    axes[0].plot(t_without, without_iso["I"], "--", color=COLORS["I"], label="without isolation")
    axes[0].plot(t_with, with_iso["I"], color=COLORS["I"], label="with isolation")
    axes[0].set(title="Infectious I", xlabel="Day", ylabel="Individuals")
    axes[1].plot(t_without, without_iso["H"], "--", color=COLORS["H"], label="without isolation")
    axes[1].plot(t_with, with_iso["H"], color=COLORS["H"], label="with isolation")
    axes[1].set(title="Hospitalised H", xlabel="Day", ylabel="Individuals")
    axes[2].plot(t_with, with_iso["Sq"], color=COLORS["Sq"], label="Sq (with isolation)")
    axes[2].plot(t_with, with_iso["Eq"], color=COLORS["Eq"], label="Eq (with isolation)")
    axes[2].set(title="Isolated compartments", xlabel="Day", ylabel="Individuals")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend()
    return _finish(fig, path)


def plot_spatial_timeseries(histories: dict, path) -> str:
    """Infectious counts and cumulative infections for each isolation strategy."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for label, res in histories.items():
        t = res["time"]
        total = res["S"] + res["E"] + res["I"] + res["R"]
        axes[0].plot(t, res["I"], label=label)
        axes[1].plot(t, total - res["S"], label=label)
    axes[0].set(title="Spatial model: infectious individuals", xlabel="Day", ylabel="Individuals")
    axes[1].set(title="Spatial model: cumulative infected", xlabel="Day", ylabel="Individuals")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _finish(fig, path)


def save_spatial_frames(snapshots, out_dir, every: int = 5, grid_size: float = 50) -> list:
    """Save one frame per ``every`` days showing positions and states.

    Each snapshot is an array with columns x, y, state code (0=S,1=E,2=I,3=R), isolated flag.
    Frames are named frame_<day>.png inside ``out_dir``.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    state_names = ("S", "E", "I", "R")
    paths = []
    for day in range(0, len(snapshots), max(1, int(every))):
        snap = np.asarray(snapshots[day])
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        for code, name in enumerate(state_names):
            mask = snap[:, 2] == code
            ax.scatter(snap[mask, 0], snap[mask, 1], s=8, c=COLORS[name], label=name)
        iso = snap[:, 3] == 1
        if iso.any():
            ax.scatter(snap[iso, 0], snap[iso, 1], s=14, c="black", marker="x", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(fontsize=7, loc="upper right")
        path = out / f"frame_{day}.png"
        fig.tight_layout()
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(str(path))
    return paths
