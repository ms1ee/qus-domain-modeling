"""Matplotlib figure generation for all models (non-interactive Agg backend)."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    logger.info("Saved figure %s", target)
    return target


def plot_si(result: dict, path, title: str = "SI model") -> Path:
    """Time series of S and I."""
    fig, ax = plt.subplots(figsize=(8, 5))
    time = result["time"]
    ax.plot(time, result["S"], label="Susceptible S", color="tab:blue")
    ax.plot(time, result["I"], label="Infectious I", color="tab:red")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result: dict, path, beta: float, gamma: float, r0: float) -> Path:
    """Phase diagram (S vs I) and time series of S, I, R."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    s_vals, i_vals, r_vals = result["S"], result["I"], result["R"]
    axes[0].plot(s_vals, i_vals, color="tab:purple")
    axes[0].scatter([s_vals[0]], [i_vals[0]], color="green", label="start")
    axes[0].set_xlabel("Susceptible S")
    axes[0].set_ylabel("Infectious I")
    axes[0].set_title("Phase diagram (S-I)")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    time = result["time"]
    axes[1].plot(time, s_vals, label="S", color="tab:blue")
    axes[1].plot(time, i_vals, label="I", color="tab:red")
    axes[1].plot(time, r_vals, label="R", color="tab:green")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("Time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    fig.suptitle(f"SIR model (beta={beta}, gamma={gamma}, R0={r0:.2f})")
    return _save(fig, path)


def plot_seir(result: dict, path) -> Path:
    """Multi-state time series of S, E, I and R."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = result["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(time, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path) -> Path:
    """Compare transmission curves before (baseline) and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    time = baseline["time"]
    axes[0].plot(time, baseline["I"], "--", color="tab:red", label="I (no isolation)")
    axes[0].plot(time, isolated["I"], color="tab:red", label="I (with isolation)")
    axes[0].plot(time, baseline["H"], "--", color="tab:purple", label="H (no isolation)")
    axes[0].plot(time, isolated["H"], color="tab:purple", label="H (with isolation)")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Population")
    axes[0].set_title("Infectious and hospitalised compartments")
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=8)

    def cumulative(data):
        return data["E"] + data["I"] + data["H"] + data["Eq"] + data["R"]

    axes[1].plot(time, cumulative(baseline), "--", color="tab:orange",
                 label="ever infected (no isolation)")
    axes[1].plot(time, cumulative(isolated), color="tab:orange",
                 label="ever infected (with isolation)")
    axes[1].plot(time, isolated["Sq"] + isolated["Eq"], color="tab:gray",
                 label="isolated (with isolation)")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("Cumulative infections and isolated population")
    axes[1].grid(alpha=0.3)
    axes[1].legend(fontsize=8)
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of the spatial SEIR compartments and isolated individuals."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = result["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(time, result[key], label=label, color=STATE_COLORS[key])
    ax.plot(time, result["isolated"], "--", color="black", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR transmission")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(frames: Iterable[dict], out_dir, grid_size: float) -> list:
    """Save one scatter plot per snapshot as frame_<day>.png."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    saved = []
    for frame in frames:
        fig, ax = plt.subplots(figsize=(6, 6))
        isolated = np.asarray(frame["isolated"], dtype=bool)
        states = np.asarray(frame["state"])
        xs = np.asarray(frame["x"])
        ys = np.asarray(frame["y"])
        for state in ("S", "E", "I", "R"):
            mask = (states == state) & ~isolated
            ax.scatter(xs[mask], ys[mask], s=6, c=STATE_COLORS[state], label=state)
        ax.scatter(xs[isolated], ys[isolated], s=16, facecolors="none",
                   edgecolors="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {frame['day']}")
        ax.legend(loc="upper right", fontsize=7)
        target = directory / f"frame_{int(frame['day'])}.png"
        fig.savefig(target, dpi=100)
        plt.close(fig)
        saved.append(target)
    logger.info("Saved %d spatial frames to %s", len(saved), directory)
    return saved
