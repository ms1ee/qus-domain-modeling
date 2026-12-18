"""Matplotlib figures for every model (PRD 2.1, 2.3, 2.4)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend for batch runs
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange",
                "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=120):
    """Save a figure, creating the parent folder, and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=dpi)
    plt.close(fig)
    return target


def plot_si_model(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="Susceptible (S)")
    ax.plot(t, result["I"], label="Infectious (I)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_model(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax_ts, ax_ph) = plt.subplots(1, 2, figsize=(12, 5))
    for key, label in (("S", "Susceptible (S)"), ("I", "Infectious (I)"),
                       ("R", "Recovered (R)")):
        ax_ts.plot(t, result[key], label=label)
    ax_ts.set_xlabel("Time (days)")
    ax_ts.set_ylabel("Population")
    ax_ts.set_title("SIR time series")
    ax_ts.grid(alpha=0.3)
    ax_ts.legend()

    ax_ph.plot(result["S"], result["I"], color="tab:purple")
    ax_ph.scatter([result["S"][0]], [result["I"][0]], color="green",
                  label="start")
    ax_ph.scatter([result["S"][-1]], [result["I"][-1]], color="black",
                  label="end")
    ax_ph.set_xlabel("Susceptible (S)")
    ax_ph.set_ylabel("Infectious (I)")
    ax_ph.set_title("SIR phase diagram")
    ax_ph.grid(alpha=0.3)
    ax_ph.legend()
    fig.tight_layout()
    return _save(fig, path)


def plot_seir_model(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible"), ("E", "Exposed"),
                       ("I", "Infectious"), ("R", "Recovered")):
        ax.plot(result["time"], result[key], label=label,
                color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_iso, without_iso, path):
    """Compare transmission curves with and without isolation measures.

    Each argument is a dict of arrays with keys time, S, Sq, I, H, E, R.
    """
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    t = with_iso["time"]

    axes[0].plot(t, with_iso["I"], label="With isolation")
    axes[0].plot(t, without_iso["I"], "--", label="Without isolation")
    axes[0].set_title("Infectious individuals (I)")

    axes[1].plot(t, with_iso["S"] + with_iso["Sq"], label="With isolation")
    axes[1].plot(t, without_iso["S"] + without_iso["Sq"], "--",
                 label="Without isolation")
    axes[1].set_title("Susceptible pool (S + Sq)")

    axes[2].plot(t, with_iso["H"], label="With isolation")
    axes[2].plot(t, without_iso["H"], "--", label="Without isolation")
    axes[2].set_title("Hospitalised (H)")

    for ax in axes:
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Effect of isolation measures (isolation SEIR model)")
    fig.tight_layout()
    return _save(fig, path)


def plot_spatial_frame(individuals, grid_size, step, path):
    """Draw individual positions coloured by state; isolated ones are crossed."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state in ("S", "E", "I", "R"):
        group = [ind for ind in individuals if ind.state == state]
        if not group:
            continue
        xs = np.array([ind.x for ind in group])
        ys = np.array([ind.y for ind in group])
        iso = np.array([ind.is_isolated for ind in group], dtype=bool)
        if (~iso).any():
            ax.scatter(xs[~iso], ys[~iso], s=8, color=STATE_COLORS[state],
                       label=state)
        if iso.any():
            ax.scatter(xs[iso], ys[iso], s=18, marker="x",
                       color=STATE_COLORS[state],
                       label=f"{state} (isolated)")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, step {step}")
    ax.legend(loc="upper right", fontsize=7, markerscale=1.5)
    return _save(fig, path, dpi=80)


def plot_spatial_timeseries(with_hist, without_hist, path):
    """State counts over time with and without isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    for ax, hist, title in ((axes[0], with_hist, "With isolation"),
                            (axes[1], without_hist, "Without isolation")):
        for key in ("S", "E", "I", "R"):
            ax.plot(hist["time"], hist[key], label=key, color=STATE_COLORS[key])
        ax.set_xlabel("Time (days)")
        ax.set_title(f"Spatial Brownian model: {title}")
        ax.grid(alpha=0.3)
        ax.legend()
    axes[0].set_ylabel("Individuals")
    fig.tight_layout()
    return _save(fig, path)
