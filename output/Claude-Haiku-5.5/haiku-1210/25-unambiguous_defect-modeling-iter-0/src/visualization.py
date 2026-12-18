"""Matplotlib figures for model results, isolation comparison and spatial spread."""

import os

import matplotlib

matplotlib.use("Agg")  # non-interactive backend; figures are only written to disk

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to path (creating folders) and close it."""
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
    ax.plot(result["time"], result["S"], label="S (susceptible)")
    ax.plot(result["time"], result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(12, 5))
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3, label="start")
    ax_phase.set_xlabel("S (susceptible)")
    ax_phase.set_ylabel("I (infectious)")
    ax_phase.set_title("SIR phase diagram")
    ax_phase.legend()
    ax_phase.grid(alpha=0.3)
    for key in ("S", "I", "R"):
        ax_time.plot(result["time"], result[key], label=key)
    ax_time.set_xlabel("Day")
    ax_time.set_ylabel("Number of individuals")
    ax_time.set_title("SIR time series")
    ax_time.legend()
    ax_time.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I and R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious and hospitalised curves with and without isolation measures."""
    fig, (ax_i, ax_h) = plt.subplots(1, 2, figsize=(12, 5))
    ax_i.plot(baseline["time"], baseline["I"], "--", label="without isolation")
    ax_i.plot(isolated["time"], isolated["I"], label="with isolation")
    ax_i.set_xlabel("Day")
    ax_i.set_ylabel("Infectious (I)")
    ax_i.set_title("Infectious population")
    ax_i.legend()
    ax_i.grid(alpha=0.3)
    ax_h.plot(baseline["time"], baseline["H"], "--", label="without isolation")
    ax_h.plot(isolated["time"], isolated["H"], label="with isolation")
    ax_h.set_xlabel("Day")
    ax_h.set_ylabel("Hospitalised (H)")
    ax_h.set_title("Hospitalised population")
    ax_h.legend()
    ax_h.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(results, path):
    """Infectious and recovered counts over time for each isolation strategy.

    Args:
        results: dict mapping strategy name -> result dict from the spatial model.
    """
    fig, (ax_i, ax_r) = plt.subplots(1, 2, figsize=(12, 5))
    for name, result in results.items():
        ax_i.plot(result["time"], result["I"], label=name)
        ax_r.plot(result["time"], result["R"], label=name)
    ax_i.set_xlabel("Day")
    ax_i.set_ylabel("Infectious individuals")
    ax_i.set_title("Spatial model: infectious count by isolation strategy")
    ax_i.legend()
    ax_i.grid(alpha=0.3)
    ax_r.set_xlabel("Day")
    ax_r.set_ylabel("Recovered individuals")
    ax_r.set_title("Spatial model: recovered count by isolation strategy")
    ax_r.legend()
    ax_r.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(snapshots, grid_size, out_dir):
    """Write one PNG per snapshot showing positions and infection states.

    Files are named frame_<index>.png inside out_dir. Returns the list of paths.
    """
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        states = np.asarray(snap["states"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        for state, color in STATE_COLORS.items():
            mask = states == state
            ax.scatter(x[mask], y[mask], s=8, c=color, label=state)
        if isolated.any():
            ax.scatter(x[isolated], y[isolated], s=30, facecolors="none",
                       edgecolors="black", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.set_xlabel("x")
        ax.set_ylabel("y")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        paths.append(_save(fig, os.path.join(out_dir, f"frame_{index}.png")))
    return paths
