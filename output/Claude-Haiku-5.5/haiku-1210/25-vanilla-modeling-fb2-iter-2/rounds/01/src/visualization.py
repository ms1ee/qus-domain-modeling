"""Matplotlib figures for all models and simulations."""

import os

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: figures are only written to disk

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DPI = 150
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=DPI):
    """Save a figure (creating its directory) and close it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    time = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="Susceptible (S)")
    ax.plot(time, result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model: susceptible and infectious over time")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    time = result.get("time", np.arange(len(result["S"])))
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(12, 5))
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.scatter([result["S"][0]], [result["I"][0]], color="black", zorder=3,
                     label="start")
    ax_phase.set_xlabel("Susceptible S")
    ax_phase.set_ylabel("Infectious I")
    ax_phase.set_title("SIR phase diagram")
    ax_phase.grid(alpha=0.3)
    ax_phase.legend()

    ax_time.plot(time, result["S"], label="S")
    ax_time.plot(time, result["I"], label="I")
    ax_time.plot(time, result["R"], label="R")
    ax_time.set_xlabel("Day")
    ax_time.set_ylabel("Number of individuals")
    ax_time.set_title("SIR time series")
    ax_time.grid(alpha=0.3)
    ax_time.legend()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    time = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, label in (("S", "Susceptible (S)"), ("E", "Exposed (E)"),
                       ("I", "Infectious (I)"), ("R", "Recovered (R)")):
        ax.plot(time, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model multi-state time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(time, with_isolation, without_isolation, path):
    """Compare transmission curves with and without isolation measures.

    Each dict must contain arrays "I", "H", "R", "Sq", "Eq".
    """
    fig, (ax_inf, ax_rec) = plt.subplots(1, 2, figsize=(12, 5))
    infectious_with = with_isolation["I"] + with_isolation["H"]
    infectious_without = without_isolation["I"] + without_isolation["H"]
    ax_inf.plot(time, infectious_without, "--", label="without isolation")
    ax_inf.plot(time, infectious_with, label="with isolation")
    ax_inf.set_xlabel("Day")
    ax_inf.set_ylabel("Infectious + hospitalised")
    ax_inf.set_title("Infectious curve")
    ax_inf.grid(alpha=0.3)
    ax_inf.legend()

    ax_rec.plot(time, without_isolation["R"], "--", label="without isolation")
    ax_rec.plot(time, with_isolation["R"], label="with isolation")
    ax_rec.set_xlabel("Day")
    ax_rec.set_ylabel("Cumulative recovered")
    ax_rec.set_title("Recovered curve")
    ax_rec.grid(alpha=0.3)
    ax_rec.legend()
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Daily counts of S, E, I, R and isolated individuals for the spatial model."""
    time = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for state, label in (("S", "Susceptible"), ("E", "Exposed"),
                         ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(time, history[state], label=label, color=STATE_COLORS[state])
    ax.plot(time, history["isolated"], "k--", label="Isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian model: state counts over time")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, directory, dpi=80):
    """Save one PNG per day showing positions and infection status.

    File names follow the PRD pattern ``frame_<day>.png`` inside ``directory``.
    Returns the list of written paths.
    """
    os.makedirs(directory, exist_ok=True)
    paths = []
    for day, xs, ys, states, isolated in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = states == state
            if mask.any():
                ax.scatter(xs[mask], ys[mask], s=12, color=color, label=state,
                           edgecolors="none")
        iso_mask = isolated & (states != "R")
        if iso_mask.any():
            ax.scatter(xs[iso_mask], ys[iso_mask], s=34, facecolors="none",
                       edgecolors="black", linewidths=0.8, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(directory, f"frame_{day}.png")
        fig.savefig(path, dpi=dpi)
        plt.close(fig)
        paths.append(path)
    return paths
