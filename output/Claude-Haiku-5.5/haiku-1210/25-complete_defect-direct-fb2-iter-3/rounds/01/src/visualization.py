"""Matplotlib figures for all simulation and analysis outputs."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange",
                "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to ``path``, creating parent folders and closing it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, reproduction_number, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S")
    ax1.set_ylabel("I")
    ax1.set_title(f"SIR phase diagram (R0 = {reproduction_number:.2f})")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, label in (("S", "S"), ("E", "E"), ("I", "I"), ("R", "R")):
        ax.plot(t, result[key], label=label)
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(comparison, path):
    """Compare infectious and ever-infected curves with and without isolation."""
    with_iso = comparison["with"]
    without = comparison["without"]
    population = comparison["N"]
    t = with_iso["time"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, without["I"], "--", label="without isolation")
    ax1.plot(t, with_iso["I"], label="with isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Infectious individuals I(t)")
    ax1.set_title("Infectious curve")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, population - without["S"] - without["Sq"], "--",
             label="without isolation")
    ax2.plot(t, population - with_iso["S"] - with_iso["Sq"],
             label="with isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Cumulative infected")
    ax2.set_title("Cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_frame(snapshot, grid_size, path):
    """Scatter plot of individual positions coloured by infection state."""
    fig, ax = plt.subplots(figsize=(6, 6))
    x, y = snapshot["x"], snapshot["y"]
    states = snapshot["state"]
    isolated = snapshot["isolated"]
    for state, color in STATE_COLORS.items():
        mask = (states == state) & (~isolated)
        ax.scatter(x[mask], y[mask], s=10, c=color, label=state)
    if np.any(isolated):
        ax.scatter(x[isolated], y[isolated], s=30, facecolors="none",
                   edgecolors="black", label="isolated")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {snapshot['day']}")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(run, path):
    """Time series of compartment counts for the spatial simulation."""
    t = run["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, run[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, run["isolated"], "k--", label="isolated")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian SEIR simulation")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_data_fit(observed, predictions, path):
    """Observed daily active infections against model predictions."""
    observed = np.asarray(observed, dtype=float)
    t = np.arange(observed.size)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(t, observed, "k.", label="observed")
    for name, pred in predictions.items():
        ax.plot(t, pred, label=name)
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infections")
    ax.set_title("Model fit to Hubei COVID-19 data")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
