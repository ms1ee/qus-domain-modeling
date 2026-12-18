"""Matplotlib figures for every model and analysis in the project."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLOURS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
FIGURE_DPI = 150
FRAME_DPI = 90


def _save(fig, path):
    """Save a figure to disk, creating the directory and closing the figure."""
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        fig.tight_layout()
        fig.savefig(path, dpi=FIGURE_DPI)
    finally:
        plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S(t) and I(t) for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    time = result["time"]
    ax.plot(time, result["S"], label="Susceptible S(t)")
    ax.plot(time, result["I"], label="Infectious I(t)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    s_vals, i_vals = result["S"], result["I"]
    ax1.plot(s_vals, i_vals, color="tab:purple")
    ax1.scatter([s_vals[0]], [i_vals[0]], color="green", zorder=3, label="start")
    ax1.scatter([s_vals[-1]], [i_vals[-1]], color="red", zorder=3, label="end")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title("SIR phase diagram")
    ax1.legend()
    ax1.grid(alpha=0.3)

    time = result["time"]
    ax2.plot(time, s_vals, label="S(t)")
    ax2.plot(time, i_vals, label="I(t)")
    ax2.plot(time, result["R"], label="R(t)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series (S, E, I, R) of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    time = result["time"]
    for key, label in (("S", "S(t)"), ("E", "E(t)"), ("I", "I(t)"), ("R", "R(t)")):
        ax.plot(time, result[key], label=label)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model simulation")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Compare E, I and H with and without isolation measures.

    Args:
        baseline, isolated: dicts with keys time, E, I, H (numpy arrays).
    """
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    titles = {"E": "Exposed E(t)", "I": "Infectious I(t)", "H": "Hospitalised H(t)"}
    for ax, key in zip(axes, ("E", "I", "H")):
        ax.plot(baseline["time"], baseline[key], "--", label="without isolation (q = 0)")
        ax.plot(isolated["time"], isolated[key], label="with isolation")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Individuals")
        ax.set_title(titles[key])
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures on transmission")
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Counts of S, E, I, R and isolated individuals over time."""
    fig, ax = plt.subplots(figsize=(9, 5))
    time = history["time"]
    for state, colour in STATE_COLOURS.items():
        ax.plot(time, history[state], color=colour, label=f"{state} (count)")
    ax.plot(time, history["isolated"], "k--", label="isolated individuals")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Individuals")
    ax.set_title("Spatial Brownian model: population states")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(snapshots, grid_size, output_dir):
    """Save one scatter-plot frame per snapshot as frame_<day>.png.

    Returns:
        number of frames written.
    """
    os.makedirs(output_dir, exist_ok=True)
    for day, snap in enumerate(snapshots):
        fig, ax = plt.subplots(figsize=(6, 6))
        try:
            states = np.asarray(snap["state"])
            x_vals = np.asarray(snap["x"])
            y_vals = np.asarray(snap["y"])
            isolated = np.asarray(snap["isolated"], dtype=bool)
            for state, colour in STATE_COLOURS.items():
                mask = states == state
                ax.scatter(x_vals[mask], y_vals[mask], s=8, color=colour, label=state)
            if np.any(isolated):
                ax.scatter(
                    x_vals[isolated],
                    y_vals[isolated],
                    s=32,
                    facecolors="none",
                    edgecolors="black",
                    linewidths=0.6,
                    label="isolated",
                )
            ax.set_xlim(0, grid_size)
            ax.set_ylim(0, grid_size)
            ax.set_title(f"Day {day}")
            ax.set_xlabel("x")
            ax.set_ylabel("y")
            ax.legend(loc="upper right", fontsize=7)
            fig.savefig(os.path.join(output_dir, "frame_%d.png" % day), dpi=FRAME_DPI)
        finally:
            plt.close(fig)
    return len(snapshots)


def plot_model_fit(time, observed, predictions, path):
    """Observed active cases against each model's prediction."""
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(time, observed, "k.", label="observed I(t)")
    for name, predicted in predictions.items():
        ax.plot(time, predicted, label=f"{name} prediction")
    ax.set_xlabel("Day index")
    ax.set_ylabel("Active cases")
    ax.set_title("Model fit to Hubei data")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)
