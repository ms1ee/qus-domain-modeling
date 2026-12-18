"""Matplotlib figures for all models and studies (non-interactive Agg backend)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from utils import ensure_dir, get_logger  # noqa: E402

logger = get_logger(__name__)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _finish(fig, path):
    """Save a figure to disk, closing it afterwards."""
    target = Path(path)
    ensure_dir(target.parent)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    logger.info("saved figure %s", target)
    return target


def plot_si_model(result, path):
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="Susceptible S")
    ax.plot(t, result["I"], label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir_model(result, path):
    """Phase diagram (S vs I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram (S vs I)")
    ax1.grid(alpha=0.3)
    t = result["time"]
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], label=state, color=STATE_COLORS[state])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Infection curves before and after isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    t = baseline["time"]
    ax1.plot(t, baseline["I"], "--", label="I without isolation")
    ax1.plot(t, isolated["I"], label="I with isolation")
    ax1.plot(t, baseline["E"], "--", color="tab:orange", label="E without isolation")
    ax1.plot(t, isolated["E"], color="tab:olive", label="E with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("Transmission curves before and after isolation")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(t, isolated["Sq"], label="Sq (isolated susceptible)")
    ax2.plot(t, isolated["Eq"], label="Eq (isolated exposed)")
    ax2.plot(t, isolated["H"], label="H (hospitalised)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("Isolated and hospitalised compartments")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)


def plot_spatial_timeseries(result, path):
    """Time series of the spatial model, including the number of isolated individuals."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for state in ("S", "E", "I", "R"):
        ax.plot(t, result[state], label=state, color=STATE_COLORS[state])
    ax.plot(t, result["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model time series")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one scatter-plot frame per snapshot as frame_<day>.png. Returns the paths."""
    directory = ensure_dir(out_dir)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        for state in ("S", "E", "I", "R"):
            mask = (snap["state"] == state) & (~snap["isolated"])
            ax.scatter(snap["x"][mask], snap["y"][mask], s=8, c=STATE_COLORS[state], label=state)
        iso = snap["isolated"]
        if np.any(iso):
            ax.scatter(snap["x"][iso], snap["y"][iso], s=14, marker="x", c="k", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {snap['day']}")
        ax.legend(loc="upper right", fontsize=7)
        target = directory / f"frame_{int(snap['day'])}.png"
        fig.savefig(target, dpi=80)
        plt.close(fig)
        paths.append(target)
    logger.info("saved %d spatial frames to %s", len(paths), directory)
    return paths


def plot_real_data_fit(time, observed, predictions, path):
    """Observed active infections against fitted model predictions."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(time, observed["I"], "ko", ms=3, label="observed I")
    for name, pred in predictions.items():
        if "I" in pred:
            ax1.plot(time[: len(pred["I"])], pred["I"], label=f"{name} fit")
    ax1.set_xlabel("Days since first record")
    ax1.set_ylabel("Active infections")
    ax1.set_title("Real data fit: active infections")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(time, observed["R"], "ko", ms=3, label="observed R")
    for name, pred in predictions.items():
        if "R" in pred:
            ax2.plot(time[: len(pred["R"])], pred["R"], label=f"{name} fit")
    ax2.set_xlabel("Days since first record")
    ax2.set_ylabel("Removed (deaths + recovered)")
    ax2.set_title("Real data fit: removed")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _finish(fig, path)
