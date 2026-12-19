"""Matplotlib figures for the model results (saved as PNG files)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    """Create the output directory, save the figure and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _time_axis(result, length):
    """Return the time axis stored in ``result`` or a day index array."""
    if "time" in result:
        return np.asarray(result["time"], dtype=float)
    return np.arange(length, dtype=float)


def plot_si_result(result, path):
    """Plot S and I against time for the SI model."""
    t = _time_axis(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path, r0):
    """Plot the SIR time series and the S-I phase diagram."""
    t = _time_axis(result, len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(t, result["S"], label="S")
    axes[0].plot(t, result["I"], label="I")
    axes[0].plot(t, result["R"], label="R")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Population")
    axes[0].set_title("SIR time series")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set_xlabel("S")
    axes[1].set_ylabel("I")
    axes[1].set_title("SIR phase diagram (S vs I)")
    axes[1].grid(alpha=0.3)
    fig.suptitle(f"SIR model, R0 = beta/gamma = {r0:.3f}")
    return _save(fig, path)


def plot_seir_result(result, path):
    """Plot all SEIR compartments against time."""
    t = _time_axis(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infection curves without and with isolation measures."""
    t = _time_axis(isolated, len(isolated["I"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(t, baseline["I"], "--", label="I without isolation")
    axes[0].plot(t, isolated["I"], label="I with isolation")
    axes[0].plot(t, baseline["E"], "--", color="tab:gray", label="E without isolation")
    axes[0].plot(t, isolated["E"], color="tab:orange", label="E with isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Population")
    axes[0].set_title("Transmission before and after isolation")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    for key in ("Sq", "Eq", "H"):
        axes[1].plot(t, isolated[key], label=key)
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("Isolated and hospitalised compartments")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """Plot spatial-model compartment counts; optionally overlay a baseline run."""
    t = np.asarray(result["time"], dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=f"{key} (with isolation)")
    if baseline is not None:
        ax.plot(t, baseline["I"], "--", color="black", label="I (no isolation)")
        ax.plot(t, baseline["R"], "--", color="tab:gray", label="R (no isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian-motion SEIR model")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return _save(fig, path)


def save_spatial_frames(history, grid_size, out_dir):
    """Save one scatter-plot frame per recorded snapshot as frame_<index>.png.

    Returns:
        list of written file paths.
    """
    os.makedirs(out_dir, exist_ok=True)
    colors = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
    paths = []
    for index, snap in enumerate(history):
        fig, ax = plt.subplots(figsize=(6, 6))
        x = snap["x"]
        y = snap["y"]
        states = snap["state"]
        for state, color in colors.items():
            mask = states == state
            ax.scatter(x[mask], y[mask], s=8, c=color, label=state)
        iso = snap["isolated"]
        if iso.any():
            ax.scatter(x[iso], y[iso], s=40, facecolors="none", edgecolors="black",
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']:.0f}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, "frame_%d.png" % index)
        fig.savefig(path, dpi=90)
        plt.close(fig)
        paths.append(path)
    return paths
