"""Matplotlib figures for all models, isolation comparisons and spatial frames."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

SPATIAL_COLORS = {0: "tab:blue", 1: "tab:orange", 2: "tab:red", 3: "tab:green"}
SPATIAL_LABELS = {0: "S", 1: "E", 2: "I", 3: "R"}


def _save_figure(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set(xlabel="Day", ylabel="Individuals", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set(xlabel="Susceptible S", ylabel="Infectious I", title="SIR phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set(xlabel="Day", ylabel="Individuals", title="SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save_figure(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of the SEIR model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set(xlabel="Day", ylabel="Individuals", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_isolation_comparison(scenarios, path):
    """Compare infectious and hospitalised curves across isolation scenarios."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for name, data in scenarios.items():
        ax1.plot(data["time"], data["I"], label=name)
        ax2.plot(data["time"], data["H"], label=name)
    ax1.set(xlabel="Day", ylabel="Infectious I", title="Infectious population")
    ax2.set(xlabel="Day", ylabel="Hospitalised H", title="Hospital treatment")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
        ax.legend()
    return _save_figure(fig, path)


def plot_spatial_timeseries(histories, path):
    """Infectious counts and isolated counts over time for each isolation strategy."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for name, data in histories.items():
        ax1.plot(data["time"], data["I"], label=name)
        ax2.plot(data["time"], data["isolated"], label=name)
    ax1.set(xlabel="Day", ylabel="Infectious individuals", title="Spatial spread: infections")
    ax2.set(xlabel="Day", ylabel="Isolated individuals", title="Isolation burden")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
        ax.legend()
    return _save_figure(fig, path)


def save_spatial_frames(snapshots, grid_size, directory, every=5):
    """Save scatter-plot frames of individual positions and infection status."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for day in range(0, len(snapshots), every):
        snap = np.asarray(snapshots[day], dtype=float)
        fig, ax = plt.subplots(figsize=(6, 6))
        for code in (0, 1, 2, 3):
            mask = snap[:, 2] == code
            if np.any(mask):
                ax.scatter(snap[mask, 0], snap[mask, 1], s=10,
                           c=SPATIAL_COLORS[code], label=SPATIAL_LABELS[code])
        isolated = snap[:, 3] == 1
        if np.any(isolated):
            ax.scatter(snap[isolated, 0], snap[isolated, 1], s=40, facecolors="none",
                       edgecolors="black", linewidths=0.8, label="isolated")
        ax.set(xlim=(0, grid_size), ylim=(0, grid_size), title=f"Day {day}",
               xlabel="x", ylabel="y")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save_figure(fig, directory / f"frame_{day}.png"))
    return paths
