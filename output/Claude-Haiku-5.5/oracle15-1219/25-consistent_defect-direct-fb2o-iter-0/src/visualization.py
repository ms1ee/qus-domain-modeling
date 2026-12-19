"""Matplotlib visualisations for model results, data fits and spatial simulations."""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from models.spatial_brownian_model import STATES  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure, creating its directory, and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path, R0=None):
    """Time series and S-I phase diagram for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, result["S"], label="S")
    ax1.plot(t, result["I"], label="I")
    ax1.plot(t, result["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Individuals")
    ax1.set_title("SIR time series" + (f" (R0 = {R0:.2f})" if R0 is not None else ""))
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(result["S"], result["I"], color="tab:purple")
    ax2.set_xlabel("Susceptible S")
    ax2.set_ylabel("Infectious I")
    ax2.set_title("SIR phase diagram (S-I plane)")
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    t = result["time"] if "time" in result else np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves without and with isolation measures.

    Args:
        baseline, isolated: dicts with keys time, S, E, I, Sq, Eq, H, R.
    """
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = [
        ("I", "Infectious I"),
        ("H", "Hospitalised H"),
        ("E", "Exposed E"),
        ("R", "Recovered R"),
    ]
    for ax, (key, label) in zip(axes.ravel(), panels):
        ax.plot(baseline["time"], baseline[key], "--", label=f"{key} without isolation")
        ax.plot(isolated["time"], isolated[key], "-", label=f"{key} with isolation")
        ax.set_title(label)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """Time series of spatial simulation states, optionally with a baseline."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=STATE_COLORS[key], label=f"{key} (isolation)")
    ax.plot(t, result["isolated"], color="black", linestyle=":", label="isolated")
    if baseline is not None:
        ax.plot(t, baseline["I"], color="tab:red", linestyle="--", alpha=0.6,
                label="I (no isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian-motion SEIR simulation")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return _save(fig, path)


def plot_data_fit(time, observed_I, predictions, path):
    """Observed active cases versus model predictions.

    Args:
        time: array of day indices.
        observed_I: observed infectious series.
        predictions: dict model name -> predicted I series.
    """
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(time, observed_I, "k.", label="Observed I")
    for name, values in predictions.items():
        if values is not None:
            ax.plot(time, values, label=f"{name} fit")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active cases I")
    ax.set_title("Model fit to Hubei COVID-19 data")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size, dpi=80):
    """Render one PNG per recorded day showing positions and infection states.

    Files are named frame_<day>.png (e.g. frame_0.png, frame_1.png, ...).

    Returns:
        list of written file paths.
    """
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.array(snap["state"])
        isolated = snap["isolated"]
        for state in STATES:
            mask = states == state
            if mask.any():
                ax.scatter(snap["x"][mask], snap["y"][mask], s=8,
                           color=STATE_COLORS[state], label=state)
        if isolated.any():
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=22,
                       facecolors="none", edgecolors="black", linewidths=0.6,
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, f"frame_{snap['day']}.png")
        fig.savefig(path, dpi=dpi)
        plt.close(fig)
        paths.append(path)
    return paths
