"""Matplotlib figures for all models (saved as PNG files)."""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402  (must follow matplotlib.use)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Create the parent directory, save the figure and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(os.fspath(path))), exist_ok=True)
    fig.tight_layout()
    fig.savefig(os.fspath(path), dpi=120)
    plt.close(fig)
    return os.fspath(path)


def plot_si_result(time, result, path):
    """Time series of S(t) and I(t) for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="S(t)")
    ax.plot(time, result["I"], label="I(t)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(time, result, path, r0=None):
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S(t)")
    ax1.set_ylabel("I(t)")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    for key in ("S", "I", "R"):
        ax2.plot(time, result[key], label=f"{key}(t)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    title = "SIR time series"
    if r0 is not None:
        title += f" (R0 = beta/gamma = {r0:.3f})"
    ax2.set_title(title)
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(time, result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=f"{key}(t)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(time, before, after, path):
    """Compare I, E and H trajectories before and after isolation measures."""
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8))
    titles = {"I": "Infectious I(t)", "E": "Exposed E(t)", "H": "Hospitalised H(t)"}
    for ax, key in zip(axes, ("I", "E", "H")):
        ax.plot(time, before[key], "--", label="without isolation")
        ax.plot(time, after[key], "-", label="with isolation")
        ax.set_title(titles[key])
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(series, path):
    """Time series of the spatial model's compartments and isolated individuals."""
    time = np.asarray(series["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(time, series[state], color=STATE_COLORS[state], label=state)
    ax.plot(time, series["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(history, grid_size, directory, interval=1):
    """Save spatial snapshots as frame_<day>.png files.

    Args:
        history: list of snapshot dicts (day, x, y, state, isolated).
        grid_size: side length of the domain.
        directory: output directory.
        interval: save one frame every ``interval`` days.

    Returns:
        list of written file paths.
    """
    directory = os.fspath(directory)
    os.makedirs(directory, exist_ok=True)
    interval = max(1, int(interval))
    paths = []
    for snap in history:
        day = int(snap["day"])
        if day % interval != 0:
            continue
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        x, y = snap["x"], snap["y"]
        states = snap["state"]
        isolated = snap["isolated"]
        for state, color in STATE_COLORS.items():
            mask = (states == state) & ~isolated
            ax.scatter(x[mask], y[mask], s=10, c=color, label=state)
        if np.any(isolated):
            ax.scatter(x[isolated], y[isolated], s=26, facecolors="none",
                       edgecolors="black", linewidths=0.7, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(directory, f"frame_{day}.png")
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths
