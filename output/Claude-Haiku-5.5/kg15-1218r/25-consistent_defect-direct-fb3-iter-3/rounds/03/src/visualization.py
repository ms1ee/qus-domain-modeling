"""Matplotlib figures for the models (saved as PNG files)."""

import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return str(path)


def plot_si(result, path, title="SI model: susceptible and infectious over time"):
    """Time series of S and I."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], color="tab:blue", label="Susceptible S")
    ax.plot(t, result["I"], color="tab:red", label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path, title="SIR model"):
    """Phase diagram (S versus I) and time series of S, I, R."""
    S, I, R = result["S"], result["I"], result["R"]
    t = np.arange(len(S))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(S, I, color="tab:purple")
    ax1.scatter([S[0]], [I[0]], color="black", zorder=3, label="start")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, S, color="tab:blue", label="S")
    ax2.plot(t, I, color="tab:red", label="I")
    ax2.plot(t, R, color="tab:green", label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    fig.suptitle(title)
    return _save(fig, path)


def plot_seir(result, path, title="SEIR model: multi-state time series"):
    """Time series of S, E, I and R."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], color=STATE_COLORS[state], label=state)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious counts and cumulative infections with and without isolation.

    baseline and isolated are IsolationSEIRModel instances after solve_ode().
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(baseline.time, baseline.I, "--", color="tab:red", label="I (no isolation)")
    ax1.plot(isolated.time, isolated.I, color="tab:red", label="I (with isolation)")
    ax1.plot(baseline.time, baseline.E, "--", color="tab:orange", label="E (no isolation)")
    ax1.plot(isolated.time, isolated.E, color="tab:orange", label="E (with isolation)")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("Exposed and infectious")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)

    cum_base = baseline.N - baseline.S - baseline.Sq
    cum_iso = isolated.N - isolated.S - isolated.Sq
    ax2.plot(baseline.time, cum_base, "--", color="black", label="cumulative (no isolation)")
    ax2.plot(isolated.time, cum_iso, color="black", label="cumulative (with isolation)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(records, path):
    """State counts over time for the spatial Brownian model."""
    t = records["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, records[state], color=STATE_COLORS[state], label=state)
    ax.plot(t, records["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Render one PNG per snapshot as frame_<index>.png inside out_dir."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.set_title(f"Day {snap['time']:.0f}")
        ax.legend(loc="upper right", markerscale=2, fontsize=8)
        paths.append(_save(fig, os.path.join(out_dir, "frame_%d.png" % index)))
    return paths
