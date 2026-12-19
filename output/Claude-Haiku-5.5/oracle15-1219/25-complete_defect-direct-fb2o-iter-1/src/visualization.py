"""Matplotlib figures for model results, real-data fits and spatial spread."""

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend: files only, no windows

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save ``fig`` to ``path`` (creating folders) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("Saved figure %s", path)
    return path


def plot_si(result, path):
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible (S)")
    ax.plot(result["time"], result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible (S)")
    ax1.set_ylabel("Infectious (I)")
    ax1.set_title("SIR phase diagram")
    ax1.grid(alpha=0.3)

    ax2.plot(result["time"], result["S"], label="S")
    ax2.plot(result["time"], result["I"], label="I")
    ax2.plot(result["time"], result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[state], color=STATE_COLORS[state], label=state)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolation, path):
    """Compare transmission curves without and with isolation measures.

    Parameters
    ----------
    baseline, isolation : dict
        Trajectory dictionaries with keys ``time``, ``I``, ``H``, ``Sq``, ``Eq``.
    """
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    panels = (
        ("I", "Infectious (I)"),
        ("H", "Hospitalised (H)"),
    )
    for ax, (key, title) in zip(axes[:2], panels):
        ax.plot(baseline["time"], baseline[key], "--", label="no isolation")
        ax.plot(isolation["time"], isolation[key], label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
        ax.legend()

    ax = axes[2]
    ax.plot(baseline["time"], baseline["Sq"] + baseline["Eq"], "--",
            label="isolated, no isolation policy")
    ax.plot(isolation["time"], isolation["Sq"] + isolation["Eq"],
            label="isolated, with isolation")
    ax.set_title("Isolated individuals (Sq + Eq)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_spatial_timeseries(histories, path):
    """Infectious and susceptible counts for each isolation scenario.

    Parameters
    ----------
    histories : dict[str, dict]
        Scenario name -> result of ``SpatialBrownianModel.run_simulation``.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    for name, result in histories.items():
        ax1.plot(result["time"], result["I"], label=name)
        ax2.plot(result["time"], result["S"], label=name)
    ax1.set_title("Infectious individuals (spatial model)")
    ax2.set_title("Susceptible individuals (spatial model)")
    for ax in (ax1, ax2):
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, interval, grid_size):
    """Save spatial snapshots as ``frame_<day>.png`` every ``interval`` days.

    Returns
    -------
    list[pathlib.Path]
        Paths of the frames written.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    interval = max(1, int(interval))
    paths = []
    for snap in snapshots:
        day = snap["day"]
        if day % interval != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state in ("S", "E", "I", "R"):
            mask = (snap["state"] == state) & (~snap["isolated"])
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8,
                       color=STATE_COLORS[state], label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=30, facecolors="none",
                       edgecolors="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
        path = out / f"frame_{day}.png"
        fig.tight_layout()
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    logger.info("Saved %d spatial frames to %s", len(paths), out)
    return paths


def plot_model_vs_data(time_axis, observed, predictions, path):
    """Plot observed cumulative infections against model predictions.

    Parameters
    ----------
    time_axis : array-like
        X-axis values (for example dates).
    observed : array-like
        Observed cumulative confirmed cases.
    predictions : dict[str, array-like]
        Model name -> predicted cumulative infections.
    """
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(time_axis, observed, "ko", markersize=3, label="observed")
    for name, pred in predictions.items():
        ax.plot(time_axis, pred, label=f"{name} model")
    ax.set_xlabel("Date")
    ax.set_ylabel("Cumulative infections")
    ax.set_title("Model predictions versus Hubei COVID-19 data")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()
    return _save(fig, path)
