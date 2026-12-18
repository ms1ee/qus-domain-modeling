"""Matplotlib figures for model results, comparisons and spatial spread frames."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure to disk and close it."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return str(out)


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    s = np.asarray(result["S"], dtype=float)
    i = np.asarray(result["I"], dtype=float)
    t = np.arange(s.size)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, s, color=STATE_COLORS["S"], label="S (susceptible)")
    ax.plot(t, i, color=STATE_COLORS["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_model(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    s = np.asarray(result["S"], dtype=float)
    i = np.asarray(result["I"], dtype=float)
    r = np.asarray(result["R"], dtype=float)
    t = np.arange(s.size)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(t, s, color=STATE_COLORS["S"], label="S")
    ax1.plot(t, i, color=STATE_COLORS["I"], label="I")
    ax1.plot(t, r, color=STATE_COLORS["R"], label="R")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Population")
    ax1.set_title("SIR time series")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(s, i, color="purple")
    ax2.scatter([s[0]], [i[0]], color="green", label="start")
    ax2.scatter([s[-1]], [i[-1]], color="black", label="end")
    ax2.set_xlabel("S (susceptible)")
    ax2.set_ylabel("I (infectious)")
    ax2.set_title("SIR phase diagram (S-I)")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for the SEIR model."""
    t = np.asarray(result["time"], dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state, label in (("S", "S (susceptible)"), ("E", "E (exposed)"),
                         ("I", "I (infectious)"), ("R", "R (recovered)")):
        ax.plot(t, np.asarray(result[state], dtype=float),
                color=STATE_COLORS[state], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission curves with and without isolation measures.

    Each argument is a dict with keys time, S, E, I, Sq, Eq, H, R.
    """
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    t = np.asarray(isolated["time"], dtype=float)
    ax = axes[0, 0]
    ax.plot(t, baseline["I"], "--", color="gray", label="no isolation")
    ax.plot(t, isolated["I"], color=STATE_COLORS["I"], label="with isolation")
    ax.set_title("Infectious (I)")
    ax = axes[0, 1]
    ax.plot(t, baseline["E"], "--", color="gray", label="no isolation")
    ax.plot(t, isolated["E"], color=STATE_COLORS["E"], label="with isolation")
    ax.set_title("Exposed (E)")
    ax = axes[1, 0]
    ax.plot(t, baseline["H"], "--", color="gray", label="no isolation")
    ax.plot(t, isolated["H"], color="tab:purple", label="with isolation")
    ax.set_title("Hospitalised (H)")
    ax = axes[1, 1]
    cum_base = baseline["S"][0] - baseline["S"] - baseline["Sq"]
    cum_iso = isolated["S"][0] - isolated["S"] - isolated["Sq"]
    ax.plot(t, cum_base, "--", color="gray", label="no isolation")
    ax.plot(t, cum_iso, color="tab:green", label="with isolation")
    ax.set_title("Cumulative infections")
    for ax in axes.ravel():
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of state counts and isolated individuals for the spatial model."""
    t = np.asarray(history["time"], dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for state in ("S", "E", "I", "R"):
        ax.plot(t, np.asarray(history[state], dtype=float),
                color=STATE_COLORS[state], label=state)
    ax.plot(t, np.asarray(history["isolated"], dtype=float), "--", color="black",
            label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(model, day, path):
    """Scatter plot of individual positions coloured by infection status."""
    xs = np.array([ind.x for ind in model.individuals], dtype=float)
    ys = np.array([ind.y for ind in model.individuals], dtype=float)
    states = np.array([ind.state for ind in model.individuals])
    isolated = np.array([ind.is_isolated for ind in model.individuals], dtype=bool)
    fig, ax = plt.subplots(figsize=(5.5, 5.0))
    for state in ("S", "E", "I", "R"):
        mask = states == state
        ax.scatter(xs[mask], ys[mask], s=8, color=STATE_COLORS[state], label=state, alpha=0.8)
    if isolated.any():
        ax.scatter(xs[isolated], ys[isolated], s=22, facecolors="none",
                   edgecolors="black", linewidths=0.6, label="isolated")
    ax.set_xlim(0, model.grid_size)
    ax.set_ylim(0, model.grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Day {day}")
    ax.legend(loc="upper right", fontsize=7)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=80)
    plt.close(fig)
    return str(out)


def plot_real_data_fit(dates, observed_cumulative, predictions, path):
    """Observed cumulative infections versus model predictions.

    Args:
        dates: sequence of dates (length n).
        observed_cumulative: array of observed cumulative infections.
        predictions: dict model name -> predicted cumulative array.
    """
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(dates, observed_cumulative, "o", markersize=3, color="black", label="observed (I+R)")
    for name, values in predictions.items():
        ax.plot(dates, values, label=f"{name} fit")
    ax.set_xlabel("Date")
    ax.set_ylabel("Cumulative infections")
    ax.set_title("Hubei COVID-19: model fit to observed data")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    return _save(fig, path)
