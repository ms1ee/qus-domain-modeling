"""Matplotlib figure generation for all models (headless Agg backend)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=120):
    """Save a figure, creating the directory and closing the figure afterwards."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    time = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="S (susceptible)")
    ax.plot(time, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path, r0_value):
    """Time series and phase diagram (S versus I) for the SIR model."""
    time = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(time, result["S"], label="S")
    axes[0].plot(time, result["I"], label="I")
    axes[0].plot(time, result["R"], label="R")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Population")
    axes[0].set_title(f"SIR time series (R0 = {r0_value:.2f})")
    axes[0].grid(alpha=0.3)
    axes[0].legend()

    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set_xlabel("S (susceptible)")
    axes[1].set_ylabel("I (infectious)")
    axes[1].set_title("SIR phase diagram")
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of S, E, I and R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    time = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infection curves before (q = 0) and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(baseline["time"], baseline["I"], "--", label="I without isolation")
    axes[0].plot(isolated["time"], isolated["I"], label="I with isolation")
    axes[0].plot(baseline["time"], baseline["E"], "--", color="tab:orange",
                 label="E without isolation")
    axes[0].plot(isolated["time"], isolated["E"], color="tab:orange", label="E with isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Population")
    axes[0].set_title("Transmission before and after isolation")
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=8)

    axes[1].plot(isolated["time"], isolated["Sq"], label="Sq (isolated susceptible)")
    axes[1].plot(isolated["time"], isolated["Eq"], label="Eq (isolated exposed)")
    axes[1].plot(isolated["time"], isolated["H"], label="H (hospitalised)")
    axes[1].plot(isolated["time"], isolated["R"], label="R (recovered)")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("Isolation and hospital compartments")
    axes[1].grid(alpha=0.3)
    axes[1].legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_frames(snapshots, frame_dir, grid_size):
    """Render one PNG per snapshot named ``frame_<day>.png``."""
    frame_dir = Path(frame_dir)
    frame_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.array(snap["state"])
        for state, color in STATE_COLORS.items():
            mask = states == state
            if mask.any():
                ax.scatter(snap["x"][mask], snap["y"][mask], s=6, c=color, label=state)
        isolated = snap["isolated"]
        if isolated.any():
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=16,
                       facecolors="none", edgecolors="black", linewidths=0.6,
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7, markerscale=2)
        path = frame_dir / f"frame_{snap['day']}.png"
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_spatial_timeseries(result, path):
    """Time series of S, E, I, R and isolated counts for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    time = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key)
    ax.plot(time, result["isolated"], "--", color="black", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
