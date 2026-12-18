"""Matplotlib figure generation for the models, isolation study and spatial simulation."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set before pyplot import)
import numpy as np  # noqa: E402

from models.spatial_brownian_model import HEALTH_STATES  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to disk, creating the parent directory and closing the figure."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si_result(result, path, population):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel(f"Number of individuals (N = {population})")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path, title="SIR model"):
    """Time series plus two phase diagrams (S-I and I-R) for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    ax = axes[0]
    ax.plot(t, result["S"], label="S")
    ax.plot(t, result["I"], label="I")
    ax.plot(t, result["R"], label="R")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"{title}: time series")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    ax.plot(result["S"], result["I"], color="tab:purple")
    ax.set_xlabel("S")
    ax.set_ylabel("I")
    ax.set_title("Phase diagram S-I")
    ax.grid(alpha=0.3)

    ax = axes[2]
    ax.plot(result["I"], result["R"], color="tab:brown")
    ax.set_xlabel("I")
    ax.set_ylabel("R")
    ax.set_title("Phase diagram I-R")
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path, title="SEIR model"):
    """Multi-state time series (S, E, I, R) for the SEIR model."""
    t = result.get("time", np.arange(len(result["S"])))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(title)
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(with_isolation, without_isolation, path):
    """Compare infection curves with and without isolation measures.

    Left panel: infectious and hospitalised counts.  Right panel: cumulative
    infections (population minus susceptible in both isolated and free states).
    """
    t = with_isolation["time"]
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

    ax = axes[0]
    ax.plot(t, with_isolation["I"], "-", color="tab:red", label="I (with isolation)")
    ax.plot(t, with_isolation["H"], "-", color="tab:purple", label="H (with isolation)")
    ax.plot(t, without_isolation["I"], "--", color="tab:red", label="I (without isolation)")
    ax.plot(t, without_isolation["H"], "--", color="tab:purple", label="H (without isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Infectious and hospitalised individuals")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    n_pop = with_isolation["S"][0] + with_isolation["E"][0] + with_isolation["I"][0] \
        + with_isolation["Sq"][0] + with_isolation["Eq"][0] + with_isolation["H"][0] \
        + with_isolation["R"][0]
    cum_with = n_pop - with_isolation["S"] - with_isolation["Sq"]
    cum_without = n_pop - without_isolation["S"] - without_isolation["Sq"]
    ax.plot(t, cum_with, "-", color="tab:blue", label="cumulative infected (with isolation)")
    ax.plot(t, cum_without, "--", color="tab:blue", label="cumulative infected (without isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Cumulative transmission")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Daily counts of S, E, I, R and isolated individuals from the spatial simulation."""
    days = [snap["day"] for snap in history]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in HEALTH_STATES:
        ax.plot(days, [snap["counts"][state] for snap in history], color=STATE_COLORS[state], label=state)
    ax.plot(days, [int(snap["isolated"].sum()) for snap in history], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(history, grid_size, folder):
    """Save one PNG per recorded day showing positions and infection status.

    Files are named frame_<index>.png (the PRD's frame_%d.png pattern), starting at 0.
    Isolated individuals are drawn with a black edge.  Returns the list of paths.
    """
    os.makedirs(folder, exist_ok=True)
    paths = []
    for index, snap in enumerate(history):
        fig, ax = plt.subplots(figsize=(6, 6))
        states = snap["state"]
        for state in HEALTH_STATES:
            mask = states == state
            if np.any(mask):
                ax.scatter(snap["x"][mask], snap["y"][mask], s=10, color=STATE_COLORS[state], label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=28, facecolors="none", edgecolors="black",
                       linewidths=0.8, label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(folder, f"frame_{index}.png")
        fig.savefig(path, dpi=80)
        plt.close(fig)
        paths.append(path)
    return paths
