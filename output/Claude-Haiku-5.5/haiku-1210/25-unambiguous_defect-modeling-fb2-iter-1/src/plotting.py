"""Matplotlib figure generation for all models and analyses."""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

DPI = 110
STATE_COLORS = {"S": "tab:blue", "E": "tab:orange", "I": "tab:red", "R": "tab:green"}


def _save(fig, path):
    """Save and close a figure, creating the target directory when needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def plot_si(result, path):
    """Time series of S and I for the SI model."""
    t = np.arange(len(result["S"]))
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, result["S"], label="S (susceptible)")
    ax.plot(t, result["I"], label="I (infectious)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title("SI model")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_sir(result, path):
    """Phase diagram (S versus I) and time series of the SIR model."""
    t = np.arange(len(result["S"]))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(result["S"], result["I"], color="tab:purple")
    ax1.set_xlabel("S (susceptible)")
    ax1.set_ylabel("I (infectious)")
    ax1.set_title("SIR phase diagram (S-I)")
    ax1.grid(alpha=0.3)
    ax2.plot(t, result["S"], label="S")
    ax2.plot(t, result["I"], label="I")
    ax2.plot(t, result["R"], label="R")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Number of individuals")
    ax2.set_title("SIR time series")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_seir(result, path):
    """Multi-state time series of the SEIR model."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    t = result["time"]
    for key, label in (("S", "S"), ("E", "E"), ("I", "I"), ("R", "R")):
        ax.plot(t, result[key], label=label, color=STATE_COLORS[key])
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Number of individuals")
    ax.set_title(f"SEIR model (R0 = {result['R0_basic']:.2f})")
    ax.grid(alpha=0.3)
    ax.legend()
    return _save(fig, path)


def plot_isolation_comparison(with_iso, without_iso, path):
    """Infected and hospitalised curves with and without isolation measures."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(with_iso["time"], with_iso["I"], label="with isolation")
    ax1.plot(without_iso["time"], without_iso["I"], "--", label="without isolation")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals I")
    ax1.set_title("Effect of isolation on infectious individuals")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.plot(with_iso["time"], with_iso["H"], label="with isolation")
    ax2.plot(without_iso["time"], without_iso["H"], "--", label="without isolation")
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Hospitalised individuals H")
    ax2.set_title("Effect of isolation on hospital treatment")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_spatial_frame(individuals, grid_size, day, path):
    """Scatter plot of individual positions coloured by infection status."""
    fig, ax = plt.subplots(figsize=(6, 6))
    for state in ("S", "E", "I", "R"):
        points = [(ind.x, ind.y, float(ind.is_isolated))
                  for ind in individuals if ind.state == state]
        if not points:
            continue
        arr = np.array(points, dtype=float)
        free = arr[arr[:, 2] == 0.0]
        isolated = arr[arr[:, 2] == 1.0]
        ax.scatter(free[:, 0], free[:, 1], s=8, c=STATE_COLORS[state], label=state)
        if isolated.size:
            ax.scatter(isolated[:, 0], isolated[:, 1], s=22, facecolors="none",
                       edgecolors="black", linewidths=0.7)
    ax.set_xlim(0, grid_size)
    ax.set_ylim(0, grid_size)
    ax.set_aspect("equal")
    ax.set_title(f"Spatial spread, day {day} (circles = isolated)")
    ax.legend(loc="upper right", markerscale=2, fontsize=8)
    return _save(fig, path)


def plot_spatial_timeseries(series, path):
    """Compare spatial model time series; series maps label -> result dict."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    for label, res in series.items():
        ax1.plot(res["day"], res["I"], label=f"I ({label})")
        ax2.plot(res["day"], res["S"], label=f"S ({label})")
    ax1.set_xlabel("Time (days)")
    ax1.set_ylabel("Infectious individuals")
    ax1.set_title("Spatial Brownian model: infectious count")
    ax1.grid(alpha=0.3)
    ax1.legend()
    ax2.set_xlabel("Time (days)")
    ax2.set_ylabel("Susceptible individuals")
    ax2.set_title("Spatial Brownian model: susceptible count")
    ax2.grid(alpha=0.3)
    ax2.legend()
    return _save(fig, path)


def plot_data_fit(dates, observed_i, predictions, path):
    """Observed active infections against model predictions."""
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(dates, observed_i, "k.", label="observed I (active cases)")
    for name, values in predictions.items():
        ax.plot(dates, values, label=name)
    ax.set_xlabel("Date")
    ax.set_ylabel("Active infected individuals")
    ax.set_title("Hubei COVID-19: model fit to active infections")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()
    return _save(fig, path)
