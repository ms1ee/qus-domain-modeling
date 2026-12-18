"""Matplotlib figures for all models, isolation comparison, spatial frames and data fits."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the parent directory if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _time(result, length):
    """Return the time vector of a result, defaulting to day indices."""
    return result["time"] if "time" in result else np.arange(length, dtype=float)


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = _time(result, len(result["S"]))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].plot(result["S"][0], result["I"][0], "go", label="start")
    axes[0].plot(result["S"][-1], result["I"][-1], "ro", label="end")
    axes[0].set_xlabel("S (susceptible)")
    axes[0].set_ylabel("I (infectious)")
    axes[0].set_title("SIR phase diagram")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    t = _time(result, len(result["S"]))
    axes[1].plot(t, result["S"], label="S")
    axes[1].plot(t, result["I"], label="I")
    axes[1].plot(t, result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Number of individuals")
    axes[1].set_title("SIR time series")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I, R for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = _time(result, len(result["S"]))
    for key, label in (("S", "S"), ("E", "E"), ("I", "I"), ("R", "R")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious counts and ever-infected totals with and without isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = baseline["time"]
    population = baseline["S"][0] + baseline["E"][0] + baseline["I"][0] + baseline["Sq"][0] \
        + baseline["Eq"][0] + baseline["H"][0] + baseline["R"][0]
    axes[0].plot(t, baseline["I"], "--", label="without isolation")
    axes[0].plot(t, isolated["I"], label="with isolation")
    axes[0].set_title("Infectious individuals I(t)")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Number of individuals")
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    ever_base = population - baseline["S"] - baseline["Sq"]
    ever_iso = population - isolated["S"] - isolated["Sq"]
    axes[1].plot(t, ever_base, "--", label="without isolation")
    axes[1].plot(t, ever_iso, label="with isolation")
    axes[1].set_title("Cumulative ever-infected (N - S - Sq)")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Number of individuals")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """Time series of agent counts in the spatial model (optionally with a baseline I)."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.plot(t, result["isolated"], ":", color="gray", label="isolated")
    if baseline is not None:
        ax.plot(baseline["time"], baseline["I"], "--", color="tab:red",
                alpha=0.6, label="I (no isolation)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one scatter-plot frame per snapshot as frame_<step>.png."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in snapshots:
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            ax.scatter(snap["x"][mask], snap["y"][mask], s=12, c=color, label=state)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_xlabel("x (grid units)")
        ax.set_ylabel("y (grid units)")
        ax.set_title(f"Day {snap['time']:g}")
        ax.legend(loc="upper right", fontsize=8)
        path = out_dir / f"frame_{snap['step']}.png"
        fig.savefig(path, dpi=100)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_fit(t, observed, fits, path):
    """Plot observed series against the predictions of each fitted model."""
    names = list(observed.keys())
    fig, axes = plt.subplots(1, len(names), figsize=(6 * len(names), 4.5), squeeze=False)
    for ax, name in zip(axes[0], names):
        ax.plot(t, observed[name], "k.", label=f"observed {name}")
        for fit in fits:
            if name in fit["predictions"]:
                ax.plot(t, fit["predictions"][name], label=f"{fit['model']} fit")
        ax.set_title(name)
        ax.set_xlabel("Days since first record")
        ax.set_ylabel("Count")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    return _save(fig, path)
