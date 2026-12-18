"""Figure generation for all models and analyses (matplotlib, headless)."""

import os

import matplotlib

matplotlib.use("Agg")  # headless backend; must be set before importing pyplot
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}
DPI = 150


def _save_figure(fig, path):
    """Save a figure, creating its directory, and close it."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_si(result, path):
    """Plot the SI time series (S and I against time)."""
    fig, ax = plt.subplots(figsize=(8, 5))
    time = result["time"]
    ax.plot(time, result["S"], label="S (susceptible)")
    ax.plot(time, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)


def plot_sir(result, path):
    """Plot the SIR phase diagram (S vs I) and the time series."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].plot(result["S"], result["I"], color="tab:purple")
    axes[0].set_xlabel("S (susceptible)")
    axes[0].set_ylabel("I (infectious)")
    axes[0].set_title("SIR phase diagram")
    axes[0].grid(alpha=0.3)
    time = result["time"]
    axes[1].plot(time, result["S"], label="S")
    axes[1].plot(time, result["I"], label="I")
    axes[1].plot(time, result["R"], label="R")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("SIR time series")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save_figure(fig, path)


def plot_seir(result, path):
    """Plot all SEIR compartments and a zoom on E and I."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    time = result["time"]
    for state in ("S", "E", "I", "R"):
        axes[0].plot(time, result[state], label=state, color=STATE_COLORS[state])
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Population")
    axes[0].set_title("SEIR compartments")
    axes[0].grid(alpha=0.3)
    axes[0].legend()
    for state in ("E", "I"):
        axes[1].plot(time, result[state], label=state, color=STATE_COLORS[state])
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Population")
    axes[1].set_title("Exposed and infectious")
    axes[1].grid(alpha=0.3)
    axes[1].legend()
    return _save_figure(fig, path)


def plot_isolation_comparison(baseline, isolation, path):
    """Compare trajectories with and without isolation measures."""
    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    time = baseline["time"]
    panels = [
        ("I", "Infectious I"),
        ("H", "Hospitalised H"),
    ]
    for ax, (key, title) in zip(axes[:2], panels):
        ax.plot(time, baseline[key], "--", label="without isolation")
        ax.plot(time, isolation[key], label="with isolation")
        ax.set_xlabel("Time (days)")
        ax.set_ylabel("Population")
        ax.set_title(title)
        ax.grid(alpha=0.3)
        ax.legend()
    axes[2].plot(time, baseline["E"], "--", label="E without isolation")
    axes[2].plot(time, isolation["E"], label="E with isolation")
    axes[2].plot(time, isolation["Sq"] + isolation["Eq"], label="isolated Sq+Eq")
    axes[2].set_xlabel("Time (days)")
    axes[2].set_ylabel("Population")
    axes[2].set_title("Exposed and isolated populations")
    axes[2].grid(alpha=0.3)
    axes[2].legend()
    return _save_figure(fig, path)


def plot_spatial_timeseries(results, path):
    """Plot infectious counts and cumulative infections for each strategy."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for name, result in results.items():
        axes[0].plot(result["time"], result["I"], label=name)
        axes[1].plot(result["time"], result["ever_infected"], label=name)
    axes[0].set_xlabel("Time (days)")
    axes[0].set_ylabel("Infectious individuals")
    axes[0].set_title("Spatial model: infectious count")
    axes[1].set_xlabel("Time (days)")
    axes[1].set_ylabel("Individuals ever infected")
    axes[1].set_title("Spatial model: cumulative infections")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend()
    return _save_figure(fig, path)


def save_spatial_frames(result, grid_size, out_dir, dpi=80):
    """Save one PNG per day showing positions and infection states.

    Files are named ``frame_<day>.png`` inside ``out_dir``.

    Returns:
        list[str]: Paths of the written frames.
    """
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for day in range(len(result["time"])):
        fig, ax = plt.subplots(figsize=(6, 6))
        positions = result["positions"][day]
        states = result["states"][day]
        for state, color in STATE_COLORS.items():
            mask = states == state
            if np.any(mask):
                ax.scatter(positions[mask, 0], positions[mask, 1], s=10, c=color,
                           label=f"{state} ({int(np.count_nonzero(mask))})")
        ax.set_xlim(0, grid_size)
        ax.set_ylim(0, grid_size)
        ax.set_title(f"Day {day}, isolated: {int(result['isolated'][day])}")
        ax.legend(loc="upper right", fontsize=7)
        path = os.path.join(out_dir, "frame_%d.png" % day)
        fig.savefig(path, dpi=dpi)
        plt.close(fig)
        paths.append(path)
    return paths


def plot_fit(time, observed, fitted, path, title, ylabel):
    """Plot observed data together with fitted model trajectories.

    Args:
        time: Array of time points.
        observed: Observed series.
        fitted: Mapping model name -> fitted series.
        path: Output file path.
        title: Figure title.
        ylabel: Y-axis label.
    """
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.scatter(time, observed, s=12, color="black", label="observed")
    for name, series in fitted.items():
        ax.plot(time, series, label=name)
    ax.set_xlabel("Time (days since first record)")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    return _save_figure(fig, path)
