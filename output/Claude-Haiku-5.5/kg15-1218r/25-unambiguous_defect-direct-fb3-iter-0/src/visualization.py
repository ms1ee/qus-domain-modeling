"""Matplotlib figures for all models and the spatial simulation."""

import os

import matplotlib

matplotlib.use("Agg")  # non-interactive backend for file output

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible (S)")
    ax.plot(result["time"], result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path, beta, gamma):
    """Phase diagram (S vs I) and time series of the SIR model."""
    r0 = beta / gamma if gamma else float("inf")
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("Susceptible (S)")
    axes[0].set_ylabel("Infectious (I)")
    axes[0].set_title(f"SIR phase diagram (R0 = {r0:.2f})")
    axes[0].grid(alpha=0.3)
    axes[1].plot(result["time"], result["S"], label="S")
    axes[1].plot(result["time"], result["I"], label="I")
    axes[1].plot(result["time"], result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(result["time"], result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before, after, population, path):
    """Compare infectious counts and cumulative infections with and without isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(before["time"], before["I"], "--", label="Without isolation")
    axes[0].plot(after["time"], after["I"], "-", label="With isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious (I)")
    axes[0].set_title("Infectious curve before and after isolation")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    cum_before = population - before["S"] - before["Sq"]
    cum_after = population - after["S"] - after["Sq"]
    axes[1].plot(before["time"], cum_before, "--", label="Without isolation")
    axes[1].plot(after["time"], cum_after, "-", label="With isolation")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Cumulative infected")
    axes[1].set_title("Cumulative infections before and after isolation")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(with_isolation, without_isolation, path):
    """Spatial model time series: isolation comparison and state counts."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = with_isolation["time"]
    axes[0].plot(t, without_isolation["I"], "--", label="I, no isolation")
    axes[0].plot(t, with_isolation["I"], "-", label="I, with isolation")
    axes[0].plot(t, without_isolation["E"], "--", color="tab:orange", label="E, no isolation")
    axes[0].plot(t, with_isolation["E"], "-", color="tab:orange", label="E, with isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("Isolation effect on the spatial epidemic")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    for state in ("S", "E", "I", "R"):
        axes[1].plot(t, with_isolation[state], color=STATE_COLORS[state], label=state)
    axes[1].plot(t, with_isolation["isolated"], "k:", label="isolated")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("Spatial model states (with isolation)")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size):
    """Save one scatter-plot frame per snapshot as frame_<index>.png."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["state"]
        for state in ("S", "E", "I", "R"):
            mask = states == state
            if np.any(mask):
                ax.scatter(snap["x"][mask], snap["y"][mask], s=10,
                           color=STATE_COLORS[state], label=state)
        isolated = snap["isolated"]
        if np.any(isolated):
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=40,
                       facecolors="none", edgecolors="k", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {snap['day']}")
        ax.set_aspect("equal")
        ax.legend(loc="upper right", fontsize=8)
        path = os.path.join(out_dir, f"frame_{index}.png")
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths
