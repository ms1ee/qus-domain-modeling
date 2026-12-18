"""Matplotlib figures for all models and analyses."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    """Create the parent directory, save the figure and close it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def plot_si(time, result, path):
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="Susceptible S")
    ax.plot(time, result["I"], label="Infectious I")
    ax.set(xlabel="Time (days)", ylabel="Population", title="SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    _save(fig, path)


def plot_sir(time, result, r0, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set(xlabel="Susceptible S", ylabel="Infectious I",
                title=f"SIR phase diagram (R0 = beta/gamma = {r0:.2f})")
    axes[0].grid(alpha=0.3)
    axes[1].plot(time, result["S"], label="S")
    axes[1].plot(time, result["I"], label="I")
    axes[1].plot(time, result["R"], label="R")
    axes[1].set(xlabel="Time (days)", ylabel="Population",
                title="SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    _save(fig, path)


def plot_seir(time, result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(time, result[key], label=key)
    ax.set(xlabel="Time (days)", ylabel="Population", title="SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    _save(fig, path)


def plot_isolation_comparison(time, baseline, isolated, path):
    """Transmission curves before and after isolation measures."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    ax = axes[0]
    ax.plot(time, baseline["I"], "--", label="I, no isolation")
    ax.plot(time, baseline["E"], "--", label="E, no isolation")
    ax.plot(time, isolated["I"], label="I, with isolation")
    ax.plot(time, isolated["E"], label="E, with isolation")
    ax.set(xlabel="Time (days)", ylabel="Population",
           title="Transmission before and after isolation")
    ax.grid(alpha=0.3)
    ax.legend()
    ax = axes[1]
    for key in ("Sq", "Eq", "H"):
        ax.plot(time, isolated[key], label=f"{key} (isolated model)")
    ax.plot(time, isolated["R"], label="R (isolated model)")
    ax.set(xlabel="Time (days)", ylabel="Population",
           title="Isolation and hospital compartments")
    ax.grid(alpha=0.3)
    ax.legend()
    _save(fig, path)


def plot_spatial_frame(snapshot, grid_size, path, title=""):
    """Scatter plot of individual positions coloured by health state."""
    colors = {"S": "tab:blue", "E": "tab:orange",
              "I": "tab:red", "R": "tab:green"}
    fig, ax = plt.subplots(figsize=(6, 6))
    states = snapshot["state"]
    isolated = snapshot["isolated"]
    for state, color in colors.items():
        mask = states == state
        normal = mask & ~isolated
        iso = mask & isolated
        ax.scatter(snapshot["x"][normal], snapshot["y"][normal], s=8,
                   color=color, label=state)
        if np.any(iso):
            ax.scatter(snapshot["x"][iso], snapshot["y"][iso], s=14,
                       color=color, edgecolors="black", linewidths=0.8,
                       marker="s")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set(xlabel="x", ylabel="y",
           title=title or f"Day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=8)
    _save(fig, path)


def save_spatial_frames(snapshots, interval, grid_size, frame_dir):
    """Save every ``interval``-th snapshot as frame_%d.png.

    Returns the list of written file paths.
    """
    os.makedirs(frame_dir, exist_ok=True)
    paths = []
    for snapshot in snapshots:
        if snapshot["day"] % interval != 0:
            continue
        path = os.path.join(frame_dir, f"frame_{len(paths)}.png")
        plot_spatial_frame(snapshot, grid_size, path,
                           title=f"Spatial spread, day {snapshot['day']}")
        paths.append(path)
    return paths


def plot_spatial_timeseries(time, runs, path):
    """Infectious counts and cumulative infections for several strategies."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    for name, result in runs.items():
        total = result["S"][0] + result["E"][0] + result["I"][0] + result["R"][0]
        axes[0].plot(time, result["I"], label=name)
        axes[1].plot(time, total - result["S"], label=name)
    axes[0].set(xlabel="Time (days)", ylabel="Infectious individuals",
                title="Infectious count by isolation strategy")
    axes[1].set(xlabel="Time (days)", ylabel="Cumulative infected",
                title="Cumulative infections by isolation strategy")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend()
    _save(fig, path)


def plot_data_fit(time, observed, predictions, path):
    """Observed cumulative infections versus fitted model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(time, observed, "k.", label="Observed cumulative infections (I+R)")
    for name, pred in predictions.items():
        ax.plot(time[:len(pred)], pred, label=f"{name} fit")
    ax.set(xlabel="Day index", ylabel="Cumulative infections",
           title="Model fit to Hubei COVID-19 data")
    ax.grid(alpha=0.3)
    ax.legend()
    _save(fig, path)
