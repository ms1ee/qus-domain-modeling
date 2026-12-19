"""Matplotlib figures for all simulation modules."""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], color=STATE_COLORS["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], color=STATE_COLORS["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SI model: time series")
    ax.legend()
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_sir_model(result, path, r0=None):
    """Time series and S-I phase diagram for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, result["S"], color=STATE_COLORS["S"], label="S")
    ax1.plot(t, result["I"], color=STATE_COLORS["I"], label="I")
    ax1.plot(t, result["R"], color=STATE_COLORS["R"], label="R")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Population")
    title = "SIR model: time series"
    if r0 is not None:
        title += f" (R0={r0:.2f})"
    ax1.set_title(title)
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    ax2.plot(result["S"], result["I"], color="purple")
    ax2.plot(result["S"][0], result["I"][0], "go", label="start")
    ax2.plot(result["S"][-1], result["I"][-1], "ks", label="end")
    ax2.set_xlabel("S")
    ax2.set_ylabel("I")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model: multi-state time series")
    ax.legend()
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves without and with isolation.

    Args:
        baseline: IsolationSEIRModel after solve_ode() without isolation.
        isolated: IsolationSEIRModel after solve_ode() with isolation.
    """
    t = baseline.time
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, baseline.I, "--", color="tab:red", label="I (no isolation)")
    ax1.plot(t, isolated.I, color="darkred", label="I (with isolation)")
    ax1.plot(t, baseline.E, "--", color="tab:orange", label="E (no isolation)")
    ax1.plot(t, isolated.E, color="saddlebrown", label="E (with isolation)")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Population")
    ax1.set_title("Transmission before and after isolation")
    ax1.legend(fontsize=8)
    ax1.grid(True, alpha=0.3)

    ax2.plot(t, isolated.Sq, label="Sq (isolated susceptible)")
    ax2.plot(t, isolated.Eq, label="Eq (isolated exposed)")
    ax2.plot(t, isolated.H, label="H (hospitalised)")
    ax2.plot(t, isolated.R, label="R (recovered)")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Population")
    ax2.set_title("Isolation model compartments")
    ax2.legend(fontsize=8)
    ax2.grid(True, alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of the spatial model compartments and isolated individuals."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model: time series")
    ax.legend()
    ax.grid(True, alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, frame_dir, grid_size):
    """Save one PNG per snapshot showing positions and infection states.

    Files are named frame_<day>.png inside frame_dir.
    """
    os.makedirs(frame_dir, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["states"] == state
            if np.any(mask):
                ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color,
                           label=state, edgecolors="none")
        isolated = snap["isolated"]
        if np.any(isolated):
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=30,
                       facecolors="none", edgecolors="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Spatial spread, step {int(snap['day'])}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(frame_dir, f"frame_{int(snap['day'])}.png")
        paths.append(_save(fig, path))
    return paths
