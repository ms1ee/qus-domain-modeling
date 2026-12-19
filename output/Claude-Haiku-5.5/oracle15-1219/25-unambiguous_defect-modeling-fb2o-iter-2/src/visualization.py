"""Matplotlib visualisations of model, data, isolation and spatial results."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless rendering; must be selected before importing pyplot
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DEFAULT_DPI = 150
STATE_COLORS = {0: "tab:blue", 1: "tab:orange", 2: "tab:red", 3: "tab:green"}
STATE_LABELS = {0: "Susceptible", 1: "Exposed", 2: "Infectious", 3: "Recovered"}


def _save(fig, path, dpi=DEFAULT_DPI):
    """Apply a tight layout, save the figure, close it and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Time series plus S-I and I-R phase diagrams for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    axes[0].plot(t, result["S"], label="S")
    axes[0].plot(t, result["I"], label="I")
    axes[0].plot(t, result["R"], label="R")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_title("SIR time series")
    axes[0].legend()
    axes[1].plot(result["S"], result["I"])
    axes[1].set_xlabel("S")
    axes[1].set_ylabel("I")
    axes[1].set_title("Phase diagram S-I")
    axes[2].plot(result["I"], result["R"])
    axes[2].set_xlabel("I")
    axes[2].set_ylabel("R")
    axes[2].set_title("Phase diagram I-R")
    for ax in axes:
        ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (basic reproduction number R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Transmission curves before and after isolation measures are applied."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    axes[0].plot(before["time"], before["I"], "--", label="I without isolation")
    axes[0].plot(after["time"], after["I"], label="I with isolation")
    axes[0].plot(before["time"], before["E"], "--", label="E without isolation")
    axes[0].plot(after["time"], after["E"], label="E with isolation")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Number of individuals")
    axes[0].set_title("Transmission before vs after isolation")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    isolated = after["Sq"] + after["Eq"] + after["H"]
    axes[1].plot(after["time"], after["Sq"], label="Sq")
    axes[1].plot(after["time"], after["Eq"], label="Eq")
    axes[1].plot(after["time"], after["H"], label="H")
    axes[1].plot(after["time"], isolated, "k--", label="total isolated / hospitalised")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_title("Isolation and hospital compartments")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(history, frames_dir, interval=1, dpi=80):
    """Save one PNG per recorded step showing positions and infection states.

    Files are named frame_<step>.png inside ``frames_dir``. Returns the list of paths.
    """
    frames_dir = Path(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)
    positions = history["positions"]
    codes = history["state_codes"]
    isolated = history["is_isolated"]
    time = history["time"]
    grid = history["grid_size"]
    paths = []
    for k in range(0, positions.shape[0], max(1, int(interval))):
        fig, ax = plt.subplots(figsize=(5.5, 5.5))
        for code in range(4):
            mask = codes[k] == code
            if np.any(mask):
                ax.scatter(positions[k][mask, 0], positions[k][mask, 1], s=8,
                           c=STATE_COLORS[code], label=STATE_LABELS[code])
        iso_mask = isolated[k]
        if np.any(iso_mask):
            ax.scatter(positions[k][iso_mask, 0], positions[k][iso_mask, 1], s=24,
                       facecolors="none", edgecolors="k", linewidths=0.6, label="isolated")
        ax.set_xlim(0, grid)
        ax.set_ylim(0, grid)
        ax.set_aspect("equal")
        ax.set_title(f"Day {time[k]:.0f}")
        ax.legend(fontsize=7, loc="upper right")
        paths.append(_save(fig, frames_dir / f"frame_{k}.png", dpi=dpi))
    return paths


def plot_spatial_timeseries(histories, path):
    """Infectious and isolated counts over time for each isolation strategy."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    for name, hist in histories.items():
        axes[0].plot(hist["time"], hist["I"], label=name)
        axes[1].plot(hist["time"], hist["isolated"], label=name)
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Spatial Brownian model: infectious count")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals in isolation")
    axes[1].set_title("Isolation status by strategy")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_fit_vs_data(observed, fits, path):
    """Observed cumulative cases against the fitted model predictions."""
    observed = np.asarray(observed, dtype=float)
    t = np.arange(observed.size)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(t, observed, "ko", ms=3, label="observed cumulative confirmed")
    for name, fit in fits.items():
        ax.plot(t, fit.predicted, label=f"{name} fit")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Cumulative infections")
    ax.set_title("Model fit to Hubei COVID-19 data")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
