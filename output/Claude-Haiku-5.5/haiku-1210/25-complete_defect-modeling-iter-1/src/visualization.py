"""Matplotlib figures for the epidemic models (saved as PNG files)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

SPATIAL_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save ``fig`` to ``path`` (creating directories) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(days, result["S"], label="Susceptible S")
    ax.plot(days, result["I"], label="Infectious I")
    ax.set(xlabel="Day", ylabel="Number of people", title="SI model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path, r0=None):
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    days = np.arange(len(result["S"]))
    fig, (ax_phase, ax_time) = plt.subplots(1, 2, figsize=(12, 5))
    ax_phase.plot(result["S"], result["I"], color="tab:purple")
    ax_phase.set(xlabel="Susceptible S", ylabel="Infectious I", title="Phase diagram (S-I)")
    ax_phase.grid(alpha=0.3)
    ax_time.plot(days, result["S"], label="S")
    ax_time.plot(days, result["I"], label="I")
    ax_time.plot(days, result["R"], label="R")
    ax_time.set(xlabel="Day", ylabel="Number of people", title="Time series")
    ax_time.grid(alpha=0.3)
    ax_time.legend()
    if r0 is not None:
        fig.suptitle(f"SIR model (R0 = beta/gamma = {r0:.3f})")
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I and R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set(xlabel="Day", ylabel="Number of people", title="SEIR model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare infectious, exposed, hospitalised and recovered curves before and after isolation."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    panels = (("I", "Infectious I"), ("E", "Exposed E"), ("H", "Hospitalised H"), ("R", "Recovered R"))
    for ax, (key, label) in zip(axes.ravel(), panels):
        ax.plot(before["time"], before[key], "--", label="without isolation")
        ax.plot(after["time"], after[key], label="with isolation")
        ax.set(xlabel="Day", ylabel="Number of people", title=label)
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of S, E, I, R and isolated counts for the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=SPATIAL_COLORS[key])
    ax.plot(result["time"], result["isolated"], "--", color="black", label="isolated")
    ax.set(xlabel="Day", ylabel="Number of individuals", title="Spatial Brownian model time series")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def save_spatial_frames(frames, grid_size, directory):
    """Save one scatter-plot frame per snapshot as frame_<index>.png.

    Returns the list of written paths.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, frame in enumerate(frames):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(frame["state"])
        for state, color in SPATIAL_COLORS.items():
            mask = states == state
            ax.scatter(frame["x"][mask], frame["y"][mask], s=8, c=color, label=state)
        isolated = np.asarray(frame["isolated"], dtype=bool)
        if np.any(isolated):
            ax.scatter(
                frame["x"][isolated], frame["y"][isolated], s=30,
                facecolors="none", edgecolors="black", label="isolated",
            )
        ax.set(xlim=(0, grid_size), ylim=(0, grid_size), title=f"Day {frame['day']}")
        ax.set_aspect("equal")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, directory / f"frame_{index}.png"))
    return paths


def plot_fit_to_data(observed, predictions, path):
    """Compare observed infectious and recovered counts with model predictions."""
    days = np.arange(len(observed["I"]))
    fig, (ax_i, ax_r) = plt.subplots(1, 2, figsize=(12, 5))
    ax_i.scatter(days, observed["I"], s=12, color="black", label="observed")
    ax_r.scatter(days, observed["R"], s=12, color="black", label="observed")
    for name, series in predictions.items():
        if "I" in series:
            ax_i.plot(days, series["I"], label=name)
        if "R" in series:
            ax_r.plot(days, series["R"], label=name)
    ax_i.set(xlabel="Day", ylabel="Infectious I", title="Infectious counts: data vs models")
    ax_r.set(xlabel="Day", ylabel="Removed R", title="Removed counts: data vs models")
    for ax in (ax_i, ax_r):
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)
