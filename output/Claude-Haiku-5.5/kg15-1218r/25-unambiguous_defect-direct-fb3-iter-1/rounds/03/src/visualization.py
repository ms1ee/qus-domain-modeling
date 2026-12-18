"""Matplotlib figures for the classic, isolation and spatial models."""
from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")  # headless rendering so the program runs without a display

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:gray", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
DPI = 150


def _finish(fig, path):
    """Tidy the layout, save the figure to ``path`` and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    S = np.asarray(result["S"])
    I = np.asarray(result["I"])
    t = np.arange(S.size)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, S, label="Susceptible (S)")
    ax.plot(t, I, label="Infectious (I)")
    ax.set(xlabel="Day", ylabel="Number of individuals", title="SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir_result(result, path, basic_reproduction_number=None):
    """Phase diagram (S vs I) and time series of S, I and R for the SIR model."""
    S = np.asarray(result["S"])
    I = np.asarray(result["I"])
    R = np.asarray(result["R"])
    t = np.arange(S.size)
    r0_text = "n/a" if basic_reproduction_number is None else f"{basic_reproduction_number:.2f}"
    fig, (ax_phase, ax_ts) = plt.subplots(1, 2, figsize=(13, 5))
    ax_phase.plot(S, I, color="tab:purple")
    ax_phase.set(xlabel="Susceptible S", ylabel="Infectious I",
                 title=f"SIR phase diagram (R0 = {r0_text})")
    ax_phase.grid(alpha=0.3)
    ax_ts.plot(t, S, label="S")
    ax_ts.plot(t, I, label="I")
    ax_ts.plot(t, R, label="R")
    ax_ts.set(xlabel="Day", ylabel="Number of individuals", title="SIR time series")
    ax_ts.legend()
    ax_ts.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of S, E, I and R for the SEIR model."""
    t = np.asarray(result.get("time", np.arange(len(result["S"]))))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, np.asarray(result[key]), label=key)
    ax.set(xlabel="Day", ylabel="Number of individuals", title="SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves before (baseline) and after isolation measures.

    ``baseline`` and ``isolated`` are solved IsolationSEIRModel instances.
    """
    t = np.asarray(baseline.time)
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = [
        (axes[0, 0], "I", "Infectious I"),
        (axes[0, 1], "E", "Exposed E"),
        (axes[1, 0], "H", "Hospitalised H"),
    ]
    for ax, var, title in panels:
        ax.plot(t, getattr(baseline, var), label="without isolation")
        ax.plot(t, getattr(isolated, var), label="with isolation")
        ax.set(xlabel="Day", ylabel="Number of individuals", title=title)
        ax.legend()
        ax.grid(alpha=0.3)
    ax_iso = axes[1, 1]
    ax_iso.plot(t, np.asarray(isolated.Sq) + np.asarray(isolated.Eq), color="tab:brown")
    ax_iso.set(xlabel="Day", ylabel="Number of individuals",
               title="Isolated population (Sq + Eq) with isolation")
    ax_iso.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures on transmission")
    return _finish(fig, path)


def plot_spatial_timeseries(result, path):
    """Counts of each state and of isolated individuals over time (spatial model)."""
    t = np.asarray(result["time"])
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, np.asarray(result[key]), label=key, color=STATE_COLORS[key])
    ax.plot(t, np.asarray(result["isolated"]), linestyle="--", color="k", label="isolated")
    ax.set(xlabel="Day", ylabel="Number of individuals",
           title="Spatial Brownian-motion SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one scatter-plot frame per snapshot as ``frame_<day>.png``. Returns the paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(snap["state"])
        isolated = np.asarray(snap["isolated"], dtype=bool)
        x = np.asarray(snap["x"])
        y = np.asarray(snap["y"])
        for state, color in STATE_COLORS.items():
            mask = states == state
            if not np.any(mask):
                continue
            ax.scatter(x[mask], y[mask], s=10, c=color, label=state, edgecolors="none")
            iso_mask = mask & isolated
            if np.any(iso_mask):
                ax.scatter(x[iso_mask], y[iso_mask], s=22, facecolors="none",
                           edgecolors="k", linewidths=0.6)
        ax.set(xlim=(0, grid_size), ylim=(0, grid_size), title=f"Day {index}",
               xlabel="x (grid units)", ylabel="y (grid units)")
        if ax.get_legend_handles_labels()[0]:
            ax.legend(loc="upper right", fontsize=7)
        paths.append(_finish(fig, os.path.join(out_dir, f"frame_{index}.png")))
    return paths
