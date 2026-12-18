"""Matplotlib figures: model time series, phase diagrams and spatial frames."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # non-interactive backend so figures can be saved anywhere
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _finish(fig, path):
    """Apply a tight layout, save the figure to path and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(str(target), dpi=120)
    plt.close(fig)
    return target


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    days = np.arange(len(result["S"]))
    fig, axis = plt.subplots(figsize=(8, 5))
    axis.plot(days, result["S"], label="Susceptible (S)")
    axis.plot(days, result["I"], label="Infectious (I)")
    axis.set_xlabel("Time (days)")
    axis.set_ylabel("Number of individuals")
    axis.set_title("SI model")
    axis.legend()
    axis.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir(result, path):
    """Left: time series of S, I, R. Right: phase diagram (S versus I)."""
    days = np.arange(len(result["S"]))
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5))
    left.plot(days, result["S"], label="Susceptible (S)")
    left.plot(days, result["I"], label="Infectious (I)")
    left.plot(days, result["R"], label="Recovered (R)")
    left.set_xlabel("Time (days)")
    left.set_ylabel("Number of individuals")
    left.set_title("SIR model time series")
    left.legend()
    left.grid(alpha=0.3)
    right.plot(result["S"], result["I"], color="tab:purple")
    right.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    right.scatter([result["S"][-1]], [result["I"][-1]], color="red", label="end")
    right.set_xlabel("Susceptible (S)")
    right.set_ylabel("Infectious (I)")
    right.set_title("SIR phase diagram")
    right.legend()
    right.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series of S, E, I, R for the SEIR model."""
    days = np.asarray(result.get("time", np.arange(len(result["S"]))))
    fig, axis = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible (S)"), ("E", "Exposed (E)"),
                       ("I", "Infectious (I)"), ("R", "Recovered (R)")):
        axis.plot(days, result[key], label=label)
    axis.set_xlabel("Time (days)")
    axis.set_ylabel("Number of individuals")
    axis.set_title("SEIR model")
    axis.legend()
    axis.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(no_isolation, with_isolation, population, path):
    """Compare infectious curves and cumulative infections with and without isolation.

    Both arguments are solved IsolationSEIRModel objects (solve_ode already run).
    """
    days = np.asarray(no_isolation.time)
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5))
    left.plot(days, no_isolation.I, label="Before isolation (q=0, alpha=0)")
    left.plot(days, with_isolation.I, label="After isolation")
    left.set_xlabel("Time (days)")
    left.set_ylabel("Infectious individuals (I)")
    left.set_title("Infectious curve with and without isolation")
    left.legend()
    left.grid(alpha=0.3)

    cum_before = population - no_isolation.S - no_isolation.Sq
    cum_after = population - with_isolation.S - with_isolation.Sq
    right.plot(days, cum_before, label="Before isolation")
    right.plot(days, cum_after, label="After isolation")
    right.set_xlabel("Time (days)")
    right.set_ylabel("Cumulative infections")
    right.set_title("Cumulative infections")
    right.legend()
    right.grid(alpha=0.3)
    return _finish(fig, path)


def plot_spatial_timeseries(with_isolation, without_isolation, path):
    """Spatial model time series with and without isolation strategies."""
    days = np.asarray(with_isolation["time"])
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5))
    left.plot(days, without_isolation["I"], label="I without isolation")
    left.plot(days, with_isolation["I"], label="I with isolation")
    left.set_xlabel("Time (days)")
    left.set_ylabel("Number of individuals")
    left.set_title("Infectious individuals (Brownian motion model)")
    left.legend()
    left.grid(alpha=0.3)

    for key, label in (("S", "S"), ("E", "E"), ("R", "R")):
        right.plot(days, with_isolation[key], label=label)
    right.plot(days, with_isolation["isolated"], linestyle="--", label="isolated")
    right.set_xlabel("Time (days)")
    right.set_ylabel("Number of individuals")
    right.set_title("States with isolation strategy")
    right.legend()
    right.grid(alpha=0.3)
    return _finish(fig, path)


_FRAME_STYLE = (
    (0, "tab:blue", "S"),
    (1, "tab:orange", "E"),
    (2, "tab:red", "I"),
    (3, "tab:gray", "R"),
)


def save_spatial_frames(snapshots, grid_size, out_dir):
    """Save one scatter-plot frame per day as frame_<day>.png.

    Colours: S blue, E orange, I red, R gray; isolated individuals are drawn
    as black crosses. Returns the number of frames written.
    """
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    count = 0
    for day, snap in enumerate(snapshots):
        fig, axis = plt.subplots(figsize=(5.5, 5.5), dpi=100)
        isolated = snap["isolated"]
        for code, colour, label in _FRAME_STYLE:
            mask = (snap["state"] == code) & (~isolated)
            axis.scatter(snap["x"][mask], snap["y"][mask], s=8, c=colour, label=label)
        if np.any(isolated):
            axis.scatter(snap["x"][isolated], snap["y"][isolated], s=14,
                         c="black", marker="x", label="isolated")
        axis.set_xlim(0, grid_size)
        axis.set_ylim(0, grid_size)
        axis.set_title(f"Day {day}")
        axis.set_aspect("equal")
        axis.legend(loc="upper right", fontsize=7, markerscale=1.5)
        fig.savefig(str(folder / f"frame_{day}.png"))
        plt.close(fig)
        count += 1
    return count
