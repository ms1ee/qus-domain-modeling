"""Matplotlib figure generation for all models and analyses."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to ``path`` (creating directories) and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set(xlabel="Day", ylabel="Individuals", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set(xlabel="S(t)", ylabel="I(t)", title="SIR phase diagram (S-I)")
    axes[0].grid(alpha=0.3)
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set(xlabel="Day", ylabel="Individuals", title="SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set(xlabel="Day", ylabel="Individuals", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_model, without_model, path):
    """Compare transmission curves with and without isolation measures."""
    t = with_model.time
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(t, without_model.I, "--", label="I without isolation")
    axes[0].plot(t, with_model.I, label="I with isolation")
    axes[0].set(xlabel="Day", ylabel="Individuals", title="Infectious individuals")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    axes[1].plot(t, without_model.H, "--", label="H without isolation")
    axes[1].plot(t, with_model.H, label="H with isolation")
    axes[1].plot(t, with_model.Sq + with_model.Eq, label="Sq + Eq (isolated)")
    axes[1].set(xlabel="Day", ylabel="Individuals", title="Hospitalised and isolated")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of the compartment counts of the spatial model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set(xlabel="Day", ylabel="Individuals", title="Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, directory, interval, grid_size):
    """Save spatial snapshots as frame_<day>.png files.

    Only days that are multiples of ``interval`` are rendered.
    Returns the list of written file paths.
    """
    os.makedirs(directory, exist_ok=True)
    interval = max(1, int(interval))
    paths = []
    for snap in snapshots:
        day = int(snap["day"])
        if day % interval:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color, label=state, alpha=0.8)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=30, facecolors="none",
                       edgecolors="k", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=8)
        path = os.path.join(directory, f"frame_{day}.png")
        paths.append(_save(fig, path))
    return paths
