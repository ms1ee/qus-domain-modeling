"""Matplotlib figures for every model and the spatial simulation."""

import logging
import os

import matplotlib

matplotlib.use("Agg")  # non-interactive backend for batch runs

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=150):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    logger.info("Figure saved: %s", path)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    days = np.arange(len(result["S"]))
    ax.plot(days, result["S"], label="Susceptible (S)", color="tab:blue")
    ax.plot(days, result["I"], label="Infectious (I)", color="tab:red")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(12, 5))
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.set_xlabel("Susceptible (S)")
    ax_phase.set_ylabel("Infectious (I)")
    ax_phase.set_title("SIR phase diagram")
    ax_phase.grid(alpha=0.3)

    days = np.arange(len(result["S"]))
    ax_time.plot(days, result["S"], label="S", color="tab:blue")
    ax_time.plot(days, result["I"], label="I", color="tab:red")
    ax_time.plot(days, result["R"], label="R", color="tab:green")
    ax_time.set_xlabel("Day")
    ax_time.set_ylabel("Individuals")
    ax_time.set_title("SIR time series")
    ax_time.legend()
    ax_time.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    days = result["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(days, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (basic reproduction number R0 = {result['R0_basic']:.2f})")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolation, path):
    """Compare transmission curves before (baseline) and after isolation measures."""
    fig, (ax_inf, ax_sus) = plt.subplots(1, 2, figsize=(13, 5))
    days = baseline["time"]

    ax_inf.plot(days, baseline["I"], "--", color="tab:red", label="Infectious, no isolation")
    ax_inf.plot(days, isolation["I"], color="darkred", label="Infectious, with isolation")
    ax_inf.plot(days, isolation["H"], color="tab:purple", label="Hospitalised, with isolation")
    ax_inf.plot(days, isolation["Eq"] + isolation["Sq"], color="tab:gray",
                label="Isolated (Sq + Eq), with isolation")
    ax_inf.set_xlabel("Day")
    ax_inf.set_ylabel("Individuals")
    ax_inf.set_title("Infectious curves before and after isolation")
    ax_inf.legend(fontsize=8)
    ax_inf.grid(alpha=0.3)

    ax_sus.plot(days, baseline["S"], "--", color="tab:blue", label="S, no isolation")
    ax_sus.plot(days, isolation["S"], color="navy", label="S, with isolation")
    ax_sus.plot(days, baseline["R"], "--", color="tab:green", label="R, no isolation")
    ax_sus.plot(days, isolation["R"], color="darkgreen", label="R, with isolation")
    ax_sus.set_xlabel("Day")
    ax_sus.set_ylabel("Individuals")
    ax_sus.set_title("Susceptible and recovered before and after isolation")
    ax_sus.legend(fontsize=8)
    ax_sus.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of state counts for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    time = history["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"), ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(time, history[key], label=label, color=STATE_COLORS[key])
    ax.plot(time, history["isolated"], "--", color="tab:gray", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian-motion transmission time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size, dpi=72):
    """Save one PNG per snapshot named frame_<step>.png; returns the file paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for snapshot in snapshots:
        fig, ax = plt.subplots(figsize=(5, 5))
        for state, color in STATE_COLORS.items():
            mask = snapshot["state"] == state
            if np.any(mask):
                ax.scatter(snapshot["x"][mask], snapshot["y"][mask], s=8, c=color,
                           label=state)
        isolated = snapshot["isolated"]
        if np.any(isolated):
            ax.scatter(snapshot["x"][isolated], snapshot["y"][isolated], s=20,
                       facecolors="none", edgecolors="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snapshot['step']}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        path = os.path.join(out_dir, f"frame_{snapshot['step']}.png")
        fig.savefig(path, dpi=dpi)
        plt.close(fig)
        paths.append(path)
    logger.info("Saved %d spatial frames to %s", len(paths), out_dir)
    return paths
