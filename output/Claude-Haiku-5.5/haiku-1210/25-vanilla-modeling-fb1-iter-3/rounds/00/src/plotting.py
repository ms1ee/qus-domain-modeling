"""Matplotlib figures for the epidemic models, data fits and spatial simulations."""

import os

import matplotlib

matplotlib.use("Agg")  # headless rendering: works without a display

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure, creating the directory if needed, and close it."""
    directory = os.path.dirname(os.fspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_title("SI model time series")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir_result(result, path):
    """Phase diagram (S vs I) and time series of S, I, R for the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:red")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram")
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


def plot_seir_result(result, path):
    """Multi-state time series of S, E, I, R for the SEIR model."""
    t = result["time"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_title("SEIR model time series")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare transmission with and without isolation.

    Left: infectious (I) and infectious plus hospitalised (I + H) curves.
    Right: isolated susceptible (Sq), isolated exposed (Eq) and hospital (H)
    compartments under the isolation policy.
    """
    t = np.arange(len(baseline["I"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, baseline["I"], "--", label="I without isolation (q=0)")
    ax1.plot(t, isolated["I"], label="I with isolation")
    ax1.plot(t, isolated["I"] + isolated["H"], label="I + H with isolation", alpha=0.6)
    ax1.set_title("Effect of isolation on infectious individuals")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(t, isolated["Sq"], label="Sq (isolated susceptible)")
    ax2.plot(t, isolated["Eq"], label="Eq (isolated exposed)")
    ax2.plot(t, isolated["H"], label="H (hospital)")
    ax2.set_title("Isolation and hospital compartments")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(histories, path):
    """Infectious counts and cumulative infections for each isolation strategy."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for label, hist in histories.items():
        ax1.plot(hist["time"], hist["I"], label=label)
        ax2.plot(hist["time"], hist["cumulative_infected"], label=label)
    ax1.set_title("Infectious individuals (spatial Brownian model)")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Individuals")
    ax1.grid(alpha=0.3)
    ax1.legend(fontsize=8)
    ax2.set_title("Cumulative infected individuals")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.grid(alpha=0.3)
    ax2.legend(fontsize=8)
    return _save(fig, path)


def save_spatial_frames(snapshots, out_dir, grid_size):
    """Save one PNG per snapshot as frame_<index>.png inside out_dir.

    Each frame shows individual positions coloured by health state; isolated
    individuals are drawn as black crosses.  Returns the list of file paths.
    """
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for index, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        isolated = snap["isolated"]
        for state, color in STATE_COLORS.items():
            mask = (snap["state"] == state) & ~isolated
            ax.scatter(snap["x"][mask], snap["y"][mask], s=6, c=color, label=state)
        if isolated.any():
            ax.scatter(snap["x"][isolated], snap["y"][isolated], s=14, marker="x",
                       c="black", label="isolated")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {snap['day']:g}")
        ax.legend(loc="upper right", fontsize=7, markerscale=2)
        path = os.path.join(out_dir, f"frame_{index}.png")
        paths.append(_save(fig, path))
    return paths


def plot_fit_comparison(observed, predictions, path):
    """Observed active infections against the fitted model predictions."""
    fig, ax = plt.subplots(figsize=(9, 5))
    t = np.arange(len(observed))
    ax.plot(t, observed, "k.", label="observed I")
    for name, pred in predictions.items():
        ax.plot(t[:len(pred)], pred, label=f"{name} fit")
    ax.set_title("Model fit to Hubei active infections")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active infections")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)
