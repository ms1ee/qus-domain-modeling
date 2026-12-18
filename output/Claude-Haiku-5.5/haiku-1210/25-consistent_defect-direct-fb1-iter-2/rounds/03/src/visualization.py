"""Matplotlib figures for all models, the real-data fit and spatial animation frames."""

import os

import matplotlib

matplotlib.use("Agg")  # headless rendering; must precede pyplot import

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from utils import ensure_dir  # noqa: E402

DPI = 120
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Finalise a figure, save it to ``path`` and close it."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = result["time"]
    axes[0].plot(t, result["S"], label="S")
    axes[0].plot(t, result["I"], label="I")
    axes[0].plot(t, result["R"], label="R")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("SIR time series")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set_xlabel("Susceptible (S)")
    axes[1].set_ylabel("Infectious (I)")
    axes[1].set_title("SIR phase diagram (S vs I)")
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, population, path):
    """Compare infection curves before (baseline) and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = baseline["time"]
    axes[0].plot(t, baseline["I"], "--", label="Without isolation (I)")
    axes[0].plot(isolated["time"], isolated["I"], label="With isolation (I)")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Infectious curve before vs. after isolation")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    cum_base = population - baseline["S"]
    cum_iso = population - isolated["S"] - isolated["Sq"]
    axes[1].plot(t, cum_base, "--", label="Without isolation")
    axes[1].plot(isolated["time"], cum_iso, label="With isolation")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Cumulative ever-infected")
    axes[1].set_title("Cumulative infections before vs. after isolation")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Compartment counts over time for the spatial Brownian model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = history["time"]
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(t, history[key], color=STATE_COLORS[key], label=label)
    ax.plot(t, history["isolated"], "k:", label="Isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(model, step, directory):
    """Save a scatter plot of individual positions and infection states as frame_<step>.png."""
    ensure_dir(directory)
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for state, color in STATE_COLORS.items():
        points = [ind for ind in model.individuals if ind.state == state and not ind.is_isolated]
        if points:
            ax.scatter([p.x for p in points], [p.y for p in points], s=12, c=color,
                       label=state, alpha=0.8)
    isolated = [ind for ind in model.individuals if ind.is_isolated]
    if isolated:
        ax.scatter([p.x for p in isolated], [p.y for p in isolated], s=40,
                   facecolors="none", edgecolors="k", label="isolated")
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {step * model.dt:g}")
    ax.legend(loc="upper right", fontsize=7)
    fig.tight_layout()
    path = os.path.join(directory, f"frame_{step}.png")
    fig.savefig(path, dpi=100)
    plt.close(fig)
    return path


def plot_real_data_fit(time, observed_I, predictions_I, path):
    """Overlay fitted infectious-case curves on the observed data."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = np.arange(len(observed_I)) if time is None else np.asarray(time)
    ax.plot(t, observed_I, "ko", markersize=3, label="Observed active cases")
    for name, prediction in predictions_I.items():
        ax.plot(t[:len(prediction)], prediction, label=f"{name} fit")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infectious cases")
    ax.set_title("Hubei COVID-19: observed vs. fitted infectious cases")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
