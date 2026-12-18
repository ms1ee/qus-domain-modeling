"""Matplotlib figures for every model module (non-interactive Agg backend)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "#7f7f7f", "E": "#ff9900", "I": "#d62728", "R": "#1f77b4"}


def _save(fig, path):
    """Save a figure, creating its folder, and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(str(path))), exist_ok=True)
    fig.tight_layout()
    fig.savefig(str(path), dpi=120)
    plt.close(fig)
    return str(path)


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set(xlabel="Day", ylabel="Number of individuals", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path, r0=None):
    """Two phase diagrams (S-I and I-R) and the S, I, R time series."""
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    S, I, R, t = result["S"], result["I"], result["R"], result["time"]
    axes[0].plot(S, I, color="tab:purple")
    axes[0].scatter([S[0]], [I[0]], color="k", zorder=3, label="start")
    axes[0].set(xlabel="S (susceptible)", ylabel="I (infectious)", title="Phase diagram S-I")
    axes[0].legend()
    axes[1].plot(I, R, color="tab:green")
    axes[1].set(xlabel="I (infectious)", ylabel="R (recovered)", title="Phase diagram I-R")
    axes[2].plot(t, S, label="S")
    axes[2].plot(t, I, label="I")
    axes[2].plot(t, R, label="R")
    title = "SIR time series" if r0 is None else f"SIR time series (R0 = {r0:.2f})"
    axes[2].set(xlabel="Day", ylabel="Number of individuals", title=title)
    axes[2].legend()
    for ax in axes:
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I and R."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "S (susceptible)"), ("E", "E (exposed)"),
                       ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax.plot(t, result[key], label=label)
    ax.set(xlabel="Day", ylabel="Number of individuals", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious counts and cumulative infections with/without isolation.

    Each dict needs keys "time", "I" and "cumulative_infected".
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].plot(baseline["time"], baseline["I"], "--", label="without isolation")
    axes[0].plot(isolated["time"], isolated["I"], label="with isolation")
    axes[0].set(xlabel="Day", ylabel="Infectious (I)", title="Infectious individuals")
    axes[1].plot(baseline["time"], baseline["cumulative_infected"], "--", label="without isolation")
    axes[1].plot(isolated["time"], isolated["cumulative_infected"], label="with isolation")
    axes[1].set(xlabel="Day", ylabel="Ever infected", title="Cumulative infections")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(histories, path):
    """Infectious and recovered counts for spatial simulations.

    ``histories`` maps a label to a history dict with keys "time", "I", "R".
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    for label, hist in histories.items():
        axes[0].plot(hist["time"], hist["I"], label=label)
        axes[1].plot(hist["time"], hist["R"], label=label)
    axes[0].set(xlabel="Day", ylabel="Infectious individuals", title="Spatial model: I")
    axes[1].set(xlabel="Day", ylabel="Recovered individuals", title="Spatial model: R")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir, interval=5, dpi=80):
    """Save animation frames named ``frame_%d.png`` (day number) every ``interval`` days.

    Returns the list of written file paths.
    """
    os.makedirs(str(out_dir), exist_ok=True)
    paths = []
    interval = max(1, int(interval))
    for snap in snapshots:
        day = int(snap["day"])
        if day % interval != 0:
            continue
        x, y, states, iso = snap["x"], snap["y"], snap["state"], snap["isolated"]
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        for state, color in STATE_COLORS.items():
            mask = states == state
            if mask.any():
                ax.scatter(x[mask], y[mask], s=8, color=color, label=state)
        if iso.any():
            ax.scatter(x[iso], y[iso], s=35, facecolors="none", edgecolors="k",
                       linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(str(out_dir), "frame_%d.png" % day)
        fig.savefig(path, dpi=dpi)
        plt.close(fig)
        paths.append(path)
    return paths
