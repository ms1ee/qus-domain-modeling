"""Matplotlib figure generation for all models (non-interactive backend)."""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

STATE_COLORS = {
    "S": "tab:blue",
    "E": "tab:orange",
    "I": "tab:red",
    "R": "tab:green",
    "Sq": "tab:purple",
    "Eq": "tab:brown",
    "H": "tab:gray",
}
STATE_CODE_COLORS = {0: "tab:blue", 1: "tab:orange", 2: "tab:red", 3: "tab:green"}
STATE_CODE_NAMES = {0: "Susceptible", 1: "Exposed", 2: "Infectious", 3: "Recovered"}


def _save(fig, path, dpi=120):
    """Create the parent directory, save the figure and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(t, result["S"], color=STATE_COLORS["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], color=STATE_COLORS["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path, basic_reproduction_number=None):
    """Phase diagram (S versus I) and time series of the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax_phase, ax_ts) = plt.subplots(1, 2, figsize=(13, 5.5))
    ax_phase.plot(result["S"], result["I"], color=STATE_COLORS["I"])
    ax_phase.set_xlabel("Susceptible S")
    ax_phase.set_ylabel("Infectious I")
    ax_phase.set_title("SIR phase diagram (S-I)")
    ax_phase.grid(alpha=0.3)
    ax_ts.plot(t, result["S"], color=STATE_COLORS["S"], label="S")
    ax_ts.plot(t, result["I"], color=STATE_COLORS["I"], label="I")
    ax_ts.plot(t, result["R"], color=STATE_COLORS["R"], label="R")
    title = "SIR time series"
    if basic_reproduction_number is not None and np.isfinite(basic_reproduction_number):
        title += f" (R0 = {basic_reproduction_number:.2f})"
    ax_ts.set_title(title)
    ax_ts.set_xlabel("Day")
    ax_ts.set_ylabel("Individuals")
    ax_ts.legend()
    ax_ts.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(10, 6))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves without and with isolation measures.

    Args:
        baseline, isolated: dicts with "time" and state arrays "I", "H", "Sq", "R".
    """
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    for ax, key in zip(axes.flat, ("I", "H", "Sq", "R")):
        ax.plot(baseline["time"], baseline[key], "--", color="gray",
                label="without isolation")
        ax.plot(isolated["time"], isolated[key], "-", color=STATE_COLORS.get(key, "k"),
                label="with isolation")
        ax.set_title(f"Compartment {key}")
        ax.set_xlabel("Day")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures on the SEIR-isolation model")
    return _save(fig, path)


def plot_spatial_timeseries(results, path):
    """Infected curves for every isolation strategy and state curves of the last one.

    Args:
        results: dict mapping strategy name to a time series dict.
    """
    fig, (ax_i, ax_s) = plt.subplots(1, 2, figsize=(14, 5.5))
    last = None
    for name, res in results.items():
        ax_i.plot(res["time"], res["I"], label=name)
        last = res
    ax_i.set_title("Infectious individuals by isolation strategy")
    ax_i.set_xlabel("Day")
    ax_i.set_ylabel("Individuals")
    ax_i.legend()
    ax_i.grid(alpha=0.3)
    if last is not None:
        for state in ("S", "E", "I", "R"):
            ax_s.plot(last["time"], last[state], color=STATE_COLORS[state], label=state)
        ax_s.plot(last["time"], last["isolated"], "k:", label="isolated")
        ax_s.set_title("State counts (last strategy)")
        ax_s.set_xlabel("Day")
        ax_s.legend()
        ax_s.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, directory, grid_size, stride=1):
    """Save spatial frames as frame_<day>.png.

    Args:
        snapshots: list of arrays (n, 4) with columns x, y, state code, isolated flag.
        directory: output directory.
        grid_size: side length of the grid.
        stride: save every ``stride``-th step.

    Returns:
        list of written file paths.
    """
    os.makedirs(directory, exist_ok=True)
    stride = max(1, int(stride))
    handles = [Line2D([], [], marker="o", linestyle="", color=STATE_CODE_COLORS[code],
                      label=STATE_CODE_NAMES[code]) for code in range(4)]
    paths = []
    for day in range(0, len(snapshots), stride):
        snap = snapshots[day]
        fig, ax = plt.subplots(figsize=(5, 5), dpi=80)
        colors = [STATE_CODE_COLORS[int(code)] for code in snap[:, 2]]
        ax.scatter(snap[:, 0], snap[:, 1], c=colors, s=8)
        isolated = snap[:, 3] > 0.5
        if isolated.any():
            ax.scatter(snap[isolated, 0], snap[isolated, 1], facecolors="none",
                       edgecolors="black", s=20, linewidths=0.5)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(handles=handles, loc="upper right", fontsize=6)
        path = os.path.join(directory, f"frame_{day}.png")
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths
