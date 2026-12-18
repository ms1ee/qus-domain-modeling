"""Matplotlib figures for all models (headless, PNG output)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (must follow backend selection)
import numpy as np  # noqa: E402

from io_utils import ensure_directories  # noqa: E402

COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
          "R": "tab:green"}


def _finish(fig, path):
    """Save the figure to ``path`` and release it."""
    ensure_directories([os.path.dirname(os.path.abspath(path))])
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], color=COLORS["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], color=COLORS["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir_result(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    ax = axes[0]
    ax.plot(t, result["S"], color=COLORS["S"], label="S")
    ax.plot(t, result["I"], color=COLORS["I"], label="I")
    ax.plot(t, result["R"], color=COLORS["R"], label="R")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SIR time series")
    ax.grid(alpha=0.3)
    ax.legend()

    ax = axes[1]
    ax.plot(result["S"], result["I"], color="tab:purple")
    ax.scatter([result["S"][0]], [result["I"][0]], color="green",
               label="start")
    ax.set_xlabel("Susceptible (S)")
    ax.set_ylabel("Infectious (I)")
    ax.set_title("SIR phase diagram (S-I plane)")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=COLORS[state], label=state)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission with and without isolation measures."""
    t = isolated["time"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(t, baseline["I"], "--", color="gray",
            label="I without isolation (q = 0)")
    ax.plot(t, isolated["I"], color=COLORS["I"], label="I with isolation")
    ax.plot(t, baseline["E"], "--", color="khaki",
            label="E without isolation (q = 0)")
    ax.plot(t, isolated["E"], color=COLORS["E"], label="E with isolation")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("Transmission before and after isolation")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)

    ax = axes[1]
    ax.plot(t, isolated["Sq"], label="Sq (isolated susceptible)")
    ax.plot(t, isolated["Eq"], label="Eq (isolated exposed)")
    ax.plot(t, isolated["H"], label="H (hospitalised)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("Isolated and hospitalised compartments")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return _finish(fig, path)


def plot_spatial_timeseries(with_isolation, without_isolation, path):
    """Infection curves and isolation counts for the spatial model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = with_isolation["time"]
    ax = axes[0]
    ax.plot(t, with_isolation["I"], color=COLORS["I"],
            label="I with isolation")
    ax.plot(t, without_isolation["I"], "--", color=COLORS["I"],
            label="I without isolation")
    ax.plot(t, with_isolation["E"], color=COLORS["E"],
            label="E with isolation")
    ax.plot(t, without_isolation["E"], "--", color=COLORS["E"],
            label="E without isolation")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR: infection curves")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)

    ax = axes[1]
    ax.plot(t, with_isolation["isolated"], color="black",
            label="isolated individuals")
    ax.plot(t, with_isolation["R"], color=COLORS["R"], label="R (with iso.)")
    ax.plot(t, without_isolation["R"], "--", color=COLORS["R"],
            label="R (without iso.)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Isolation and recovered counts")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return _finish(fig, path)


def save_spatial_frames(snapshots, frames_dir, grid_size):
    """Save one PNG per snapshot as ``frame_<index>.png``.

    Returns the list of written paths.
    """
    ensure_directories([frames_dir])
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(5, 5))
        states = snap["states"]
        for state in ("S", "E", "I", "R"):
            mask = states == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8,
                       color=COLORS[state], label=state, alpha=0.8)
        isolated = snap["isolated"]
        if np.any(isolated):
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=30,
                       facecolors="none", edgecolors="black",
                       linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['time']:g}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(frames_dir, f"frame_{index}.png")
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths
