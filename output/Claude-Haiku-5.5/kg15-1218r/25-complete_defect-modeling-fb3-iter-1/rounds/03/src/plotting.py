"""Matplotlib figure generation for simulations, comparisons and spatial frames."""

import os

import matplotlib

matplotlib.use("Agg")  # headless rendering; no display required
import matplotlib.pyplot as plt  # noqa: E402  (must follow matplotlib.use)

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save a figure, create its folder if necessary and close it."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Time series and phase diagram (S versus I) of the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = result["time"]
    axes[0].plot(t, result["S"], label="S")
    axes[0].plot(t, result["I"], label="I")
    axes[0].plot(t, result["R"], label="R")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("SIR time series")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].scatter([result["S"][0]], [result["I"][0]], color="k", zorder=3,
                    label="start")
    axes[1].set_xlabel("S (susceptible)")
    axes[1].set_ylabel("I (infectious)")
    axes[1].set_title("SIR phase diagram")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare infectious and removed curves before and after isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = baseline["time"]
    axes[0].plot(t, baseline["I"], "--", color="tab:red", label="I without isolation")
    axes[0].plot(t, isolated["I"], color="tab:red", label="I with isolation")
    axes[0].plot(t, isolated["H"], color="tab:purple", label="H (hospitalised)")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("Infectious curve: isolation comparison")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(t, baseline["R"], "--", color="tab:green", label="R without isolation")
    axes[1].plot(t, isolated["R"], color="tab:green", label="R with isolation")
    axes[1].plot(t, isolated["Sq"] + isolated["Eq"], color="tab:gray",
                 label="Sq + Eq (isolated)")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals")
    axes[1].set_title("Removed and isolated populations")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(with_series, without_series, path):
    """Spatial model time series: state counts and the effect of isolation."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    t = with_series["time"]
    for key in ("S", "E", "I", "R"):
        axes[0].plot(t, with_series[key], color=STATE_COLORS[key], label=key)
    axes[0].plot(t, with_series["isolated"], "k:", label="isolated")
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Individuals")
    axes[0].set_title("Spatial SEIR with isolation (default strategy)")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    axes[1].plot(t, without_series["I"], "--", color="tab:red",
                 label="I without isolation")
    axes[1].plot(t, with_series["I"], color="tab:red", label="I with isolation")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Infectious individuals")
    axes[1].set_title("Inhibition of transmission by isolation")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_frames(snapshots, grid_size, directory, interval=1):
    """Save one PNG per selected day showing positions and infection status.

    Frames are named ``frame_<day>.png`` inside ``directory``. Isolated
    individuals are drawn with crosses. Returns the list of saved paths.
    """
    os.makedirs(directory, exist_ok=True)
    interval = max(1, int(interval))
    paths = []
    for snap in snapshots:
        day = snap["day"]
        if day % interval != 0:
            continue
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            in_state = snap["state"] == state
            free = in_state & ~snap["isolated"]
            ax.scatter(snap["x"][free], snap["y"][free], s=10, c=color, label=state)
            iso = in_state & snap["isolated"]
            if np.any(iso):
                ax.scatter(snap["x"][iso], snap["y"][iso], s=18, c=color, marker="x")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_aspect("equal")
        ax.set_title(f"Day {day}")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save(fig, os.path.join(directory, f"frame_{day}.png")))
    return paths


def plot_model_fit(observed, predictions, path):
    """Plot observed I and R against the fitted model trajectories."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    days = np.arange(len(observed["I"]))
    for ax, key in zip(axes, ("I", "R")):
        ax.plot(days, observed[key], "ko", markersize=3, label="observed")
        for name, pred in predictions.items():
            ax.plot(days[:len(pred[key])], pred[key], label=name)
        ax.set_xlabel("Day")
        ax.set_ylabel(key)
        ax.set_title(f"Hubei data fit: {key}")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)


import numpy as np  # noqa: E402  (used by plotting helpers above)
