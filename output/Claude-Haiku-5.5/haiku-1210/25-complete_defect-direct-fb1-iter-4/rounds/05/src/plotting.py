"""Matplotlib figure generation for all model outputs."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
                "R": "tab:gray"}


def _finish(fig, path):
    """Save a figure to ``path`` and close it."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(target, dpi=120)
    plt.close(fig)
    return target


def _time_axis(result, length):
    """Time axis from a result dictionary, defaulting to day indices."""
    time_values = result.get("time")
    if time_values is None:
        return np.arange(length)
    return np.asarray(time_values)


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = _time_axis(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_sir(result, path):
    """Time series and S-I phase diagram for the SIR model."""
    t = _time_axis(result, len(result["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    ax = axes[0]
    ax.plot(t, result["S"], label="S")
    ax.plot(t, result["I"], label="I")
    ax.plot(t, result["R"], label="R")
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="SIR model: time series")
    ax.legend()
    ax.grid(alpha=0.3)
    ax = axes[1]
    ax.plot(result["S"], result["I"], color="tab:purple")
    ax.scatter([result["S"][0]], [result["I"][0]], color="green", label="start")
    ax.scatter([result["S"][-1]], [result["I"][-1]], color="black", label="end")
    ax.set(xlabel="S (susceptible)", ylabel="I (infectious)",
           title="SIR model: phase diagram")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    t = _time_axis(result, len(result["S"]))
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key, color=STATE_COLORS[key])
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_isolation_comparison(with_isolation, without_isolation, path):
    """Compare infectious/hospitalised curves and cumulative infections."""
    t = _time_axis(with_isolation, len(with_isolation["S"]))
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    ax.plot(t, without_isolation["I"], "--", color="tab:red",
            label="I without isolation")
    ax.plot(t, with_isolation["I"], color="tab:red", label="I with isolation")
    ax.plot(t, without_isolation["H"], "--", color="tab:green",
            label="H without isolation")
    ax.plot(t, with_isolation["H"], color="tab:green",
            label="H with isolation")
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="Infectious and hospitalised populations")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    ax = axes[1]
    for label, result, style in (("without isolation", without_isolation, "--"),
                                 ("with isolation", with_isolation, "-")):
        total = (result["S"] + result["E"] + result["I"] + result["Sq"]
                 + result["Eq"] + result["H"] + result["R"])
        cumulative = total - result["S"] - result["Sq"]
        ax.plot(t, cumulative, style, label=f"cumulative infected {label}")
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="Cumulative infections")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of state counts in the spatial Brownian model."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key, color=STATE_COLORS[key])
    ax.plot(t, history["isolated"], "--", color="black", label="isolated")
    ax.set(xlabel="Time (days)", ylabel="Number of individuals",
           title="Spatial Brownian transmission model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _finish(fig, path)


def save_spatial_frames(frames, out_dir):
    """Save one PNG per snapshot as frame_<index>.png in ``out_dir``."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    saved = []
    for index, frame in enumerate(frames):
        fig, ax = plt.subplots(figsize=(6, 6))
        x = np.asarray(frame["x"])
        y = np.asarray(frame["y"])
        states = np.array(frame["state"])
        isolated = np.asarray(frame["isolated"], dtype=bool)
        for key in ("S", "E", "I", "R"):
            mask = states == key
            regular = mask & ~isolated
            ax.scatter(x[regular], y[regular], s=8, c=STATE_COLORS[key],
                       label=key)
            iso_mask = mask & isolated
            ax.scatter(x[iso_mask], y[iso_mask], s=20, c=STATE_COLORS[key],
                       marker="x")
        grid = frame["grid_size"]
        ax.set_xlim(0, grid)
        ax.set_ylim(0, grid)
        ax.set_title(f"Day {frame['time']:.0f} (x = isolated)")
        ax.legend(loc="upper right", fontsize=7)
        saved.append(_finish(fig, directory / ("frame_%d.png" % index)))
    return saved
