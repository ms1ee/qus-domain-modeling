"""Matplotlib charts for all models (PRD 2.1 to 2.4)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: figures are written to files only
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=150):
    """Save a figure to ``path`` (creating the directory) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return str(path)


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    days = np.arange(len(result["S"]))
    ax.plot(days, result["S"], label="Susceptible (S)", color=STATE_COLORS["S"])
    ax.plot(days, result["I"], label="Infectious (I)", color=STATE_COLORS["I"])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result, path, basic_reproduction_number):
    """Phase diagrams (S-I and I-R) and the time series of the SIR model."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    days = np.arange(len(result["S"]))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S")
    axes[0].set_ylabel("I")
    axes[0].set_title("Phase diagram S-I")
    axes[1].plot(result["I"], result["R"], color="tab:brown")
    axes[1].set_xlabel("I")
    axes[1].set_ylabel("R")
    axes[1].set_title("Phase diagram I-R")
    for key in ("S", "I", "R"):
        axes[2].plot(days, result[key], label=key, color=STATE_COLORS[key])
    axes[2].set_xlabel("Day")
    axes[2].set_ylabel("Individuals")
    axes[2].set_title(f"SIR time series (R0 = {basic_reproduction_number:.2f})")
    axes[2].legend()
    for ax in axes:
        ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(time, scenarios, path):
    """Compare infectious counts and cumulative infections with and without isolation.

    ``scenarios`` maps a label to {"I": array, "cumulative": array}.
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    for label, series in scenarios.items():
        axes[0].plot(time, series["I"], label=label)
        axes[1].plot(time, series["cumulative"], label=label)
    axes[0].set_title("Infectious individuals (I)")
    axes[1].set_title("Cumulative infections (N - S - Sq)")
    for ax in axes:
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.grid(True, alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Daily counts of S, E, I, R and isolated individuals in the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    days = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(days, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(days, result["isolated"], label="isolated", color="black", linestyle="--")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(snapshots, grid_size, directory, dpi=100):
    """Write one PNG per day showing positions and infection states ("frame_<day>.png")."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for snapshot in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snapshot["state"]
        for state, color in STATE_COLORS.items():
            mask = states == state
            if np.any(mask):
                ax.scatter(snapshot["x"][mask], snapshot["y"][mask], s=10,
                           color=color, label=state)
        isolated = snapshot["isolated"]
        if np.any(isolated):
            ax.scatter(snapshot["x"][isolated], snapshot["y"][isolated], s=30,
                       facecolors="none", edgecolors="black", linewidths=0.6,
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snapshot['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = directory / f"frame_{snapshot['day']}.png"
        paths.append(_save(fig, path, dpi=dpi))
    return paths
