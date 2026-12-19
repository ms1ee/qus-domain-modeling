"""Matplotlib figures for every simulation module (non-interactive backend)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  pylint: disable=wrong-import-position
from matplotlib.lines import Line2D  # noqa: E402  pylint: disable=wrong-import-position
import numpy as np  # noqa: E402  pylint: disable=wrong-import-position

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save and close a figure, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    time = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="Susceptible (S)")
    ax.plot(time, result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir_result(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    time = np.arange(len(result["S"]))
    fig, (ax_ts, ax_phase) = plt.subplots(1, 2, figsize=(12, 5))
    for key in ("S", "I", "R"):
        ax_ts.plot(time, result[key], label=key)
    ax_ts.set_xlabel("Day")
    ax_ts.set_ylabel("Number of individuals")
    ax_ts.set_title("SIR time series")
    ax_ts.grid(alpha=0.3)
    ax_ts.legend()
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.scatter([result["S"][0]], [result["I"][0]], color="k", label="start")
    ax_phase.set_xlabel("Susceptible (S)")
    ax_phase.set_ylabel("Infectious (I)")
    ax_phase.set_title("SIR phase diagram")
    ax_phase.grid(alpha=0.3)
    ax_phase.legend()
    return _finish(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    time = np.asarray(result.get("time", np.arange(len(result["S"]))))
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (R0 = {result.get('R0_basic', float('nan')):.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves with and without isolation measures.

    Both arguments are dicts with keys ``time``, ``I``, ``E``, ``R``, ``H``.
    """
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = [("I", "Infectious (I)"), ("E", "Exposed (E)"),
              ("R", "Recovered (R)"), ("H", "Hospitalised (H)")]
    time = np.asarray(isolated["time"])
    for ax, (key, title) in zip(axes.flat, panels):
        ax.plot(time, baseline[key], label="without isolation", linestyle="--")
        ax.plot(time, isolated[key], label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Day")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures")
    return _finish(fig, path)


def plot_spatial_timeseries(result, path):
    """Counts of S, E, I, R and isolated individuals over time."""
    time = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(time, result["isolated"], label="isolated", color="k", linestyle="--")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def save_spatial_frames(snapshots, output_dir, grid_size, interval=1):
    """Write one PNG per selected day showing positions and infection status.

    Files are named ``frame_<day>.png`` inside ``output_dir``.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    step = max(1, int(interval))
    legend_handles = [Line2D([0], [0], marker="o", color="w", markerfacecolor=color,
                             markersize=8, label=state)
                      for state, color in STATE_COLORS.items()]
    for snap in snapshots:
        if snap["day"] % step != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        colors = [STATE_COLORS[s] for s in snap["state"]]
        ax.scatter(snap["x"], snap["y"], c=colors, s=8)
        isolated = np.asarray(snap["isolated"], dtype=bool)
        if isolated.any():
            ax.scatter(snap["x"][isolated], snap["y"][isolated], facecolors="none",
                       edgecolors="k", s=30, linewidths=0.6)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']}")
        ax.legend(handles=legend_handles, loc="upper right", fontsize=8)
        path = output_dir / f"frame_{snap['day']}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(str(path))
    return paths
