"""Matplotlib figures for the models and the spatial simulation."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from file_utils import ensure_dir  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange",
                "I": "tab:red", "R": "tab:green"}


def _time_axis(result, length):
    """Return the result's "time" array, or day indices when absent."""
    if "time" in result:
        return np.asarray(result["time"], dtype=float)
    return np.arange(length, dtype=float)


def _save(fig, path):
    """Save a figure (creating its folder) and close it."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    time = _time_axis(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="Susceptible (S)")
    ax.plot(time, result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    time = _time_axis(result, len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(time, result["S"], label="S")
    ax1.plot(time, result["I"], label="I")
    ax1.plot(time, result["R"], label="R")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Population")
    ax1.set_title("SIR time series")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="purple")
    ax2.set_xlabel("S")
    ax2.set_ylabel("I")
    ax2.set_title("SIR phase diagram (S vs I)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    time = _time_axis(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(curves, path):
    """Compare infectious and hospitalised curves across isolation scenarios.

    ``curves`` maps a scenario label to a dict with "time", "I" and "H".
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for label, curve in curves.items():
        ax1.plot(curve["time"], curve["I"], label=label)
        ax2.plot(curve["time"], curve["H"], label=label)
    ax1.set_title("Infectious individuals I(t)")
    ax2.set_title("Hospitalised individuals H(t)")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Counts of S, E, I, R and isolated individuals over time."""
    time = np.asarray(result["time"], dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(time, result["isolated"], label="isolated", color="black",
            linestyle="--")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR simulation")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frame(model, day, frame_dir, grid_size):
    """Render the current positions and states to frame_dir/frame_<day>.png."""
    ensure_dir(frame_dir)
    fig, ax = plt.subplots(figsize=(5, 5), dpi=100)
    for state, color in STATE_COLORS.items():
        pts = [ind for ind in model.individuals
               if ind.state == state and not ind.is_isolated]
        ax.scatter([p.x for p in pts], [p.y for p in pts], s=8, c=color,
                   label=state)
    isolated = [ind for ind in model.individuals if ind.is_isolated]
    ax.scatter([p.x for p in isolated], [p.y for p in isolated], s=14,
               c="black", marker="x", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {day}")
    ax.legend(loc="upper right", fontsize=7)
    path = os.path.join(frame_dir, f"frame_{day}.png")
    fig.savefig(path, dpi=80)
    plt.close(fig)
    return path
