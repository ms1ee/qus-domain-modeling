"""Matplotlib figures for every model and analysis of the project."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure, creating its directory, and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible S", color="tab:blue")
    ax.plot(days, result["I"], label="Infectious I", color="tab:red")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result, path):
    """Time series of S, I, R and the S-I phase diagram of the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(days, result["S"], label="S", color="tab:blue")
    ax1.plot(days, result["I"], label="I", color="tab:red")
    ax1.plot(days, result["R"], label="R", color="tab:green")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="purple")
    ax2.scatter([result["S"][0]], [result["I"][0]], color="black", zorder=3, label="start")
    ax2.set_xlabel("Susceptible S")
    ax2.set_ylabel("Infectious I")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series of the SEIR model."""
    time = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_model, without_model, path):
    """Compare infectious and hospitalised curves with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(with_model.time, with_model.I, label="with isolation", color="tab:red")
    ax1.plot(without_model.time, without_model.I, label="without isolation",
             color="tab:gray", linestyle="--")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Infectious curve before/after isolation")
    ax1.grid(alpha=0.3)
    ax1.legend()

    def cumulative(model):
        return model.N - model.S - model.Sq

    ax2.plot(with_model.time, cumulative(with_model), label="with isolation", color="tab:blue")
    ax2.plot(without_model.time, cumulative(without_model), label="without isolation",
             color="tab:gray", linestyle="--")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Cumulative infections")
    ax2.set_title("Cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of S, E, I, R and isolated counts of the spatial model."""
    time = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(time, result["isolated"], label="isolated", color="tab:purple", linestyle="--")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size, interval=1):
    """Save animation frames frame_0.png, frame_1.png, ... every ``interval`` days.

    Each frame shows individuals coloured by health state; isolated individuals are hollow.
    Returns the list of written file paths.
    """
    os.makedirs(out_dir, exist_ok=True)
    step = max(1, int(interval))
    paths = []
    for frame_index, day in enumerate(range(0, len(snapshots), step)):
        snap = snapshots[day]
        positions = snap["positions"]
        states = snap["states"]
        isolated = snap["isolated"]
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = states == state
            hollow = mask & isolated
            solid = mask & ~isolated
            ax.scatter(positions[solid, 0], positions[solid, 1], s=10, color=color, label=state)
            ax.scatter(positions[hollow, 0], positions[hollow, 1], s=18, facecolors="none",
                       edgecolors=color)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", markerscale=1.5)
        path = os.path.join(out_dir, f"frame_{frame_index}.png")
        paths.append(_save(fig, path))
    return paths
