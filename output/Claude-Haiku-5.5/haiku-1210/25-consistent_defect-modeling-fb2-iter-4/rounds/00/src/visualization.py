"""Matplotlib figures for all models. Uses the non-interactive Agg backend."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SI model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result: dict, path, basic_reproduction_number: float) -> Path:
    """Phase diagram (S vs I) and time series for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title(f"SIR phase diagram (R0={basic_reproduction_number:.3g})")
    axes[0].grid(alpha=0.3)
    for key, label in (("S", "S"), ("I", "I"), ("R", "R")):
        axes[1].plot(t, result[key], label=label)
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Population")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_seir_result(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, axes = plt.subplots(2, 1, figsize=(9, 9), sharex=True)
    for key in ("S", "E", "I", "R"):
        axes[0].plot(t, result[key], label=key)
    axes[0].set_ylabel("Population")
    axes[0].set_title("SEIR model: all compartments")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    for key in ("E", "I"):
        axes[1].plot(t, result[key], label=key)
    axes[1].set_xlabel("Day")
    axes[1].set_ylabel("Population")
    axes[1].set_title("Exposed and infectious (zoom)")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before: dict, after: dict, path) -> Path:
    """Compare infectious and recovered curves before and after isolation measures."""
    t = before["time"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(t, before["I"], "--", label="Before isolation")
    axes[0].plot(t, after["I"], label="After isolation")
    axes[0].set_title("Infectious cases I(t)")
    axes[1].plot(t, before["R"], "--", label="Before isolation")
    axes[1].plot(t, after["R"], label="After isolation")
    axes[1].set_title("Recovered R(t)")
    for ax in axes:
        ax.set_xlabel("Day")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(history: dict, path) -> Path:
    """Compartment counts and isolated individuals over time for the spatial model."""
    t = history["day"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, color in STATE_COLORS.items():
        ax.plot(t, history[key], color=color, label=key)
    ax.plot(t, history["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR: time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots: list, out_dir, grid_size: float) -> list:
    """Save one PNG per snapshot: frame_<index>.png showing positions and states."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            is_state = snap["state"] == state
            free = is_state & ~snap["isolated"]
            isolated = is_state & snap["isolated"]
            ax.scatter(snap["x"][free], snap["y"][free], s=8, c=color, label=state)
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=14, c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']} (x = isolated)")
        ax.legend(loc="upper right", fontsize=8)
        path = out / f"frame_{index}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths
