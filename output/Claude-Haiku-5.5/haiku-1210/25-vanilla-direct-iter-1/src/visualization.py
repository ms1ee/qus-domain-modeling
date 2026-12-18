"""Matplotlib figures for all models and the spatial simulation."""

import os

import matplotlib

matplotlib.use("Agg")  # non-interactive backend so the program runs headless
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(time, s, i, path):
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, s, label="Susceptible S")
    ax.plot(time, i, label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S vs I) and time series of the SIR model."""
    s, i, r = result["S"], result["I"], result["R"]
    time = np.arange(len(s))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(s, i, color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)
    ax2.plot(time, s, label="S")
    ax2.plot(time, i, label="I")
    ax2.plot(time, r, label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set_xlabel("Day")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious and exposed+infectious curves without and with isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(baseline["time"], baseline["I"], "--", label="No isolation")
    ax1.plot(isolated["time"], isolated["I"], label="With isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("Infectious population")
    ax1.legend()
    ax1.grid(alpha=0.3)
    base_total = np.asarray(baseline["E"]) + np.asarray(baseline["I"])
    iso_total = np.asarray(isolated["E"]) + np.asarray(isolated["I"])
    ax2.plot(baseline["time"], base_total, "--", label="No isolation")
    ax2.plot(isolated["time"], iso_total, label="With isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("E + I")
    ax2.set_title("Exposed plus infectious")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """Time series of the spatial model; optionally overlay a no-isolation baseline."""
    time = result["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for key in ("S", "E", "I", "R"):
        ax1.plot(time, result[key], label=key)
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.set_title("Spatial Brownian model (with isolation)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(time, result["I"], label="I with isolation")
    if baseline is not None:
        ax2.plot(baseline["time"], baseline["I"], "--", label="I without isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Infectious individuals")
    ax2.set_title("Isolation inhibition of transmission")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(history, directory, grid_size):
    """Save one PNG per day (frame_<day>.png) showing positions and infection states."""
    os.makedirs(directory, exist_ok=True)
    for snap in history:
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["states"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=10, c=color, label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=30, facecolors="none",
                       edgecolors="black", linewidths=0.8, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        fig.savefig(os.path.join(directory, f"frame_{snap['day']}.png"), dpi=80)
        plt.close(fig)
    return len(history)
