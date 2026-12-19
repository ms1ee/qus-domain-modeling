"""Matplotlib figures for all models and the spatial animation frames."""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from utils import ensure_dir  # noqa: E402

DPI = 120
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _time(result, length):
    if "time" in result:
        return np.asarray(result["time"], dtype=float)
    return np.arange(length, dtype=float)


def _save(fig, path):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = _time(result, len(result["S"]))
    ax.plot(t, result["S"], label="Susceptible S", color="tab:blue")
    ax.plot(t, result["I"], label="Infectious I", color="tab:red")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    t = _time(result, len(result["S"]))
    ax = axes[0]
    ax.plot(t, result["S"], label="S", color="tab:blue")
    ax.plot(t, result["I"], label="I", color="tab:red")
    ax.plot(t, result["R"], label="R", color="tab:green")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    ax = axes[1]
    ax.plot(result["S"], result["I"], color="tab:purple")
    ax.set_xlabel("S")
    ax.set_ylabel("I")
    ax.set_title("SIR phase diagram (I vs S)")
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Four panels (S, E, I, R) for the SEIR model."""
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    t = _time(result, len(result["S"]))
    for ax, state in zip(axes.ravel(), ("S", "E", "I", "R")):
        ax.plot(t, result[state], color=STATE_COLORS[state])
        ax.set_title(f"{state} compartment")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.grid(alpha=0.3)
    fig.suptitle("SEIR model time series")
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves without and with isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    t = _time(baseline, len(baseline["I"]))
    ax = axes[0]
    ax.plot(t, baseline["I"], label="Without isolation", color="tab:red")
    ax.plot(t, isolated["I"], label="With isolation", color="tab:green")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Infectious I")
    ax.set_title("Infectious population")
    ax.legend()
    ax.grid(alpha=0.3)
    ax = axes[1]
    ax.plot(t, baseline["S"][0] - baseline["S"], label="Without isolation", color="tab:red")
    ax.plot(t, isolated["S"][0] - isolated["S"], label="With isolation", color="tab:green")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Cumulative infections")
    ax.set_title("Cumulative infections")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result, path):
    """Daily counts of each state and of isolated individuals in the spatial model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = np.asarray(result["time"], dtype=float)
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], label=state, color=STATE_COLORS[state])
    ax.plot(t, result["isolated"], label="isolated", color="black", linestyle="--")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(model, step, frame_dir):
    """Save a scatter plot of individual positions and states as frame_<step>.png."""
    ensure_dir(frame_dir)
    fig, ax = plt.subplots(figsize=(6, 6))
    for state in ("S", "E", "I", "R"):
        members = [ind for ind in model.individuals if ind.state == state and not ind.is_isolated]
        ax.scatter(
            [ind.x for ind in members],
            [ind.y for ind in members],
            s=10,
            c=STATE_COLORS[state],
            label=f"{state} ({len(members)})",
        )
    isolated = [ind for ind in model.individuals if ind.is_isolated]
    if isolated:
        ax.scatter(
            [ind.x for ind in isolated],
            [ind.y for ind in isolated],
            s=30,
            facecolors="none",
            edgecolors="black",
            label=f"isolated ({len(isolated)})",
        )
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_title(f"Day {step}")
    ax.legend(loc="upper right", fontsize=7)
    path = os.path.join(frame_dir, f"frame_{step}.png")
    fig.savefig(path, dpi=80)
    plt.close(fig)
    return path
