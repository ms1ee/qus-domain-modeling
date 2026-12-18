"""Matplotlib figures for all models (saved as PNG files)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLOURS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result: dict, path) -> Path:
    """Time-series plot of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible S")
    ax.plot(result["time"], result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result: dict, path) -> Path:
    """Time series (left) and S-I phase diagram (right) of the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    t = result["time"]
    axes[0].plot(t, result["S"], label="S")
    axes[0].plot(t, result["I"], label="I")
    axes[0].plot(t, result["R"], label="R")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("SIR time series")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set_xlabel("Susceptible S")
    axes[1].set_ylabel("Infectious I")
    axes[1].set_title("SIR phase diagram (S vs I)")
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result: dict, path) -> Path:
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolation: dict, path) -> Path:
    """Compare transmission before and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(baseline["time"], baseline["I"], "--", label="Infectious I (no isolation)")
    axes[0].plot(isolation["time"], isolation["I"], label="Infectious I (with isolation)")
    axes[0].plot(baseline["time"], baseline["E"], "--", color="tab:orange",
                 label="Exposed E (no isolation)")
    axes[0].plot(isolation["time"], isolation["E"], color="tab:olive",
                 label="Exposed E (with isolation)")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("Transmission before vs after isolation")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    axes[1].plot(isolation["time"], isolation["Sq"], label="Sq (isolated susceptible)")
    axes[1].plot(isolation["time"], isolation["Eq"], label="Eq (isolated exposed)")
    axes[1].plot(isolation["time"], isolation["H"], label="H (hospitalised)")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("Isolation and hospital compartments")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.plot(t, result["isolated"], "--", color="k", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(individuals, day: int, grid_size: float, path) -> Path:
    """Scatter of individual positions coloured by state; isolated ones marked 'x'."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, colour in STATE_COLOURS.items():
        members = [ind for ind in individuals if ind.state == state]
        free = [ind for ind in members if not ind.is_isolated]
        iso = [ind for ind in members if ind.is_isolated]
        if free:
            ax.scatter([p.x for p in free], [p.y for p in free], s=8, c=colour,
                       label=state)
        if iso:
            ax.scatter([p.x for p in iso], [p.y for p in iso], s=18, c=colour,
                       marker="x", label=f"{state} (isolated)")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {day}")
    ax.legend(fontsize=7, loc="upper right")
    return _save(fig, path)
