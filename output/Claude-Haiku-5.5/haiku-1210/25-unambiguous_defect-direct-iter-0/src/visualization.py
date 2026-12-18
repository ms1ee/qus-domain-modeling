"""Matplotlib figures for all model outputs."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: figures are written to files only
import matplotlib.pyplot as plt  # noqa: E402  (must follow backend selection)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=110):
    """Save and close a figure, creating the parent directory if needed."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=dpi)
    plt.close(fig)
    return target


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], color=STATE_COLORS["S"], label="Susceptible S")
    ax.plot(days, result["I"], color=STATE_COLORS["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.scatter([result["S"][0]], [result["I"][0]], color="green", zorder=3, label="start")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S-I plane)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    for key, color in (("S", STATE_COLORS["S"]), ("I", STATE_COLORS["I"]),
                       ("R", STATE_COLORS["R"])):
        ax2.plot(days, result[key], color=color, label=key)
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result, path, r0_basic=None):
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    days = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(days, result[key], color=STATE_COLORS[key], label=key)
    title = "SEIR model time series"
    if r0_basic is not None:
        title += f" (R0 = {r0_basic:.2f})"
    ax.set_title(title)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves without and with isolation measures."""
    days = baseline["time"]
    panels = [("I", "Infectious I"), ("H", "Hospitalised H"),
              ("S", "Susceptible S"), ("R", "Removed R")]
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    for ax, (key, label) in zip(axes.ravel(), panels):
        ax.plot(days, baseline[key], "--", label="without isolation (q = 0)")
        ax.plot(days, isolated[key], "-", label="with isolation")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.set_title(label)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Compartment counts over time for the spatial Brownian model."""
    days = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(days, history[key], color=STATE_COLORS[key], label=key)
    ax.plot(days, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, frame_dir, interval=1, grid_size=50):
    """Save one PNG per selected day showing positions and infection states.

    Files are named ``frame_<day>.png``. Isolated individuals are drawn with
    crosses. Returns the list of written paths.
    """
    frame_path = Path(frame_dir)
    frame_path.mkdir(parents=True, exist_ok=True)
    step = max(1, int(interval))
    saved = []
    for day, snap in enumerate(snapshots):
        if day % step != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            free = mask & ~snap["isolated"]
            isolated = mask & snap["isolated"]
            ax.scatter(snap["x"][free], snap["y"][free], s=8, c=color, label=state)
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=16, c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day} (x = isolated)")
        ax.legend(loc="upper right", fontsize=7)
        target = frame_path / f"frame_{day}.png"
        fig.savefig(target, dpi=80)
        plt.close(fig)
        saved.append(target)
    return saved
