"""Matplotlib figures for the classic models, isolation model and spatial model."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be selected first)
import numpy as np  # noqa: E402

DPI = 150
STATE_COLORS = {0: "tab:gray", 1: "tab:orange", 2: "tab:red", 3: "tab:blue"}
STATE_LABELS = {0: "S", 1: "E", 2: "I", 3: "R"}


def _save(fig, path, dpi=DPI):
    """Save a figure, close it and return the path."""
    directory = os.path.dirname(str(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return str(path)


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible (S)")
    ax1.set_ylabel("Infectious (I)")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)

    t = result["time"]
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of S, E, I and R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "Susceptible (S)"), ("E", "Exposed (E)"),
                       ("I", "Infectious (I)"), ("R", "Recovered (R)")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Transmission curves with and without isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))
    t = baseline["time"]
    ax1.plot(t, baseline["E"] + baseline["I"], "--", label="E+I without isolation")
    ax1.plot(t, isolated["E"] + isolated["I"], label="E+I with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("Exposed + infectious")
    ax1.grid(alpha=0.3)
    ax1.legend()

    ax2.plot(t, baseline["I"], "--", label="I without isolation")
    ax2.plot(t, isolated["I"], label="I with isolation")
    ax2.plot(t, isolated["H"], label="H with isolation (hospitalised)")
    ax2.plot(t, isolated["Sq"] + isolated["Eq"], label="Sq+Eq (isolated)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Infectious, hospitalised and isolated")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_frames(snapshots, frame_dir, grid_size, interval=5):
    """Save one PNG per ``interval`` days showing positions and infection states.

    Files are named frame_<day>.png. Isolated individuals are drawn as hollow squares.
    Returns the list of written file paths.
    """
    os.makedirs(frame_dir, exist_ok=True)
    interval = max(1, int(interval))
    paths = []
    for snap in snapshots:
        day = int(snap["day"])
        if day % interval != 0:
            continue
        fig, ax = plt.subplots(figsize=(6.5, 6.5))
        xs, ys = snap["x"], snap["y"]
        states, isolated = snap["state"], snap["isolated"]
        for code, color in STATE_COLORS.items():
            free = (states == code) & (~isolated)
            ax.scatter(xs[free], ys[free], s=10, color=color,
                       label=STATE_LABELS[code])
            held = (states == code) & isolated
            ax.scatter(xs[held], ys[held], s=14, facecolors="none",
                       edgecolors=color, marker="s")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Spatial spread, day {day}")
        ax.legend(loc="upper right", markerscale=2)
        path = os.path.join(frame_dir, f"frame_{day}.png")
        paths.append(_save(fig, path, dpi=100))
    return paths


def plot_spatial_timeseries(results, path):
    """Infectious counts and cumulative infections for each isolation strategy."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))
    for name, res in results.items():
        t = res["time"]
        total = res["S"] + res["E"] + res["I"] + res["R"]
        ax1.plot(t, res["I"], label=name)
        ax2.plot(t, total - res["S"], label=name)
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Infectious count by isolation strategy")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Cumulative infected")
    ax2.set_title("Cumulative infections by isolation strategy")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def array_or_empty(values):
    """Helper returning a float numpy array (empty if values is None)."""
    if values is None:
        return np.array([], dtype=float)
    return np.asarray(values, dtype=float)
