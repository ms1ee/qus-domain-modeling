"""Plotting helpers for model results, isolation comparisons and spatial animation frames."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save_figure(fig, path):
    """Save and close a figure, creating the parent directory if needed."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def _time_axis(length):
    return np.arange(length)


def plot_si(result, path):
    """Time series plot of S and I for the SI model."""
    t = _time_axis(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    for key in ("S", "I"):
        ax.plot(t, result[key], label=key)
    ax.set_title("SI model: susceptible and infectious individuals")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_sir(result, path):
    """Time series and phase diagrams (S-I and I-R) for the SIR model."""
    t = _time_axis(len(result["S"]))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    for key in ("S", "I", "R"):
        axes[0].plot(t, result[key], label=key)
    axes[0].set_title("SIR time series")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].legend()
    axes[0].grid(True, alpha=0.3)
    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set_title("Phase diagram: S vs I")
    axes[1].set_xlabel("S")
    axes[1].set_ylabel("I")
    axes[1].grid(True, alpha=0.3)
    axes[2].plot(result["I"], result["R"], color="tab:brown")
    axes[2].set_title("Phase diagram: I vs R")
    axes[2].set_xlabel("I")
    axes[2].set_ylabel("R")
    axes[2].grid(True, alpha=0.3)
    return _save_figure(fig, path)


def plot_seir(result, path):
    """Multi-state time series plot for the SEIR model."""
    t = result["time"] if "time" in result else _time_axis(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_title("SEIR model: compartment dynamics")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious curves without and with isolation, and isolated compartments."""
    t = baseline["time"]
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    axes[0].plot(t, baseline["I"], label="I without isolation", color="tab:red")
    axes[0].plot(isolated["time"], isolated["I"], label="I with isolation",
                 color="tab:blue", linestyle="--")
    axes[0].set_title("Infectious individuals: effect of isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()
    axes[1].plot(isolated["time"], isolated["Sq"], label="Sq (isolated susceptible)")
    axes[1].plot(isolated["time"], isolated["Eq"], label="Eq (isolated exposed)")
    axes[1].plot(isolated["time"], isolated["H"], label="H (hospitalized)")
    axes[1].set_title("Isolated and hospitalized compartments")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()
    return _save_figure(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of compartment counts and isolated individuals for the spatial model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], label="isolated", color="black", linestyle=":")
    ax.set_title("Spatial Brownian transmission model")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.grid(True, alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def save_spatial_frames(snapshots, frame_dir, grid_size=50):
    """Save one PNG per snapshot as frame_<index>.png inside ``frame_dir``.

    Returns the list of written file paths.
    """
    os.makedirs(frame_dir, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["state"]
        isolated = snap["is_isolated"]
        for state, color in STATE_COLORS.items():
            mask = (states == state) & (~isolated)
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        mask_iso = isolated
        if np.any(mask_iso):
            ax.scatter(snap["x"][mask_iso], snap["y"][mask_iso], s=30, facecolors="none",
                       edgecolors="black", linewidths=0.8, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Spatial spread, day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        path = os.path.join(frame_dir, "frame_%d.png" % index)
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths
