"""Matplotlib figures for all model outputs (saved as PNG files)."""

from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from reporting import ensure_parent_dir  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path: str) -> str:
    """Save a figure to ``path`` (creating directories) and close it."""
    ensure_parent_dir(path)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _time_axis(result: dict) -> np.ndarray:
    """Return the time axis of a result, defaulting to day indices."""
    if "time" in result:
        return np.asarray(result["time"], dtype=float)
    return np.arange(len(result["S"]), dtype=float)


def plot_si(result: dict, path: str) -> str:
    """Time series plot of the SI model."""
    t = _time_axis(result)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path: str) -> str:
    """Phase diagram (S vs I) and time series of the SIR model in one image."""
    t = _time_axis(result)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path: str) -> str:
    """Multi-state time series of the SEIR model."""
    t = _time_axis(result)
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before: dict, after: dict, path: str) -> str:
    """Compare infectious and hospitalised curves with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t_before = _time_axis(before)
    t_after = _time_axis(after)
    ax1.plot(t_before, before["I"], "--", label="Without isolation (q=0)")
    ax1.plot(t_after, after["I"], label="With isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Infectious curve before/after isolation")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t_before, before["H"], "--", label="Without isolation (q=0)")
    ax2.plot(t_after, after["H"], label="With isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Hospitalised H")
    ax2.set_title("Hospitalisations before/after isolation")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history: dict, path: str) -> str:
    """Time series of S, E, I, R and isolated individuals for the spatial model."""
    t = _time_axis(history)
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, history["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Brownian spatial SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(individuals, day: int, grid_size: float, path: str) -> str:
    """Render one animation frame: positions coloured by health state.

    Isolated individuals are drawn with black crosses.
    """
    fig, ax = plt.subplots(figsize=(6, 6))
    for state in ("S", "E", "I", "R"):
        pts = [ind for ind in individuals if ind.state == state and not ind.is_isolated]
        if pts:
            ax.scatter([p.x for p in pts], [p.y for p in pts], s=8,
                       color=STATE_COLORS[state], label=state)
    isolated = [ind for ind in individuals if ind.is_isolated]
    if isolated:
        ax.scatter([p.x for p in isolated], [p.y for p in isolated], s=18,
                   marker="x", color="black", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {day}")
    ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
    return _save(fig, path)
