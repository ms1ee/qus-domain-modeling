"""Matplotlib figure generation for models, data fits and spatial simulations."""

import os

import matplotlib

matplotlib.use("Agg")  # non-interactive backend for file output
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the directory if necessary."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(result["time"], result["S"], label="Susceptible (S)")
    ax.plot(result["time"], result["I"], label="Infectious (I)")
    ax.set(xlabel="Day", ylabel="Individuals", title="SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series of S, I, R for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set(xlabel="S", ylabel="I", title="SIR phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(result["time"], result["S"], label="S")
    ax2.plot(result["time"], result["I"], label="I")
    ax2.plot(result["time"], result["R"], label="R")
    ax2.set(xlabel="Day", ylabel="Individuals", title="SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set(xlabel="Day", ylabel="Individuals", title="SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare infection curves without (before) and with (after) isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = after["time"]
    ax1.plot(t, before["I"], "--", label="I without isolation")
    ax1.plot(t, after["I"], label="I with isolation")
    ax1.set(xlabel="Day", ylabel="Infectious individuals", title="Infectious population")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, before["R"], "--", label="R without isolation")
    ax2.plot(t, after["R"], label="R with isolation")
    ax2.set(xlabel="Day", ylabel="Removed individuals", title="Cumulative removed")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Population counts over time for the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    t = history["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], color=STATE_COLORS[key], label=key)
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set(xlabel="Day", ylabel="Individuals", title="Spatial Brownian model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, directory):
    """Save one scatter-plot frame per snapshot as frame_<index>.png."""
    os.makedirs(directory, exist_ok=True)
    paths = []
    for idx, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["states"]
        isolated = snap["isolated"]
        for key in ("S", "E", "I", "R"):
            mask = (states == key) & (~isolated)
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8,
                       color=STATE_COLORS[key], label=key)
        if np.any(isolated):
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=18,
                       facecolors="none", edgecolors="k", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['time']:g}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        path = os.path.join(directory, f"frame_{idx}.png")
        paths.append(_save(fig, path))
    return paths


def plot_real_fit(observed_I, predictions, path):
    """Observed active infections versus model fits on the real data."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    t = np.arange(len(observed_I))
    ax.plot(t, observed_I, "k.", label="observed I")
    for name, values in predictions.items():
        ax.plot(t, values, label=f"{name} fit")
    ax.set(xlabel="Day index", ylabel="Active infections",
           title="Hubei COVID-19: observed versus fitted infections")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
