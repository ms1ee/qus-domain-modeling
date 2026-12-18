"""Matplotlib figures for classic, isolation, spatial and data-fit models."""

import os

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402  (backend must be set first)
import numpy as np  # noqa: E402

STATE_COLORS = {"S": "tab:gray", "E": "gold", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save the figure to ``path`` (creating folders) and close it."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set(xlabel="Time (days)", ylabel="Individuals",
           title=f"SI model, N={int(result['S'][0] + result['I'][0])}, {int(t[-1])} days")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path, r0=None):
    """Time series and S-I phase diagram for the SIR model."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    t = result["time"]
    axes[0].plot(t, result["S"], label="S")
    axes[0].plot(t, result["I"], label="I")
    axes[0].plot(t, result["R"], label="R")
    title = "SIR time series"
    if r0 is not None:
        title += f" (R0 = {r0:.2f})"
    axes[0].set(xlabel="Time (days)", ylabel="Individuals", title=title)
    axes[0].legend()
    axes[0].grid(alpha=0.3)
    axes[1].plot(result["S"], result["I"], color="tab:purple")
    axes[1].set(xlabel="S (susceptible)", ylabel="I (infectious)",
                title="SIR phase diagram (S-I)")
    axes[1].grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set(xlabel="Time (days)", ylabel="Individuals",
           title=f"SEIR model, {int(t[-1])} days")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(curves, path):
    """Compare infectious, hospitalised and isolated curves across scenarios.

    ``curves`` maps scenario name to a dict with arrays ``time``, ``I``,
    ``H``, ``Sq`` and ``Eq``.
    """
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    for name, data in curves.items():
        axes[0].plot(data["time"], data["I"], label=name)
        axes[1].plot(data["time"], data["H"], label=name)
        axes[2].plot(data["time"], data["Sq"] + data["Eq"], label=name)
    titles = ["Infectious I", "Hospitalised H", "Isolated (Sq + Eq)"]
    for ax, title in zip(axes, titles):
        ax.set(xlabel="Time (days)", ylabel="Individuals", title=title)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Isolation measures: transmission before and after isolation")
    return _save(fig, path)


def plot_spatial_frame(individuals, grid_size, day, path):
    """Scatter plot of individual positions coloured by health state."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state, color in STATE_COLORS.items():
        free = [(ind.x, ind.y) for ind in individuals
                if ind.state == state and not ind.is_isolated]
        isolated = [(ind.x, ind.y) for ind in individuals
                    if ind.state == state and ind.is_isolated]
        if free:
            pts = np.array(free)
            ax.scatter(pts[:, 0], pts[:, 1], s=8, color=color, label=state)
        if isolated:
            pts = np.array(isolated)
            ax.scatter(pts[:, 0], pts[:, 1], s=20, color=color, marker="s",
                       edgecolors="black", linewidths=0.5,
                       label=f"{state} (isolated)")
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {day}")
    ax.legend(loc="upper right", fontsize=7)
    return _save(fig, path)


def plot_spatial_timeseries(result, path, baseline=None):
    """State counts over time; optionally overlays baseline infectious counts."""
    fig, ax = plt.subplots(figsize=(8, 5))
    t = result["time"]
    for key in ("S", "E", "I", "R", "isolated"):
        ax.plot(t, result[key], label=key)
    if baseline is not None:
        ax.plot(baseline["time"], baseline["I"], "k--", label="I (no isolation)")
    ax.set(xlabel="Time (days)", ylabel="Individuals",
           title="Spatial Brownian SEIR model with isolation")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_data_fit(time, observed, predicted, path):
    """Observed Hubei series against fitted model predictions."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    titles = {"infectious": "Infectious cases", "recovered": "Recovered + deaths"}
    for ax, variable in zip(axes, ("infectious", "recovered")):
        ax.plot(time, observed[variable], "ko", ms=3, label="observed")
        for name, curves in predicted.items():
            ax.plot(time, curves[variable], label=name)
        ax.set(xlabel="Day index", ylabel="Persons", title=titles[variable])
        ax.grid(alpha=0.3)
        ax.legend()
    return _save(fig, path)
