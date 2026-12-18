"""Matplotlib figure generation for all models and analyses."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend, safe on headless systems
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

COLORS = {
    "S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green",
    "Sq": "tab:cyan", "Eq": "tab:purple", "H": "tab:brown",
}


def _save(fig, path, dpi=120):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=dpi)
    plt.close(fig)
    return str(target)


def _style(ax, title, xlabel, ylabel):
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.3)
    ax.legend()


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], color=COLORS["S"], label="S (susceptible)")
    ax.plot(t, result["I"], color=COLORS["I"], label="I (infectious)")
    _style(ax, "SI model", "Day", "Individuals")
    return _save(fig, path)


def plot_sir(result, basic_reproduction_number, path):
    """Phase diagram (S vs I) and time series of the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple", label="trajectory")
    ax1.scatter([result["S"][0]], [result["I"][0]], color="black", zorder=3, label="start")
    _style(ax1, f"SIR phase diagram (R0 = {basic_reproduction_number:.2f})",
           "Susceptible S", "Infectious I")
    for key in ("S", "I", "R"):
        ax2.plot(t, result[key], color=COLORS[key], label=key)
    _style(ax2, "SIR time series", "Day", "Individuals")
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], color=COLORS[key], label=key)
    _style(ax, f"SEIR model (R0 = {result['R0_basic']:.2f})", "Day", "Individuals")
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious curves and isolation-related states before/after isolation.

    ``baseline`` and ``isolated`` are solved IsolationSEIRModel instances.
    """
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(baseline.time, baseline.I, "--", color=COLORS["I"], label="I without isolation")
    ax1.plot(isolated.time, isolated.I, "-", color=COLORS["I"], label="I with isolation")
    ax1.plot(baseline.time, baseline.E, "--", color=COLORS["E"], label="E without isolation")
    ax1.plot(isolated.time, isolated.E, "-", color=COLORS["E"], label="E with isolation")
    _style(ax1, "Transmission curves before and after isolation", "Day", "Individuals")
    ax2.plot(baseline.time, baseline.H, "--", color=COLORS["H"], label="H without isolation")
    ax2.plot(isolated.time, isolated.H, "-", color=COLORS["H"], label="H with isolation")
    ax2.plot(isolated.time, isolated.Sq + isolated.Eq, "-", color=COLORS["Sq"],
             label="Sq + Eq (isolated population)")
    _style(ax2, "Hospitalisation and isolated population", "Day", "Individuals")
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Compartment counts over time for the spatial Brownian model."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], color=COLORS[key], label=key)
    ax.plot(t, history["isolated"], "--", color="black", label="isolated")
    _style(ax, "Spatial Brownian SEIR: time series", "Day", "Individuals")
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, out_dir, dpi=80):
    """Save one scatter-plot frame per recorded day as frame_<k>.png."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for k, (xs, ys, states) in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(5, 5))
        for state in ("S", "E", "I", "R"):
            mask = states == state
            ax.scatter(xs[mask], ys[mask], s=8, color=COLORS[state], label=state)
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {k}")
        ax.legend(loc="upper right", fontsize=7)
        paths.append(_save(fig, out / f"frame_{k}.png", dpi=dpi))
    return paths


def plot_fit(estimate, path):
    """Observed versus fitted I and R for a parameter-estimation result."""
    t = estimate["time"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, key in zip(axes, ("I", "R")):
        ax.scatter(t, estimate["observed"][key], s=12, color="black",
                   label=f"observed {key}")
        ax.plot(t, estimate["fitted"][key], color=COLORS[key],
                label=f"{estimate['model']} fit")
        _style(ax, f"{estimate['model']} fit to Hubei data: {key}", "Day index", "Individuals")
    return _save(fig, path)
