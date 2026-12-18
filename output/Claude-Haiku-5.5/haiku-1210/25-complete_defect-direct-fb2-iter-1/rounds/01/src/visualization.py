"""Matplotlib figures for the PRD outputs."""

import os

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required

import matplotlib.pyplot as plt  # noqa: E402  (must follow matplotlib.use)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
                "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the directory if needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path, population):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible S")
    ax.plot(result["time"], result["I"], label="Infectious I")
    ax.set(xlabel="Time (days)", ylabel="Individuals",
           title=f"SI model (N={population})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set(xlabel="Susceptible S", ylabel="Infectious I",
                title="SIR phase diagram (S-I)")
    axes[0].grid(alpha=0.3)
    for key, label in (("S", "Susceptible"), ("I", "Infectious"),
                       ("R", "Recovered")):
        axes[1].plot(result["time"], result[key], label=label,
                     color=STATE_COLORS[key])
    axes[1].set(xlabel="Time (days)", ylabel="Individuals",
                title="SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(result["time"], result[key], label=label, color=STATE_COLORS[key])
    ax.set(xlabel="Time (days)", ylabel="Individuals", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Infectious curves and cumulative infections with and without isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(baseline["time"], baseline["I"], "--", label="without isolation")
    axes[0].plot(isolated["time"], isolated["I"], label="with isolation")
    axes[0].set(xlabel="Time (days)", ylabel="Infectious I",
                title="Infectious population")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    axes[1].plot(baseline["time"], baseline["N"] - baseline["S"], "--",
                 label="without isolation")
    axes[1].plot(isolated["time"], isolated["N"] - isolated["S"],
                 label="with isolation")
    axes[1].set(xlabel="Time (days)", ylabel="Cumulative infections",
                title="Cumulative infections")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save(fig, path)


def plot_observed_vs_fitted(observed, sir_result, path):
    """Observed infectious and recovered series against the SIR fit."""
    fig, ax = plt.subplots(figsize=(9, 5))
    days = np.arange(len(observed["I"]))
    ax.plot(days, observed["I"], "o", ms=3, label="observed I")
    ax.plot(days, observed["R"], "s", ms=3, label="observed R")
    ax.plot(sir_result["time"], sir_result["I"], label="SIR fit I")
    ax.plot(sir_result["time"], sir_result["R"], label="SIR fit R")
    ax.set(xlabel="Day", ylabel="Individuals", title="Hubei data vs SIR fit")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Counts of S, E, I, R and isolated individuals over time."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key, color=STATE_COLORS[key])
    ax.plot(result["time"], result["isolated"], "k--", label="isolated")
    ax.set(xlabel="Time (days)", ylabel="Individuals",
           title="Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_frames(snapshots, grid_size, out_dir):
    """Save one PNG per snapshot: positions coloured by infection status.

    Files are named frame_<index>.png, where index counts snapshots in order.

    Returns:
        list[str]: Paths of the written frames.
    """
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = np.asarray(snap["states"])
        for state, color in STATE_COLORS.items():
            mask = states == state
            if np.any(mask):
                ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=color,
                           label=state)
        isolated = np.asarray(snap["isolated"], dtype=bool)
        if np.any(isolated):
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=30,
                       facecolors="none", edgecolors="k", linewidths=0.6,
                       label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, os.path.join(out_dir, f"frame_{index}.png")))
    return paths
