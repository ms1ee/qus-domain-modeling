"""Matplotlib figures for the simulation results."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path) -> Path:
    """Save a figure, creating parent directories, and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result: dict, path) -> Path:
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result: dict, path) -> Path:
    """Time series and S-I phase diagram for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    ax = axes[0]
    for key in ("S", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set_xlabel("S")
    axes[1].set_ylabel("I")
    axes[1].set_title("SIR phase diagram (S vs I)")
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result: dict, path) -> Path:
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline: dict, isolated: dict, path) -> Path:
    """Compare infectious and hospitalized curves with and without isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(baseline["time"], baseline["I"], "--", label="without isolation")
    axes[0].plot(isolated["time"], isolated["I"], label="with isolation")
    axes[0].set_title("Infectious individuals I(t)")
    axes[1].plot(baseline["time"], baseline["H"], "--", label="without isolation")
    axes[1].plot(isolated["time"], isolated["H"], label="with isolation")
    axes[1].set_title("Hospitalized individuals H(t)")
    for ax in axes:
        ax.set_xlabel("Day")
        ax.set_ylabel("Population")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frame(snapshot: dict, grid_size: float, path, title: str = "") -> Path:
    """Scatter plot of individual positions coloured by health status."""
    fig, ax = plt.subplots(figsize=(6, 6))
    x, y = snapshot["x"], snapshot["y"]
    states, isolated = snapshot["states"], snapshot["isolated"]
    for state, color in STATE_COLORS.items():
        free = (states == state) & ~isolated
        ax.scatter(x[free], y[free], s=8, c=color, label=state)
        iso = (states == state) & isolated
        if iso.any():
            ax.scatter(x[iso], y[iso], s=24, c=color, marker="x")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(title or f"Day {snapshot['day']} (x = isolated)")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(result: dict, path) -> Path:
    """Time series of compartment counts for the spatial model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=STATE_COLORS[key])
    ax.plot(result["time"], result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
