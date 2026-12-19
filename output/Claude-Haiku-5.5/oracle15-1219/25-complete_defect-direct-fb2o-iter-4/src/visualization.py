"""Matplotlib figures for every model and analysis stage."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red",
                "R": "tab:green"}


def _save(fig, path):
    """Save a figure (creating the folder) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible (S)")
    ax.plot(result["time"], result["I"], label="Infectious (I)")
    ax.set(xlabel="Time (days)", ylabel="Population", title="SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir(result, r0, path):
    """Phase diagram (S versus I) and time series for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set(xlabel="S", ylabel="I",
            title=f"SIR phase diagram (R0 = beta/gamma = {r0:.2f})")
    ax1.grid(alpha=0.3)
    ax2.plot(result["time"], result["S"], label="S")
    ax2.plot(result["time"], result["I"], label="I")
    ax2.plot(result["time"], result["R"], label="R")
    ax2.set(xlabel="Time (days)", ylabel="Population", title="SIR dynamics")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5))
    for state in ("S", "E", "I", "R"):
        ax.plot(result["time"], result[state], label=state,
                color=STATE_COLORS[state])
    ax.set(xlabel="Time (days)", ylabel="Population", title="SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare E, I and H trajectories without and with isolation."""
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    for ax, state in zip(axes, ("E", "I", "H")):
        ax.plot(before["time"], before[state], "--",
                label=f"{state} without isolation")
        ax.plot(after["time"], after[state], "-",
                label=f"{state} with isolation")
        ax.set(xlabel="Time (days)", ylabel="Population",
               title=f"Compartment {state}")
        ax.legend()
        ax.grid(alpha=0.3)
    fig.suptitle("Effect of isolation measures")
    return _save(fig, path)


def plot_spatial_timeseries(with_iso, without_iso, path):
    """Infected (E+I) curves with and without isolation, plus isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    infected_on = with_iso["E"] + with_iso["I"]
    infected_off = without_iso["E"] + without_iso["I"]
    ax1.plot(with_iso["time"], infected_on, label="E+I with isolation")
    ax1.plot(without_iso["time"], infected_off, "--",
             label="E+I without isolation")
    ax1.set(xlabel="Time (days)", ylabel="Individuals",
            title="Spatial spread (Brownian motion)")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(with_iso["time"], with_iso["S"], label="S")
    ax2.plot(with_iso["time"], with_iso["R"], label="R")
    ax2.plot(with_iso["time"], with_iso["isolated"], label="isolated")
    ax2.set(xlabel="Time (days)", ylabel="Individuals",
            title="States with isolation")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frames(frames, grid_size, out_dir):
    """Save one scatter-plot PNG per snapshot as ``frame_<day>.png``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for snap in frames:
        day = int(round(snap["time"]))
        fig, ax = plt.subplots(figsize=(6, 6))
        for state, color in STATE_COLORS.items():
            mask = snap["state"] == state
            free = mask & ~snap["isolated"]
            held = mask & snap["isolated"]
            ax.scatter(snap["x"][free], snap["y"][free], s=8, c=color,
                       label=state)
            if np.any(held):
                ax.scatter(snap["x"][held], snap["y"][held], s=18,
                           c=color, marker="x")
        ax.set(xlim=(0, grid_size), ylim=(0, grid_size),
               title=f"Day {day} (x = isolated)",
               xlabel="x", ylabel="y")
        ax.legend(loc="upper right", fontsize=8)
        paths.append(_save(fig, out / f"frame_{day}.png"))
    return paths


def plot_fit(series, sir_pred, seir_pred, path):
    """Observed I and R against SIR and SEIR predictions."""
    days = list(range(len(series["I"])))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(days, series["I"], "k.", label="observed I")
    ax1.plot(days, sir_pred["I"], label="SIR")
    ax1.plot(days, seir_pred["I"], label="SEIR")
    ax1.set(xlabel="Day", ylabel="Cases", title="Active cases I")
    ax1.legend()
    ax1.grid(alpha=0.3)
    ax2.plot(days, series["R"], "k.", label="observed R")
    ax2.plot(days, sir_pred["R"], label="SIR")
    ax2.plot(days, seir_pred["R"], label="SEIR")
    ax2.set(xlabel="Day", ylabel="Cases", title="Removed cases R")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


# numpy is required by the spatial frame plotting above.
import numpy as np  # noqa: E402
