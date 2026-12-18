"""Matplotlib figure generation for all models (non-interactive Agg backend)."""

import logging
import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

logger = logging.getLogger(__name__)

COLORS = {
    "S": "tab:blue",
    "E": "tab:orange",
    "I": "tab:red",
    "R": "tab:green",
    "Sq": "tab:purple",
    "Eq": "tab:brown",
    "H": "tab:gray",
}


def _finish(fig, path):
    """Save and close a figure."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    logger.info("Saved figure %s", path)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    days = np.arange(len(result["S"]))
    ax.plot(days, result["S"], color=COLORS["S"], label="Susceptible S")
    ax.plot(days, result["I"], color=COLORS["I"], label="Infectious I")
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_sir(result, path, title="SIR model"):
    """Phase diagram (S versus I) and time series of S, I and R."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    s, i, r = result["S"], result["I"], result["R"]
    days = np.arange(len(s))
    ax1.plot(s, i, color="tab:purple")
    ax1.scatter([s[0]], [i[0]], color="green", zorder=3, label="start")
    ax1.scatter([s[-1]], [i[-1]], color="black", zorder=3, label="end")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title(f"{title}: phase diagram")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(days, s, color=COLORS["S"], label="S")
    ax2.plot(days, i, color=COLORS["I"], label="I")
    ax2.plot(days, r, color=COLORS["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title(f"{title}: time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    days = result["time"] if "time" in result else np.arange(len(result["S"]))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(days, result[key], color=COLORS[key], label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _finish(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious, hospitalised and quarantined curves with and without isolation.

    ``baseline`` and ``isolated`` are dicts produced by
    ``IsolationSEIRModel.as_dict()``.
    """
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    days = baseline["time"]
    panels = (
        ("I", "Infectious I"),
        ("H", "Hospitalised H"),
        ("QUARANTINED", "Quarantined (Sq + Eq)"),
    )
    for ax, (key, title) in zip(axes, panels):
        if key == "QUARANTINED":
            base_curve = np.asarray(baseline["Sq"]) + np.asarray(baseline["Eq"])
            iso_curve = np.asarray(isolated["Sq"]) + np.asarray(isolated["Eq"])
        else:
            base_curve = np.asarray(baseline[key])
            iso_curve = np.asarray(isolated[key])
        ax.plot(days, base_curve, "--", color="gray", label="without isolation")
        ax.plot(days, iso_curve, color="tab:red", label="with isolation")
        ax.set_title(title)
        ax.set_xlabel("Day")
        ax.set_ylabel("Number of individuals")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures (isolation-enhanced SEIR)")
    return _finish(fig, path)


def plot_spatial_timeseries(runs, path):
    """Infectious counts and cumulative infections for several isolation strategies.

    Parameters
    ----------
    runs : dict
        Strategy label -> result dict from ``SpatialBrownianModel.run_simulation``.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    for label, result in runs.items():
        days = result["time"]
        total = result["S"][0] + result["E"][0] + result["I"][0] + result["R"][0]
        ax1.plot(days, result["I"], label=label)
        ax2.plot(days, total - result["S"], label=label)
    ax1.set_title("Infectious individuals (spatial model)")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Number of individuals")
    ax2.set_title("Cumulative infected (spatial model)")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Number of individuals")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _finish(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one PNG per snapshot as ``frame_<index>.png`` inside ``out_dir``.

    Returns
    -------
    list[str]
        Paths of the written frames.
    """
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, snapshot in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in (("S", "tab:blue"), ("E", "tab:orange"),
                             ("I", "tab:red"), ("R", "tab:green")):
            mask = snapshot["state"] == state
            ax.scatter(snapshot["x"][mask], snapshot["y"][mask], s=6, c=color, label=state)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Spatial spread, day {snapshot['day']}")
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.legend(loc="upper right", fontsize=8, markerscale=2)
        path = os.path.join(out_dir, f"frame_{index}.png")
        paths.append(_finish(fig, path))
    return paths
