"""Plot generation with matplotlib (non-interactive Agg backend)."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path, dpi=150):
    """Save and close a figure, creating parent directories as needed."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=dpi)
    plt.close(fig)
    return str(out)


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(result["time"], result["S"], label="Susceptible (S)")
    ax.plot(result["time"], result["I"], label="Infectious (I)")
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of S, I and R for the SIR model."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("Susceptible (S)")
    ax1.set_ylabel("Infectious (I)")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(result["time"], result["S"], label="S")
    ax2.plot(result["time"], result["I"], label="I")
    ax2.plot(result["time"], result["R"], label="R")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series for the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for key, label in (("S", "Susceptible (S)"), ("E", "Exposed (E)"),
                       ("I", "Infectious (I)"), ("R", "Recovered (R)")):
        ax.plot(result["time"], result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Day")
    ax.set_ylabel("Individuals")
    ax.set_title("SEIR model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_isolation, without_isolation, path):
    """Compare infectious counts and cumulative infections with and without isolation."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    t = with_isolation["time"]
    ax1.plot(t, without_isolation["I"], label="No isolation", linestyle="--")
    ax1.plot(t, with_isolation["I"], label="With isolation")
    ax1.set_xlabel("Day")
    ax1.set_ylabel("Infectious individuals (I)")
    ax1.set_title("Infectious curve before/after isolation")
    ax1.grid(alpha=0.3)
    ax1.legend()

    def cumulative(res):
        return res["E"] + res["Eq"] + res["I"] + res["H"] + res["R"]

    ax2.plot(t, cumulative(without_isolation), label="No isolation", linestyle="--")
    ax2.plot(t, cumulative(with_isolation), label="With isolation")
    ax2.set_xlabel("Day")
    ax2.set_ylabel("Cumulative infections")
    ax2.set_title("Cumulative infections before/after isolation")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_timeseries(results, path, population):
    """Time series of infectious counts and cumulative infections for several strategies."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for label, res in results.items():
        ax1.plot(res["time"], res["I"], label=label)
        ax2.plot(res["time"], population - res["S"], label=label)
    ax1.set_xlabel("Time step (day)")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Spatial model: infectious count by isolation strategy")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.set_xlabel("Time step (day)")
    ax2.set_ylabel("Cumulative infected")
    ax2.set_title("Spatial model: cumulative infections")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def save_spatial_frame(snapshot, grid_size, path, title=None):
    """Draw one animation frame: individuals coloured by health state, isolated ones ringed."""
    fig, ax = plt.subplots(figsize=(6, 6))
    states = snapshot["state"]
    for state, color in STATE_COLORS.items():
        mask = states == state
        ax.scatter(snapshot["x"][mask], snapshot["y"][mask], s=10, color=color)
    isolated = snapshot["isolated"]
    if np.any(isolated):
        ax.scatter(snapshot["x"][isolated], snapshot["y"][isolated], s=30,
                   facecolors="none", edgecolors="black", linewidths=0.8)
    handles = [Line2D([0], [0], marker="o", color="w", markerfacecolor=c, markersize=8, label=s)
               for s, c in STATE_COLORS.items()]
    handles.append(Line2D([0], [0], marker="o", color="w", markerfacecolor="none",
                          markeredgecolor="black", markersize=8, label="isolated"))
    ax.legend(handles=handles, loc="upper right", fontsize=8)
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(title or f"Step {snapshot['step']} (t = {snapshot['time']:.0f})")
    return _save(fig, path, dpi=80)


# numpy is required by save_spatial_frame; imported here to keep the top imports minimal.
import numpy as np  # noqa: E402
