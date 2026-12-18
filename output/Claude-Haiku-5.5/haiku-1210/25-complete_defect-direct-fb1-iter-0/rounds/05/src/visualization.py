"""Matplotlib figures for classic models, isolation study, spatial spread and real-data fit."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _save(fig, path):
    """Save a figure to path (creating folders) and close it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return str(path)


def plot_si_result(result, path):
    """Time series of S and I for the SI model."""
    S = np.asarray(result["S"], dtype=float)
    I = np.asarray(result["I"], dtype=float)
    t = np.arange(len(S))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, S, label="Susceptible S")
    ax.plot(t, I, label="Infectious I")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SI model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_sir_result(result, path, r0):
    """Phase diagram (S vs I) and time series for the SIR model."""
    S = np.asarray(result["S"], dtype=float)
    I = np.asarray(result["I"], dtype=float)
    R = np.asarray(result["R"], dtype=float)
    t = np.arange(len(S))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(S, I, color="tab:purple")
    ax1.set_xlabel("Susceptible S")
    ax1.set_ylabel("Infectious I")
    ax1.set_title(f"SIR phase diagram (R0 = {r0:.3f})")
    ax1.grid(alpha=0.3)
    ax2.plot(t, S, label="S")
    ax2.plot(t, I, label="I")
    ax2.plot(t, R, label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Population")
    ax2.set_title("SIR time series")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_seir_result(result, path):
    """Multi-state time series for the SEIR model."""
    t = np.asarray(result["time"], dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, result[key], label=key)
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Population")
    ax.set_title("SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def plot_isolation_comparison(before, after, path):
    """Compare infectious and exposed curves with and without isolation measures."""
    t = np.asarray(before["time"], dtype=float)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(t, before["I"], "--", label="I without isolation")
    ax1.plot(t, after["I"], label="I with isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious population")
    ax1.set_title("Infectious curve before/after isolation")
    ax1.legend()
    ax1.grid(alpha=0.3)

    ax2.plot(t, before["E"], "--", label="E without isolation")
    ax2.plot(t, after["E"], label="E with isolation")
    ax2.plot(t, after["Eq"], ":", label="Eq (isolated exposed)")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Exposed population")
    ax2.set_title("Exposed curve before/after isolation")
    ax2.legend()
    ax2.grid(alpha=0.3)
    return _save(fig, path)


def plot_spatial_timeseries(history, path):
    """Time series of S, E, I, R and isolated counts for the spatial model."""
    t = np.asarray(history["time"], dtype=float)
    fig, ax = plt.subplots(figsize=(9, 5))
    for key in ("S", "E", "I", "R"):
        ax.plot(t, history[key], label=key)
    ax.plot(t, history["isolated"], "k--", label="isolated")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("Spatial Brownian SEIR model")
    ax.legend()
    ax.grid(alpha=0.3)
    return _save(fig, path)


def save_spatial_frame(individuals, grid_size, day, path):
    """Render positions and infection status of all individuals on one day."""
    colors = {"S": "tab:blue", "E": "gold", "I": "tab:red", "R": "tab:green"}
    fig, ax = plt.subplots(figsize=(6, 6))
    for state in ("S", "E", "I", "R"):
        pts = [ind for ind in individuals if ind.state == state]
        if pts:
            ax.scatter([p.x for p in pts], [p.y for p in pts], s=8,
                       c=colors[state], label=state)
        isolated = [p for p in pts if p.is_isolated]
        if isolated:
            ax.scatter([p.x for p in isolated], [p.y for p in isolated], s=22,
                       facecolors="none", edgecolors="black", linewidths=0.6)
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_title(f"Day {day} (black rings = isolated)")
    ax.legend(loc="upper right", fontsize=8)
    return _save(fig, path)


def plot_real_data_fit(daily, fits, path):
    """Observed active infections and removed counts against fitted model curves."""
    t = np.arange(len(daily["I"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.scatter(t, daily["I"], s=10, color="black", label="observed I")
    ax2.scatter(t, daily["R"], s=10, color="black", label="observed R")
    for name, res in fits.items():
        traj = res["trajectory"]
        if "I" in traj:
            ax1.plot(t, traj["I"], label=f"{name} fit")
        if "R" in traj:
            ax2.plot(t, traj["R"], label=f"{name} fit")
    ax1.set_title("Infectious cases: observed vs fitted")
    ax2.set_title("Removed cases: observed vs fitted")
    for ax in (ax1, ax2):
        ax.set_xlabel("Day index")
        ax.set_ylabel("Population")
        ax.legend()
        ax.grid(alpha=0.3)
    return _save(fig, path)
