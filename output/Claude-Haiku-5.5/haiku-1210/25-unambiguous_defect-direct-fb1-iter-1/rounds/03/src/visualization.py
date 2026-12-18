"""Plotting utilities; every figure is written to disk with matplotlib (Agg backend)."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the directory if needed."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, time, path):
    """Time series of S(t) and I(t) for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(time, result["S"], label="S(t) susceptible")
    ax.plot(time, result["I"], label="I(t) infectious")
    ax.set(xlabel="Day", ylabel="Individuals", title="SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, time, path):
    """SIR phase diagram (S vs I) and time series of S, I, R."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], "b-")
    ax1.plot(result["S"][0], result["I"][0], "go", label="start")
    ax1.plot(result["S"][-1], result["I"][-1], "rs", label="end")
    ax1.set(xlabel="S(t)", ylabel="I(t)", title="SIR phase diagram")
    ax1.legend()
    ax1.grid(alpha=0.3)
    for key in ("S", "I", "R"):
        ax2.plot(time, result[key], label=key)
    ax2.set(xlabel="Day", ylabel="Individuals", title="SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[key], label=key)
    ax.set(xlabel="Day", ylabel="Individuals", title="SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(baseline, isolated, path):
    """Left: I(t) and E(t) with and without isolation. Right: isolation states."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = baseline["time"]
    ax1.plot(t, baseline["I"], "r-", label="I without isolation")
    ax1.plot(isolated["time"], isolated["I"], "r--", label="I with isolation")
    ax1.plot(t, baseline["E"], "orange", label="E without isolation")
    ax1.plot(isolated["time"], isolated["E"], "orange", linestyle="--",
             label="E with isolation")
    ax1.set(xlabel="Day", ylabel="Individuals", title="Effect of isolation on transmission")
    ax1.legend(fontsize=8)
    ax1.grid(alpha=0.3)
    for key, color in (("Sq", "purple"), ("Eq", "brown"), ("H", "black")):
        ax2.plot(isolated["time"], isolated[key], color=color, label=key)
    ax2.set(xlabel="Day", ylabel="Individuals", title="Isolated and hospitalised compartments")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """State counts over time for the spatial Brownian model."""
    t = history["time"]
    fig, ax = plt.subplots(figsize=(9, 5))
    for key, color in STATE_COLORS.items():
        ax.plot(t, history[key], color=color, label=key)
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set(xlabel="Day", ylabel="Individuals", title="Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(frames, grid_size, frame_dir):
    """Save one PNG per stored snapshot as frame_<k>.png inside frame_dir."""
    os.makedirs(frame_dir, exist_ok=True)
    paths = []
    for k, frame in enumerate(frames):
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = frame["states"] == state
            ax.scatter(frame["x"][mask], frame["y"][mask], s=10, color=color, label=state)
        iso = frame["isolated"]
        if iso.any():
            ax.scatter(frame["x"][iso], frame["y"][iso], s=35, facecolors="none",
                       edgecolors="k", label="isolated")
        ax.set(xlim=(0, grid_size), ylim=(0, grid_size),
               title=f"Day {frame['day']}", xlabel="x", ylabel="y")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save(fig, os.path.join(frame_dir, f"frame_{k}.png")))
    return paths


def plot_fit_comparison(time, observed, estimates, path):
    """Observed I and R against fitted model predictions."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, var in zip(axes, ("I", "R")):
        ax.scatter(time, observed[var], s=12, color="k", label="observed")
        for model, est in estimates.items():
            pred = est.get("predictions", {}).get(var)
            if pred is not None:
                ax.plot(time, pred, label=f"{model} fit")
        ax.set(xlabel="Day index", ylabel="Persons", title=f"{var}(t): observed vs fitted")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)
