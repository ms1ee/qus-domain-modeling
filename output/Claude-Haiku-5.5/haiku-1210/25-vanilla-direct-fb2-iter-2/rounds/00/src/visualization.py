"""Matplotlib figures for model results, isolation comparison and spatial spread."""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save_figure(fig, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_sir_model(result, path):
    """Time series and phase diagram (S versus I) for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(t, result["S"], label="S")
    ax.plot(t, result["I"], label="I")
    ax.plot(t, result["R"], label="R")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    ax = axes[1]
    ax.plot(result["S"], result["I"], color="tab:purple")
    ax.plot(result["S"][0], result["I"][0], "go", label="start")
    ax.plot(result["S"][-1], result["I"][-1], "ks", label="end")
    ax.set_xlabel("Susceptible (S)")
    ax.set_ylabel("Infectious (I)")
    ax.set_title("SIR phase diagram (S-I plane)")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible (S)"), ("E", "Exposed (E)"),
                       ("I", "Infectious (I)"), ("R", "Recovered (R)")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Infectious curves before/after isolation and the isolation compartments."""
    t = np.arange(len(isolated["I"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(t, baseline["I"], "--", label="Without isolation")
    ax.plot(t, isolated["I"], label="With isolation")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Infectious individuals (I)")
    ax.set_title("Effect of isolation on transmission")
    ax.legend()
    ax.grid(alpha=0.3)
    ax = axes[1]
    ax.plot(t, isolated["Sq"], label="Susceptible isolation (Sq)")
    ax.plot(t, isolated["Eq"], label="Exposed isolation (Eq)")
    ax.plot(t, isolated["H"], label="Hospital treatment (H)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Isolation and hospital compartments")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def plot_spatial_timeseries(history, path, baseline=None):
    """State counts over time for the spatial model (optionally with a no-isolation baseline)."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], color=STATE_COLORS[key], label=f"{key} (isolation)")
    ax.plot(t, history["isolated"], "k:", label="Isolated (isolation)")
    if baseline is not None:
        ax.plot(baseline["time"], baseline["I"], "--", color="tab:red",
                alpha=0.6, label="I (no isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian transmission model")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    return _save_figure(fig, path)


def save_spatial_frames(snapshots, grid_size, frame_dir, interval=5):
    """Save scatter-plot frames of individual positions and states every `interval` days.

    snapshots: list of (day, xs, ys, states, isolated). Returns list of saved paths.
    """
    os.makedirs(frame_dir, exist_ok=True)
    paths = []
    for day, xs, ys, states, isolated in snapshots:
        if day % interval != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = states == state
            if np.any(mask):
                ax.scatter(xs[mask], ys[mask], s=8, color=color, label=state)
        if np.any(isolated):
            ax.scatter(xs[isolated], ys[isolated], s=20, marker="x", color="black",
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(frame_dir, f"frame_{day}.png")
        fig.savefig(path, dpi=90)
        plt.close(fig)
        paths.append(path)
    return paths
